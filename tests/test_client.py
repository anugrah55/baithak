import asyncio
import json
from datetime import date
from decimal import Decimal

import pytest

from baithak.errors import BudgetExceeded, ProviderError
from baithak.llm.client import LLMClient
from baithak.llm.cost import Meter, call_cost, worst_case_cost
from baithak.llm.fake import FakeProvider, fake_reply
from baithak.llm.store import CallLog, ReplyCache
from baithak.llm.throttle import Throttle
from baithak.llm.types import Message
from tests.helpers import CHAT, Answer, FakeTime, some_usage

HELLO = [Message(role="user", content="Say one word.")]
GOOD = '{"word": "theek"}'


class Bench:
    """A client wired to a fake provider and a fake clock."""

    def __init__(self, settings, folder, script=None, cap="20"):
        self.time = FakeTime()
        self.provider = FakeProvider(script or (lambda request: fake_reply(GOOD)))
        self.meter = Meter(settings.prices, Decimal(cap), today=date(2026, 12, 25))
        self.log = CallLog(folder / "calls.jsonl")
        self.client = LLMClient(
            self.provider,
            settings.models,
            self.meter,
            log=self.log,
            cache=ReplyCache(folder / "cache"),
            throttle=Throttle(50, self.time.clock, self.time.sleep),
            clock=self.time.clock,
        )

        self.loop = asyncio.Runner()  # one event loop per test, as in a real run

    def ask(self, job="reaction", **options):
        return self.loop.run(self.client.ask(job, HELLO, Answer, **options))

    def ask_many(self, count, **options):
        async def everyone():
            return await asyncio.gather(
                *(
                    self.client.ask("reaction", HELLO, Answer, call_no=n, **options)
                    for n in range(count)
                ),
                return_exceptions=True,
            )

        return self.loop.run(everyone())

    @property
    def sent(self):
        return len(self.provider.requests)

    @property
    def lines(self):
        return [json.loads(line) for line in self.log.path.read_text().splitlines()]


@pytest.fixture
def bench(settings, tmp_path):
    made = []

    def make(script=None, cap="20"):
        made.append(Bench(settings, tmp_path, script, cap))
        return made[-1]

    yield make
    for one in made:
        one.loop.close()


def in_turn(*answers):
    """A script that gives these answers one after another."""
    left = list(answers)
    return lambda request: left.pop(0)


def busy(status, **details):
    return ProviderError("busy", status=status, retryable=True, **details)


def test_an_answer_comes_back_checked_and_priced(bench, settings):
    usage = some_usage(fresh=400, cached=1000, output=300, reasoning=0)
    b = bench(lambda request: fake_reply(GOOD, usage=usage))
    reply = b.ask()
    assert reply.value == Answer(word="theek")
    assert reply.rupees == Decimal("0.01175") == b.meter.spent
    assert reply.tries == 1
    assert b.meter.held == 0


def test_the_log_line_holds_everything_the_brief_asks_for(bench):
    b = bench(lambda request: fake_reply(GOOD, usage=some_usage(400, 1000, 300, 0)))
    b.ask(run_no=3, call_no=7)
    [line] = b.lines
    assert line["messages"] == [{"role": "user", "content": "Say one word."}]
    assert line["reply"] == GOOD
    assert line["tokens"] == {
        "input_tokens": 1400,
        "cached_tokens": 1000,
        "output_tokens": 300,
        "reasoning_tokens": 0,
    }
    assert line["rupees_before_gst"] == 0.01175
    assert line["seconds"] is not None
    assert (line["model"], line["run_no"], line["call_no"]) == (CHAT, 3, 7)


def test_reasoning_text_is_noticed_even_without_a_token_count(bench):
    raw = fake_reply(GOOD).model_copy(update={"usage": None, "has_reasoning_text": True})
    b = bench(lambda request: raw)
    assert b.ask().has_reasoning_text
    assert b.lines[0]["has_reasoning_text"] is True


def test_identical_prompts_each_get_their_own_answer(bench):
    b = bench()
    b.ask_many(60)
    assert b.sent == 60


def test_running_again_is_free_and_a_new_run_number_is_fresh(bench):
    b = bench()
    b.ask_many(5)
    spent = b.meter.spent
    again = b.ask_many(5)
    assert b.sent == 5
    assert b.meter.spent == spent
    assert all(reply.from_cache and reply.rupees == 0 for reply in again)
    b.ask_many(5, run_no=2)
    assert b.sent == 10


def test_a_busy_service_is_tried_again_with_growing_waits(bench):
    b = bench(in_turn(busy(429), busy(500), busy(502), busy(503), fake_reply(GOOD)))
    reply = b.ask()
    assert reply.value.word == "theek"
    assert b.sent == 5
    assert b.time.now >= 1 + 2 + 4 + 8
    assert [line["result"] for line in b.lines] == ["failed"] * 4 + ["ok"]
    assert reply.rupees == b.meter.spent == call_cost_of_one(b)


def call_cost_of_one(b):
    price = b.meter.prices.models[CHAT]
    return call_cost(price, fake_reply(GOOD).usage)


