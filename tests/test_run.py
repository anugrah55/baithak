import json
import shutil

import pytest
from typer.testing import CliRunner

from baithak import cli
from baithak.errors import ProviderError
from baithak.llm.fake import FakeProvider, fake_reply
from tests.crowd import crowd
from tests.test_card import EXAMPLE


@pytest.fixture
def card(project):
    path = project / "ideas" / "dabba.yaml"
    path.parent.mkdir()
    shutil.copy(EXAMPLE, path)
    return path


@pytest.fixture
def run(card, monkeypatch):
    """Runs `baithak run` on the example card with the scripted crowd."""

    async def no_live_prices(base_url):
        return {}

    monkeypatch.setattr(cli, "fetch_prices", no_live_prices)

    def go(*options, script=crowd):
        fake = FakeProvider(script)
        monkeypatch.setattr(cli, "make_provider", lambda settings: fake)
        return CliRunner().invoke(cli.app, ["run", str(card), *options]), fake

    return go


def folders(project):
    return sorted((project / "runs").glob("dabba-*"))


def test_a_dry_run_needs_no_key_no_people_and_no_calls(card):
    result = CliRunner().invoke(cli.app, ["run", str(card), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "Dry run: no calls were made." in result.output
    assert "uv run baithak people hinglish" in result.output


def test_a_run_writes_everything_down(run, card, project, people_on_disk):
    result, fake = run()
    assert result.exit_code == 0, result.output
    assert "Cost: ₹" in result.output
    (folder,) = folders(project)
    assert sorted(path.name for path in folder.iterdir()) == [
        "answers.jsonl",
        "calls.jsonl",
        "card.yaml",
        "people.jsonl",
        "prepared.yaml",
        "report.md",
        "results.json",
    ]
    answers = [json.loads(line) for line in (folder / "answers.jsonl").open(encoding="utf-8")]
    assert len(answers) == 60
    assert all(answer["simulated"] is True for answer in answers)
    assert len((folder / "calls.jsonl").read_text("utf-8").splitlines()) == len(fake.requests)
    assert "60 simulated people answered" in (folder / "report.md").read_text("utf-8")


def test_every_count_can_be_traced_back_to_the_raw_answers(run, project, people_on_disk):
    run()
    (folder,) = folders(project)
    results = json.loads((folder / "results.json").read_text("utf-8"))
    answers = {
        answer["person"]: answer["reaction"]
        for answer in map(json.loads, (folder / "answers.jsonl").open(encoding="utf-8"))
    }
    for theme in results["themes"]:
        word = theme["name"].removeprefix("FAKE ")
        by_hand = {
            person
            for person, reaction in answers.items()
            if any(f" {word} " in objection["text"] for objection in reaction["objections"])
        }
        assert theme["people"] == len(by_hand) > 0


def test_running_again_is_free_and_a_new_run_number_asks_new_people(run, people_on_disk):
    _, first = run("--n", "20")
    again, second = run("--n", "20")
    assert len(first.requests) > 20
    assert second.requests == []
    assert "Cost: ₹0 before GST, ₹0 with." in again.output
    assert "Saved replies were reused" in again.output
    _, third = run("--n", "20", "--run", "2")
    before, now = (
        {request.messages[1].content for request in fake.requests if request.job == "reaction"}
        for fake in (first, third)
    )
    assert len(before) == len(now) == 20
    assert before.isdisjoint(now)


def test_the_founders_own_pitch_is_used(run, card, people_on_disk):
    run("--n", "5")
    file = card.with_name("dabba.prepared.yaml")
    file.write_text(file.read_text("utf-8").replace("FAKE lunch", "FAKE founder's own"), "utf-8")
    _, fake = run("--n", "5")
    assert "FAKE founder's own" in fake.requests[0].messages[0].content


def test_a_changed_card_gets_a_new_pitch_and_says_so(run, card, people_on_disk):
    run("--n", "5")
    card.write_text(card.read_text("utf-8").replace("₹2,600", "₹2,900"), "utf-8")
    result, _ = run("--n", "5")
    assert "dabba.yaml has changed" in result.output
    assert "Price: ₹2,900 per month" in result.output


def test_nothing_is_sent_when_the_estimate_is_above_the_cap(run, people_on_disk):
    result, fake = run("--max-cost", "0.1")
    assert result.exit_code == 1
    assert "above the cap" in result.output
    assert fake.requests == []


def test_a_vague_card_leads_to_questions_and_no_calls(run, card, people_on_disk):
    text = card.read_text("utf-8")
    card.write_text(text.replace("Office-goers living away from family", "Everyone"), "utf-8")
    result, fake = run()
    assert result.exit_code == 1
    assert "Who needs this most?" in result.output
    assert fake.requests == []


def test_missing_people_name_the_command_that_gets_them(run):
    result, fake = run()
    assert result.exit_code == 1
    assert "uv run baithak people hinglish" in result.output
    assert fake.requests == []


def test_a_run_that_stops_halfway_still_shows_what_it_cost(run, people_on_disk):
    def out_of_credit(request):
        if request.reply_name == "Concerns":
            return ProviderError("Sarvam says the account is out of credit.", status=402)
        return crowd(request)

    result, _ = run(script=out_of_credit)
    assert result.exit_code == 1
    assert "out of credit" in result.output
    assert "Cost: ₹" in result.output and "Cost: ₹0 " not in result.output
    assert "Traceback" not in result.output


def test_a_run_survives_people_who_do_not_answer(run, project, people_on_disk):
    def some_are_silent(request):
        silent = request.reply_name == "Reaction" and "Primary School Teacher" in str(
            request.messages
        )
        return fake_reply("") if silent else crowd(request)

    result, _ = run(script=some_are_silent)
    assert result.exit_code == 0, result.output
    (folder,) = folders(project)
    assert "more gave no usable answer" in (folder / "report.md").read_text("utf-8")


def test_the_people_command_asks_before_downloading(project, monkeypatch):
    monkeypatch.setattr(cli.source, "download", lambda language: pytest.fail("it did not ask"))
    result = CliRunner().invoke(cli.app, ["people"], input="n\n")
    assert result.exit_code == 1
    assert "about 405 MB" in result.output


def test_the_people_command_does_nothing_when_they_are_there(people_on_disk):
    result = CliRunner().invoke(cli.app, ["people", "hinglish"])
    assert result.exit_code == 0
    assert "already in" in result.output
