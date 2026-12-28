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
    """Runs `baithak run` on the example card with a scripted model. No people are on disk."""

    async def no_live_prices(base_url):
        return {}

    monkeypatch.setattr(cli, "fetch_prices", no_live_prices)

    def go(*options, script=crowd):
        fake = FakeProvider(script)
        monkeypatch.setattr(cli, "make_provider", lambda settings: fake)
        return CliRunner().invoke(cli.app, ["run", str(card), *options]), fake

    return go


def written(project):
    """The files of the newest run: its folder, the report and the results."""
    folder = max((project / "runs").glob("dabba-*"))
    results = json.loads((folder / "results.json").read_text("utf-8"))
    return folder, (folder / "report.md").read_text("utf-8"), results


def test_a_dry_run_needs_no_key_and_makes_no_calls(card):
    result = CliRunner().invoke(cli.app, ["run", str(card), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "About 7 calls, likely under ₹" in result.output
    assert "Dry run: no calls were made." in result.output


def test_a_run_writes_everything_down(run, project):
    result, fake = run()
    assert result.exit_code == 0, result.output
    assert "Cost: ₹" in result.output
    folder, report, results = written(project)
    assert {path.name for path in folder.iterdir()} == {"calls.jsonl", "report.md", "results.json"}
    assert results["simulated"] is True
    assert len((folder / "calls.jsonl").read_text("utf-8").splitlines()) == len(fake.requests)
    assert "SIMULATED" in report


def test_a_run_asks_no_simulated_people(run, project):
    _, fake = run()
    assert [request.reply_name for request in fake.requests] == [
        "NeutralPitch",
        *["JustAsk"] * 3,
        "Merged",
        "Assumptions",
        "InterviewGuide",
    ]
    assert not (project / "data").exists()


def test_what_the_second_and_third_list_add_is_used_everywhere(run, project):
    result, fake = run()
    _, report, results = written(project)
    added = [
        one["lines"][0]["name"]
        for one in results["concerns"]
        if all(line["list_no"] > 1 for line in one["lines"])
    ]
    assert len(added) == 2
    questions = fake.requests[-1].messages[1].content
    for name in added:
        assert name in report and name in result.output and name in questions


def test_the_results_keep_every_line_and_its_place(run, project):
    run()
    _, _, results = written(project)
    lines = [line for concern in results["concerns"] for line in concern["lines"]]
    places = [(line["list_no"], line["rank"]) for line in lines]
    assert sorted(places) == [(list_no, rank) for list_no in (1, 2, 3) for rank in range(1, 11)]


def test_a_wrong_merge_hides_nothing(run, project):
    """In a real call, the model put the fear of fraud under "hard to pay at once"."""

    def everything_is_the_same(request):
        reply = crowd(request)
        if request.reply_name == "JustAsk":
            list_name = ("first", "second", "third")[request.call_no]
            return fake_reply(reply.text.replace("FAKE people", f"FAKE people on the {list_name}"))
        if request.reply_name == "Merged":
            looks = request.reply_schema["properties"]
            return fake_reply(
                json.dumps({letter: {"settled_by": "FAKE", "repeats": "A"} for letter in looks})
            )
        return reply

    _, fake = run(script=everything_is_the_same)
    _, report, results = written(project)
    assert len(results["concerns"]) == 10 and len(results["concerns"][0]["lines"]) == 21
    said = {line["concern"] for concern in results["concerns"] for line in concern["lines"]}
    assert len(said) == 30
    assumptions, questions = (request.messages[1].content for request in fake.requests[-2:])
    for text in said:
        assert text in report and text in assumptions and text in questions


def test_running_again_is_free_and_a_new_run_number_gives_new_lists(run):
    _, first = run()
    again, second = run()
    assert len(first.requests) == 7
    assert second.requests == []
    assert "Cost: ₹0 before GST, ₹0 with." in again.output
    assert "Saved replies were reused" in again.output
    _, third = run("--run", "2")
    asked = [request for request in third.requests if request.reply_name == "JustAsk"]
    assert {(request.run_no, request.call_no) for request in asked} == {(2, 0), (2, 1), (2, 2)}


def test_the_founders_own_pitch_is_used(run, card):
    run()
    file = card.with_name("dabba.prepared.yaml")
    file.write_text(file.read_text("utf-8").replace("FAKE lunch", "FAKE founder's own"), "utf-8")
    _, fake = run()
    assert "FAKE founder's own" in fake.requests[0].messages[1].content
    assert "filters" not in file.read_text("utf-8")


def test_a_changed_card_gets_a_new_pitch_and_says_so(run, card):
    run()
    card.write_text(card.read_text("utf-8").replace("₹2,600", "₹2,900"), "utf-8")
    result, _ = run()
    assert "dabba.yaml has changed" in result.output
    assert "Price: ₹2,900 per month" in result.output


def test_nothing_is_sent_when_the_estimate_is_above_the_cap(run):
    result, fake = run("--max-cost", "0.01")
    assert result.exit_code == 1
    assert "above the cap" in result.output
    assert fake.requests == []


def test_a_vague_card_leads_to_questions_and_no_calls(run, card):
    text = card.read_text("utf-8")
    card.write_text(text.replace("Office-goers living away from family", "Everyone"), "utf-8")
    result, fake = run()
    assert result.exit_code == 1
    assert "Who needs this most?" in result.output
    assert fake.requests == []


def test_a_run_that_stops_halfway_still_shows_what_it_cost(run):
    def out_of_credit(request):
        if request.reply_name == "Merged":
            return ProviderError("Sarvam says the account is out of credit.", status=402)
        return crowd(request)

    result, _ = run(script=out_of_credit)
    assert result.exit_code == 1
    assert "out of credit" in result.output
    assert "Cost: ₹" in result.output and "Cost: ₹0 " not in result.output
    assert "Traceback" not in result.output


def test_lists_that_cannot_be_merged_still_make_a_report(run, project):
    def no_merging(request):
        return fake_reply("") if request.reply_name == "Merged" else crowd(request)

    result, _ = run(script=no_merging)
    assert result.exit_code == 0, result.output
    _, report, results = written(project)
    assert results["merged"] is False and len(results["concerns"]) == 30
    assert "could not be grouped this time" in report
    assert "of 3 lists)" not in report


def test_lines_about_religion_stay_out_of_the_report(run, project):
    def brings_it_up(request):
        reply = crowd(request)
        if request.reply_name != "JustAsk" or request.call_no != 2:
            return reply
        only_there = "FAKE people worry about chhutti"
        assert only_there in reply.text
        return fake_reply(reply.text.replace(only_there, "FAKE Diwali puja"))

    run(script=brings_it_up)
    _, report, results = written(project)
    assert "puja" not in report and "puja" not in json.dumps(results)
    assert "religion, caste or community: 1 of the 30 lines" in report


def test_the_people_command_asks_before_downloading(project, monkeypatch):
    monkeypatch.setattr(cli.source, "download", lambda language: pytest.fail("it did not ask"))
    result = CliRunner().invoke(cli.app, ["people"], input="n\n")
    assert result.exit_code == 1
    assert "about 405 MB" in result.output


def test_the_people_command_does_nothing_when_they_are_there(people_on_disk):
    result = CliRunner().invoke(cli.app, ["people", "hinglish"])
    assert result.exit_code == 0
    assert "already in" in result.output