def test_the_wait_the_service_asks_for_is_respected(bench):
    b = bench(in_turn(busy(429, retry_after=20), fake_reply(GOOD)))
    b.ask()
    assert b.time.now >= 20


def test_it_gives_up_after_the_configured_number_of_tries(bench):
    b = bench(lambda request: busy(503))
    with pytest.raises(ProviderError):
        b.ask()
    assert b.sent == 5
    assert (b.meter.spent, b.meter.held) == (0, 0)


@pytest.mark.parametrize("status", [400, 402, 403, 404])
def test_errors_that_waiting_cannot_fix_are_not_retried(bench, status):
    b = bench(lambda request: ProviderError("no", status=status))
    with pytest.raises(ProviderError):
        b.ask()
    assert b.sent == 1
    assert (b.meter.spent, b.meter.held) == (0, 0)


def test_a_lost_answer_is_counted_as_the_worst_case(bench):
    b = bench(in_turn(busy(None, maybe_billed=True), fake_reply(GOOD)))
    reply = b.ask()
    price = b.meter.prices.models[CHAT]
    worst = worst_case_cost(price, b.provider.requests[0])
    assert reply.rupees == b.meter.spent == worst + call_cost_of_one(b)


def test_a_cut_off_answer_gets_one_more_try_with_more_room(bench):
    b = bench(in_turn(fake_reply('{"word": "the', finish_reason="length"), fake_reply(GOOD)))
    reply = b.ask()
    assert reply.value.word == "theek"
    assert [request.max_tokens for request in b.provider.requests] == [900, 1800]
    assert reply.tries == 2
    assert [line["result"] for line in b.lines] == ["cut_off", "ok"]
    assert reply.rupees == 2 * call_cost_of_one(b)


def test_a_stuck_answer_is_tried_again_without_more_room(bench):
    """Seen on the first day: a nearly finished reply, then blank lines up to the limit."""
    stuck = fake_reply('{"word": "theek"' + "\n  " * 300, finish_reason="length")
    b = bench(in_turn(stuck, fake_reply(GOOD)))
    assert b.ask().value.word == "theek"
    assert [request.max_tokens for request in b.provider.requests] == [900, 900]


def test_more_room_never_passes_the_plan_limit(bench):
    b = bench(lambda request: fake_reply("{", finish_reason="length"))
    b.ask("synthesis")
    assert [request.max_tokens for request in b.provider.requests] == [4096, 4096]


@pytest.mark.parametrize(
    ("text", "finish_reason", "problem"),
    [
        ("Sure! Here you go", "stop", "not_json"),
        ('{"wrong": 1}', "stop", "wrong_shape"),
        ("  ", "stop", "empty"),
        ('{"word": "th', "length", "cut_off"),
        (GOOD, "content_filter", "filtered"),
    ],
)
def test_two_bad_answers_are_reported_but_do_not_stop_the_run(bench, text, finish_reason, problem):
    b = bench(lambda request: fake_reply(text, finish_reason=finish_reason))
    reply = b.ask()
    assert (reply.value, reply.problem) == (None, problem)
    assert b.sent == 2
    assert reply.rupees == b.meter.spent > 0
    assert b.client.cache.get(b.provider.requests[0]) is None, "a bad answer must not be saved"
    b.ask()
    assert b.sent == 4


def test_nothing_is_sent_once_the_cap_is_near(bench):
    b = bench(cap="0.01")
    with pytest.raises(BudgetExceeded):
        b.ask()
    assert b.sent == 0


def test_many_calls_at_once_stay_under_the_cap(bench):
    most_held = 0

    def answer(request):
        nonlocal most_held
        most_held = max(most_held, b.meter.held)
        return fake_reply(GOOD, usage=some_usage(fresh=500, output=900))

    b = bench(answer, cap="0.5")
    b.provider.turns = 100
    results = b.ask_many(60)
    one = worst_case_cost(b.meter.prices.models[CHAT], b.provider.requests[0])
    assert most_held > 5 * one, "the calls did not overlap, so this proves nothing"
    assert sum(isinstance(result, BudgetExceeded) for result in results) == 60 - b.sent > 0
    assert 0 < b.meter.spent_with_gst <= Decimal("0.5")
    assert b.meter.held == 0


def test_a_call_waits_for_others_before_the_cap_refuses_it(bench):
    """Under this cap only a few calls fit at their worst case, but all fit at their real cost."""
    cheap = some_usage(fresh=100, output=20)
    b = bench(lambda request: fake_reply(GOOD, usage=cheap), cap="0.15")
    b.provider.turns = 100
    replies = b.ask_many(40)
    assert all(reply.value for reply in replies)
    assert b.sent == 40
    assert b.meter.spent_with_gst < Decimal("0.15")


def test_an_interrupted_call_is_logged_and_counted_as_the_worst_case(bench):
    def interrupted(request):
        raise asyncio.CancelledError

    b = bench(interrupted)
    with pytest.raises(asyncio.CancelledError):
        b.ask()
    assert b.meter.spent > 0
    assert b.meter.held == 0
    [line] = b.lines
    assert line["result"] == "interrupted"
    assert line["rupees_before_gst"] > 0
