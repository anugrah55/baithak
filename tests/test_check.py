import json
from datetime import date

import pytest
from typer.testing import CliRunner

from baithak import cli
from baithak.errors import ProviderError
from baithak.llm.fake import FakeProvider, fake_reply, filler
from baithak.llm.sarvam import LivePrice
from baithak.simulate.prompts import RULES, WRITE_IN, reaction_messages
from tests.helpers import some_usage


def edit(path, old, new):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


@pytest.fixture(autouse=True)
def quick_and_in_date(project):
    """No real waiting (pacing has its own tests), and prices that do not expire next week."""
    edit(project / "config" / "models.yaml", "per_minute: 50", "per_minute: 600000")
    edit(project / "config" / "prices.yaml", "2026-12-31", "2099-12-31")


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
    assert "Traceback" not in result.output


def test_a_good_check_reports_every_finding(run, project):
    cached = some_usage(fresh=100, cached=800, output=200, reasoning=0)
    result, fake = run(script=answers(reaction=cached))
    assert result.exit_code == 0, result.output
    assert len(fake.requests) == 4
    assert "Structured output works on sarvam-105b-conversations" in result.output
    assert "0 reasoning tokens" in result.output
    assert "800 of 900 input tokens came from the cache" in result.output
    assert "Characters per token" in result.output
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
    assert "FAILED on sarvam-105b-conversations" in result.output
    assert "use the reaction_backup settings" in result.output


@pytest.mark.parametrize(
    ("reasoning", "words"), [(350, "NOT off"), (None, "unconfirmed"), (0, "is off")]
)
def test_reasoning_that_stays_on_is_noticed(run, reasoning, words):
    result, _ = run(script=answers(reaction_backup=some_usage(reasoning=reasoning)))
    assert words in result.output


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
    same = {"sarvam-105b": LivePrice(input=10, cached_input="0.25", output=25)}
    result, _ = run(live=same)
    assert "matches Sarvam's live price list" in result.output

    dearer = {"sarvam-105b": LivePrice(input=20, cached_input="0.25", output=25)}
    result, fake = run(live=dearer)
    assert result.exit_code == 1
    assert "₹10 in the file, ₹20 now" in result.output
    assert fake.requests == []

    result, _ = run(live={})
    assert result.exit_code == 0
    assert "were not compared" in result.output


def test_expired_prices_stop_paid_calls_but_not_a_dry_run(run, project):
    edit(project / "config" / "prices.yaml", "2099-12-31", "2020-01-01")
    result, fake = run()
    assert result.exit_code == 1
    assert "2020-01-01" in result.output
    assert fake.requests == []
    dry, _ = run("--dry-run")
    assert dry.exit_code == 0
    assert "only valid until 2020-01-01" in dry.output


def test_the_shipped_prices_are_dated(settings):
    assert all(isinstance(price.valid_until, date) for price in settings.prices.models.values())


@pytest.mark.parametrize("language", list(WRITE_IN))
def test_the_person_comes_after_the_shared_part(language):
    first = reaction_messages("PITCH", "PERSON ONE", language)
    second = reaction_messages("PITCH", "PERSON TWO", language)
    assert first[0] == second[0]
    assert "PITCH" in first[0].content
    assert WRITE_IN[language] in first[0].content
    assert "PERSON ONE" in first[1].content


def test_the_rules_say_that_refusing_is_normal():
    for phrase in ('"No"', "I don't care", "I don't know"):
        assert phrase in RULES
