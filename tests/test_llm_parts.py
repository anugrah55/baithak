"""Pacing, saved replies, the call log, and the schema sent to the model."""

import asyncio
import json

import pytest

from baithak.llm.client import read_reply
from baithak.llm.fake import fake_reply, filler
from baithak.llm.schema import strict_schema
from baithak.llm.store import CallLog, ReplyCache
from baithak.llm.throttle import Throttle
from baithak.llm.types import Message
from baithak.simulate.schema import Objection, Reaction
from tests.helpers import THINKER, FakeTime, a_request


def departures(callers, per_minute=50, before_leaving=None):
    """When each of many simultaneous callers gets its turn."""
    time = FakeTime()
    throttle = Throttle(per_minute, time.clock, time.sleep)
    left = []

    async def one(number):
        await throttle.wait()
        left.append(time.now)
        if before_leaving:
            before_leaving(number, throttle)

    async def everyone():
        await asyncio.gather(*(one(number) for number in range(callers)))

    asyncio.run(everyone())
    return left


def test_calls_never_pass_the_rate_limit():
    left = departures(120)
    assert left[0] == 0
    for start in left:
        assert sum(start <= moment < start + 60 - 1e-6 for moment in left) <= 50


def test_a_pause_holds_back_everyone_already_waiting():
    def pause_after_third(number, throttle):
        if number == 2:
            throttle.pause(30)

    left = departures(6, before_leaving=pause_after_third)
    assert left[3] - left[2] == pytest.approx(30)
    assert left[4] - left[3] == pytest.approx(1.2)


def test_a_pause_reaches_a_caller_who_is_already_sleeping():
    time = FakeTime()
    pauses = [30]

    async def sleep(seconds):
        await time.sleep(seconds)
        if pauses:
            throttle.pause(pauses.pop())

    throttle = Throttle(50, time.clock, sleep)

    async def two_callers():
        await throttle.wait()
        await throttle.wait()

    asyncio.run(two_callers())
    assert time.now == pytest.approx(1.2 + 30)


def test_a_saved_reply_comes_back(tmp_path):
    cache = ReplyCache(tmp_path)
    assert cache.get(a_request()) is None
    cache.put(a_request(), fake_reply("नमस्ते"))
    assert cache.get(a_request()).text == "नमस्ते"


@pytest.mark.parametrize(
    "change",
    [
        {"run_no": 2},
        {"call_no": 1},
        {"model": THINKER},
        {"temperature": 0.7},
        {"max_tokens": 101},
        {"reasoning": "low"},
        {"reply_schema": {"type": "object", "properties": {}}},
        {"messages": (Message(role="user", content="something else"),)},
    ],
)
def test_anything_that_could_change_the_answer_needs_a_new_reply(tmp_path, change):
    cache = ReplyCache(tmp_path)
    cache.put(a_request(), fake_reply("old"))
    assert cache.get(a_request(**change)) is None


def test_a_damaged_saved_reply_is_ignored(tmp_path):
    cache = ReplyCache(tmp_path)
    cache.put(a_request(), fake_reply("fine"))
    cache.path_for(a_request()).write_text('{"reply": {"te')
    assert cache.get(a_request()) is None


def test_the_log_has_one_readable_line_per_call(tmp_path):
    log = CallLog(tmp_path / "run" / "calls.jsonl")
    log.write({"reply": "महंगा है"})
    log.write({"reply": "ok"})
    lines = log.path.read_text(encoding="utf-8").splitlines()
    assert "महंगा है" in lines[0]
    assert [json.loads(line)["reply"] for line in lines] == ["महंगा है", "ok"]


def test_the_schema_is_strict_all_the_way_down():
    schema = strict_schema(Reaction)
    text = json.dumps(schema)
    assert not any(word in text for word in ("$ref", "$defs", "title"))
    objection = schema["properties"]["objections"]["items"]
    for part in (schema, objection):
        assert part["additionalProperties"] is False
        assert part["required"] == list(part["properties"])


def test_a_person_describes_today_before_judging_the_pitch():
    fields = list(strict_schema(Reaction)["properties"])
    assert fields[:3] == ["today_i", "first_reaction", "would_consider"]


@pytest.mark.parametrize(
    ("written", "kept"),
    [
        ("Meri shift mein problem hogi, access.", "Meri shift mein problem hogi"),
        ("Mujhe variety pasand hai. need", "Mujhe variety pasand hai."),
        ("Mujhe in par bilkul nahi hai trust", "Mujhe in par bilkul nahi hai trust"),
    ],
)
def test_a_category_written_into_the_sentence_is_taken_out(written, kept):
    assert Objection(text=written, category="other").text == kept


def test_our_notes_to_developers_are_not_sent():
    """Pydantic puts docstrings into a schema, and one of ours names typical objections."""
    assert Reaction.__doc__ and Objection.__doc__
    assert "description" not in json.dumps(strict_schema(Reaction))


def test_a_blank_form_is_not_an_answer():
    """Seen on the first day: a valid reply with "no" ticked and nothing written."""
    blank = {
        "today_i": "",
        "first_reaction": " ",
        "would_consider": "no",
        "objections": [],
        "price_reaction": "cannot_say",
        "questions_before_buying": [],
        "who_else_decides": "nobody",
        "what_would_change_my_mind": "",
    }
    value, problem, why = read_reply(fake_reply(json.dumps(blank)), Reaction)
    assert (value, problem) == (None, "wrong_shape")
    assert "today_i" in why
    written = {**blank, "today_i": "Canteen.", "first_reaction": "Nahi chahiye."}
    value, problem, _ = read_reply(fake_reply(json.dumps(written)), Reaction)
    assert problem is None
    assert value.objections == []


def test_filler_fits_the_schema_and_is_marked_fake():
    reaction = Reaction.model_validate(filler(strict_schema(Reaction)))
    assert reaction.today_i == reaction.objections[0].text == "FAKE"
