import json

import pytest
from typer.testing import CliRunner

from baithak import cli
from baithak.errors import ProviderError
from baithak.llm.fake import FakeProvider, fake_reply, filler
from baithak.llm.sarvam import LivePrice
from baithak.simulate.prompts import RULES, WRITE_IN, reaction_messages
from tests.helpers import CHAT, THINKER, some_usage


@pytest.fixture
def run(monkeypatch):
    """Runs `baithak check` against a scripted provider and returns the result and provider."""

    def go(*options, script=None, live=None):
        async def live_prices(base_url):
            return live or {}

        fake = FakeProvider(script)
        monkeypatch.setattr(cli, "make_provider", lambda settings: fake)
        monkeypatch.setattr(cli, "fetch_prices", live_prices)
        return CliRunner().invoke(cli.app, ["check", *options]), fake

    return go


def answers(**usage_by_job):
    """A script that fits every schema and reports the given token counts per job."""

    def script(request):
        usage = usage_by_job.get(request.job, some_usage(fresh=900, cached=0, reasoning=0))
        if isinstance(usage, Exception):
            return usage
        return fake_reply(json.dumps(filler(request.reply_schema)), usage=usage)

    return script


def test_a_dry_run_needs_no_key_and_makes_no_calls(run):
    result, fake = run("--dry-run")
    assert result.exit_code == 0
    assert "₹" in result.output
    assert "no calls were made" in result.output
    assert fake.requests == []


def test_without_a_key_it_says_where_to_put_one():
    result = CliRunner().invoke(cli.app, ["check"])
    assert result.exit_code == 1
    assert "SARVAM_API_KEY is not set" in result.output
    assert "Copy .env.example" in result.output
    assert "Traceback" not in result.output


def test_an_empty_env_file_is_explained_too(project):
    (project / ".env").write_text("SARVAM_API_KEY=\n")
    result = CliRunner().invoke(cli.app, ["check"])
    assert result.exit_code == 1
    assert "Open that file and add your key" in result.output


def test_a_good_check_reports_every_finding(run, project):
    cached = some_usage(fresh=100, cached=800, output=200, reasoning=0)
    thinking = some_usage(fresh=900, output=600, reasoning=350)
    result, fake = run(script=answers(reaction=cached, synthesis=thinking))
    assert result.exit_code == 0, result.output
    assert len(fake.requests) == 4
    assert f"Structured output works on {CHAT}." in result.output
    assert f"Structured output works on {THINKER} with low reasoning." in result.output
    assert "none with it off, 350 reasoning tokens with it on" in result.output
    assert "800 of 900 input tokens came from the cache" in result.output
    assert "Characters per token" in result.output
    assert "2nd try" not in result.output
    assert 'Sample reply [simulated]: "FAKE"' in result.output
    [log] = project.glob("runs/check-*/calls.jsonl")
    lines = [json.loads(line) for line in log.read_text().splitlines()]
    assert len(lines) == 4
    assert all(line["tokens"] and line["rupees_before_gst"] > 0 for line in lines)


def test_a_model_without_structured_output_is_reported_and_the_rest_still_runs(run):
    refused = ProviderError("response_format is not supported.", status=400)
    result, fake = run(script=answers(reaction=refused))
    assert result.exit_code == 0, result.output
    assert len(fake.requests) == 4
    assert f"FAILED on {CHAT}" in result.output
    assert "use the reaction_backup settings" in result.output


@pytest.mark.parametrize(
    ("off", "on", "words"),
    [
        (350, 350, "Reasoning is NOT off"),
        (0, 350, "Reasoning turns off"),
        (None, 350, "Reasoning turns off"),
        (0, 0, "does not show that the off setting works"),
        (None, None, "does not show that the off setting works"),
    ],
)
def test_the_reasoning_setting_is_judged_against_a_call_with_it_on(run, off, on, words):
    script = answers(reaction_backup=some_usage(reasoning=off), synthesis=some_usage(reasoning=on))
    result, fake = run(script=script)
    assert words in result.output
    with_it_off, with_it_on = fake.requests[2:]
    assert with_it_off.messages == with_it_on.messages
    assert (with_it_off.reasoning, with_it_on.reasoning) == ("disabled", "low")


def test_reasoning_text_without_a_count_is_noticed_too(run):
    def script(request):
        reply = answers()(request)
        if request.job == "reaction_backup":
            return reply.model_copy(update={"usage": None, "has_reasoning_text": True})
        return reply

    result, _ = run(script=script)
    assert "NOT off" in result.output
    assert "some reasoning text" in result.output


def test_a_failed_call_is_not_mistaken_for_a_finding(run):
    down = ProviderError("Sarvam returned an error (400).", status=400)
    result, _ = run(script=answers(reaction_backup=down))
    assert "not tested, because that call failed" in result.output


def test_a_blank_form_from_the_reasoning_model_is_reported(run):
    def script(request):
        reply = answers()(request)
        if request.job != "synthesis":
            return reply
        return reply.model_copy(update={"text": reply.text.replace("FAKE", "")})

    result, _ = run(script=script)
    assert result.exit_code == 0
    assert f"FAILED on {THINKER} with low reasoning: the reply left something out" in result.output


def test_an_answer_that_needed_a_second_try_is_not_called_ok(run):
    left = ["not json"]

    def script(request):
        return fake_reply(left.pop()) if left else answers()(request)

    result, fake = run(script=script)
    assert len(fake.requests) == 5
    assert "The cost covers both" in result.output
    assert "is shaky" in result.output


@pytest.mark.parametrize("status", [402, 403])
def test_a_bad_key_or_empty_credit_stops_at_the_first_call(run, status):
    result, fake = run(script=lambda request: ProviderError("Fix this first.", status=status))
    assert result.exit_code == 1
    assert "Fix this first." in result.output
    assert len(fake.requests) == 1


def test_a_cap_below_the_estimate_stops_before_any_call(run):
    result, fake = run("--max-cost", "0.001")
    assert result.exit_code == 1
    assert "--max-cost" in result.output
    assert fake.requests == []


def test_the_price_file_is_compared_with_the_live_list(run):
    same = {CHAT: LivePrice(input=10, cached_input="0.25", output=25)}
    result, _ = run(live=same)
    assert "matches Sarvam's live price list" in result.output

    dearer = {CHAT: LivePrice(input=20, cached_input="0.25", output=25)}
    result, fake = run(live=dearer)
    assert result.exit_code == 1
    assert "₹10 in the file, ₹20 now" in result.output
    assert fake.requests == []

    result, _ = run(live={})
    assert result.exit_code == 0
    assert "were not compared" in result.output


def test_expired_prices_stop_paid_calls_but_not_a_dry_run(run, project):
    prices = project / "config" / "prices.yaml"
    prices.write_text(prices.read_text().replace("2099-12-31", "2020-01-01"))
    result, fake = run()
    assert result.exit_code == 1
    assert "2020-01-01" in result.output
    assert fake.requests == []
    dry, _ = run("--dry-run")
    assert dry.exit_code == 0
    assert "only valid until 2020-01-01" in dry.output


@pytest.mark.parametrize("language", list(WRITE_IN))
def test_the_person_comes_after_the_shared_part(language):
    first = reaction_messages("PITCH", "PERSON ONE", language)
    second = reaction_messages("PITCH", "PERSON TWO", language)
    assert first[0] == second[0]
    assert "PITCH" in first[0].content
    assert WRITE_IN[language] in first[0].content
    assert "PERSON ONE" in first[1].content


def test_the_rules_have_no_words_a_customer_would_not_say():
    """The first real replies repeated "stranger ka pitch" from the rules."""
    text = reaction_messages("ITEM", "PERSON", "hinglish")[0].content.lower()
    assert not [word for word in ("pitch", "stranger", "persona", "simulat") if word in text]


def test_the_rules_say_that_refusing_is_normal():
    for phrase in ('"No"', "I don't care", "I don't know"):
        assert phrase in RULES
