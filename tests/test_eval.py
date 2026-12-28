import csv
import json
import re
import shutil
from itertools import pairwise

import pytest
from typer.testing import CliRunner

from baithak import cli, spending
from baithak.card import load_card
from baithak.errors import BaithakError
from baithak.evals import evaluate
from baithak.evals.business import business_folder, load_business
from baithak.evals.score import SYSTEMS
from baithak.evals.sheet import read_sheet
from baithak.llm.fake import FakeProvider, fake_reply
from baithak.personas.people import Filters
from baithak.prepare import Pitch, Prepared, fingerprint, load_prepared, save_prepared
from baithak.privacy import without_personal_details
from tests.conftest import TESTS
from tests.crowd import crowd

MADE_UP = TESTS / "fixtures" / "FAKE_tiffin"


@pytest.fixture
def business(project):
    """Its pitch and filters are already there, so `eval` goes on to the comparison."""
    folder = shutil.copytree(MADE_UP, project / "eval" / "FAKE_tiffin")
    card = load_card(folder / "idea.yaml")
    pitch = Pitch(
        what_it_is="FAKE lunch tiffin delivered to the office",
        where=card.where,
        channel="FAKE order on WhatsApp and pay by UPI",
        price=card.plain_price,
    )
    filters = Filters(
        state="Madhya Pradesh",
        districts=("Indore",),
        zone="urban",
        age_to=60,
        jobs=("office", "teaching"),
        lives_without_family=True,
    )
    prepared = Prepared(made_from=fingerprint(card), pitch=pitch, filters=filters)
    save_prepared(folder / "idea.yaml", prepared)
    return folder


@pytest.fixture
def from_a_study(business):
    """The same business, but its objections come from a public source instead of interviews."""
    folder = business.rename(business.with_name("public_tiffin"))
    replace(folder, "consent: yes", "public_sources: [https://example.org/FAKE-study]")
    return folder


def replace(folder, old, new):
    file = folder / "real_objections.yaml"
    file.write_text(file.read_text("utf-8").replace(old, new), "utf-8")


@pytest.fixture
def baithak(monkeypatch, people_on_disk):
    """Runs a command with the scripted crowd and ten people instead of 60."""

    async def no_live_prices(base_url):
        return {}

    monkeypatch.setattr(spending, "fetch_prices", no_live_prices)
    monkeypatch.setattr(evaluate, "PEOPLE", 10)

    def go(*words, script=crowd, answer="y\n"):
        fake = FakeProvider(script)
        monkeypatch.setattr(spending, "make_provider", lambda settings: fake)
        return CliRunner().invoke(cli.app, [str(word) for word in words], input=answer), fake

    return go


def the_only(folder, pattern):
    (path,) = folder.glob(pattern)
    return path


def fill_in(sheet, marks, by=""):
    """Writes marks into the last three columns, as a person would in a spreadsheet."""
    with sheet.open(encoding="utf-8-sig", newline="") as file:
        cells = list(csv.reader(file))
    for row, (same, worth) in marks.items():
        cells[row][3:] = [same, worth, by]
    with sheet.open("w", encoding="utf-8-sig", newline="") as file:
        csv.writer(file).writerows(cells)


@pytest.mark.parametrize(
    ("said", "kept"),
    [
        ("Ramesh ji says 2,600 is too much", "[name] ji says 2,600 is too much"),
        ("call +91 98765-43210 or 0731 234 5678", "call [phone] or [phone]"),
        ("mail a.b@example.in or pay ab@okbank", "mail [contact] or pay [contact]"),
        ("₹12000-15000 a month, for 26 days", "₹12000-15000 a month, for 26 days"),
        ("RAMESHWAR is a town", "RAMESHWAR is a town"),
    ],
)
def test_personal_details_are_taken_out(said, kept):
    assert without_personal_details(said, ["Ramesh"]) == kept


def test_the_judge_gets_no_names_or_numbers_and_the_notes_are_never_read(baithak, business):
    (business / "notes.txt").write_text("FAKE private words of an interview", "utf-8")
    _, fake = baithak("eval", business)
    sent = "\n".join(message.content for request in fake.requests for message in request.messages)
    assert "FAKE daam is too much, says [name], phone [phone]" in sent
    for private in ("Fakewala", "00000", "private words"):
        assert private not in sent


def test_nothing_is_used_without_consent(business):
    replace(business, "consent: yes", "consent: no")
    with pytest.raises(BaithakError, match="only if they agreed"):
        load_business(business)


@pytest.mark.parametrize(
    "said",
    [
        "",
        "consent: yes\npublic_sources: [https://example.org/study]",
        "public_sources: []",
        "public_sources: [a study I read]",
    ],
)
def test_the_file_says_either_consent_or_which_pages(business, said):
    replace(business, "consent: yes", said)
    with pytest.raises(BaithakError, match="public_sources"):
        load_business(business)


def test_only_public_sources_may_be_in_a_folder_that_git_keeps(business, from_a_study):
    assert load_business(from_a_study).public_sources == ("https://example.org/FAKE-study",)
    hidden = from_a_study.rename(from_a_study.with_name("tiffin"))
    with pytest.raises(BaithakError, match="rename the folder to public_tiffin"):
        load_business(hidden)
    replace(hidden, "public_sources: [https://example.org/FAKE-study]", "consent: yes")
    interviews = hidden.rename(hidden.with_name("public_tiffin"))
    with pytest.raises(BaithakError, match="would end up in git"):
        load_business(interviews)


def test_the_results_say_that_the_objections_come_from_a_public_source(baithak, from_a_study):
    result, _ = baithak("eval", from_a_study)
    assert result.exit_code == 0, result.output
    assert "No retention" not in result.output
    written = (from_a_study / "results" / "results.md").read_text("utf-8")
    assert "Nobody was interviewed about this idea.\n\n- <https://example.org/FAKE-" in written


def test_only_folders_in_eval_are_allowed(project, business):
    outside = project / "ideas"
    outside.mkdir()
    (project / "eval" / "link").symlink_to(outside)
    for path in (outside, project / "eval" / "link", project / "eval", business / "results"):
        with pytest.raises(BaithakError, match="not a folder in"):
            business_folder(path)


def test_the_first_run_only_makes_the_pitch_and_the_filters(baithak, business):
    (business / "idea.prepared.yaml").unlink()
    _, fake = baithak("eval", business, answer="n\n")
    assert fake.requests == []
    first, fake = baithak("eval", business)
    assert {request.reply_name for request in fake.requests} == {"NeutralPitch", "TargetFilters"}
    assert "Nothing has been compared yet" in first.output
    assert not list((business / "results").glob("evaluation-*.json"))
    second, fake = baithak("eval", business)
    assert "Start 3 runs of each system" in second.output
    assert "NeutralPitch" not in {request.reply_name for request in fake.requests}


def test_missing_filters_are_added_without_touching_the_pitch(baithak, business):
    """`baithak run` on the same card only writes a pitch, which the founder may have changed."""
    card = load_card(business / "idea.yaml")
    mine = Pitch(what_it_is="FAKE my own words", where=card.where, channel="FAKE", price="₹2,600")
    save_prepared(business / "idea.yaml", Prepared(made_from=fingerprint(card), pitch=mine))
    result, fake = baithak("eval", business)
    assert [request.reply_name for request in fake.requests] == ["TargetFilters"]
    assert "Nothing has been compared yet" in result.output
    assert "has changed" not in result.output
    prepared = load_prepared(business / "idea.yaml", card)
    assert prepared.pitch == mine and prepared.filters.jobs == ("office", "teaching")


def test_an_evaluation_asks_first_and_no_means_no(baithak, business):
    result, fake = baithak("eval", business, answer="n\n")
    assert result.exit_code == 1
    assert "What the judge reads:\n  1. FAKE daam is too much, says [name]" in result.output
    assert "No retention" in result.output
    assert fake.requests == []
    assert not (business / "results").exists()


def test_a_business_that_was_kept_back_comes_with_a_warning(baithak, business):
    warning = r"it counts only once[\s\S]+all 90 guesses be marked by hand"
    assert not re.search(warning, baithak("eval", business, answer="n\n")[0].output)
    replace(business, "used_for: tuning", "used_for: final")
    assert re.search(warning, baithak("eval", business, answer="n\n")[0].output)


def test_the_judge_has_to_write_out_the_objection_it_means(baithak, business):
    def only_a_number(request):
        reply = crowd(request)
        if request.reply_name != "Judged":
            return reply
        said = json.loads(reply.text)
        return fake_reply(json.dumps({n: {**one, "closest": "1"} for n, one in said.items()}))

    result, _ = baithak("eval", business, script=only_a_number)
    assert result.exit_code == 1
    assert "The judge gave no usable answer" in result.output


def test_an_estimate_needs_no_key_no_people_and_no_answer(business):
    result = CliRunner().invoke(cli.app, ["eval", str(business), "--dry-run"])
    assert result.exit_code == 0, result.output
    assert re.search(r"About \d{3} calls, likely under ₹", result.output)
    assert "Dry run: no calls were made." in result.output


def test_three_runs_of_three_systems_are_compared(baithak, business):
    result, fake = baithak("eval", business)
    assert result.exit_code == 0, result.output
    assert "made-up test data" in result.output
    assert "Gate for M1: NOT EVALUATED" in result.output
    assert "Cost: ₹" in result.output
    done = json.loads(the_only(business / "results", "evaluation-*.json").read_text("utf-8"))
    runs = {(guess["system"], guess["run_no"]) for guess in done["guesses"]}
    assert len(runs) == 9
    asked = [request for request in fake.requests if request.reply_name == "Reaction"]
    assert len(asked) == 3 * 2 * 10


def test_each_run_asks_new_people_and_baseline_b_only_knows_the_target(baithak, business):
    _, fake = baithak("eval", business)
    asked = [request for request in fake.requests if request.reply_name == "Reaction"]
    people = [request for request in asked if request.call_no == 0]
    nobody = [request for request in asked if request.call_no > 0]
    assert len({request.messages[1].content for request in people}) == 30
    (words,) = {request.messages[1].content for request in nobody}
    assert "Office-goers living away from family" in words
    assert len({(request.run_no, request.call_no) for request in nobody}) == 30
    # The rules and the offer are the same for both.
    assert len({request.messages[0].content for request in asked}) == 1


def test_it_says_when_people_come_from_elsewhere(baithak, business):
    file = business / "idea.prepared.yaml"
    file.write_text(file.read_text("utf-8").replace("age_to: 60", "age_to: 21"), "utf-8")
    result, _ = baithak("eval", business)
    assert result.exit_code == 0, result.output
    assert "of these 10 people come from other urban parts of Madhya Pradesh" in result.output


def test_the_judge_cannot_tell_who_wrote_a_guess(baithak, business):
    _, fake = baithak("eval", business)
    done = json.loads(the_only(business / "results", "evaluation-*.json").read_text("utf-8"))
    # Unshuffled, the nine lists would follow one another, with only eight changes between them.
    order = [(guess["system"], guess["run_no"]) for guess in done["guesses"]]
    assert sum(one != other for one, other in pairwise(order)) > len(order) / 2
    for request in fake.requests:
        if request.job == "judge":
            text = "\n".join(message.content for message in request.messages).lower()
            assert not re.search(r"swarm|baseline|persona|simulated|just_ask", text)


def test_the_sheet_does_not_say_who_wrote_a_guess_or_what_the_judge_thinks(baithak, business):
    baithak("eval", business)
    sheet = the_only(business / "results", "to-check-*.csv").read_text("utf-8-sig")
    assert "row,guess,closest real objection" in sheet
    for hint in ("swarm", "just_ask", "no_personas", "Baseline", "true", "false"):
        assert hint not in sheet


@pytest.mark.parametrize("used_for", ["tuning", "final"])
def test_no_score_is_shown_before_enough_rows_are_marked(baithak, business, used_for):
    replace(business, ": tuning", f": {used_for}")
    first, _ = baithak("eval", business)
    results = business / "results"
    done = evaluate.load_evaluation(the_only(results, "evaluation-*.json"))
    needed = done.rows_to_check
    assert (needed == len(done.guesses)) == (used_for == "final")

    def table(output):
        return [re.search(rf"^{name} +\d+, \d+, \d+ ", output, re.M) for name in SYSTEMS.values()]

    def marked(count):
        fill_in(
            the_only(results, "to-check-*.csv"), {row: ("n", "y") for row in range(1, count + 1)}
        )
        return baithak("eval", business)[0].output

    for output in (first.output, marked(needed - 1)):
        assert not any(table(output)) and "Recall@" not in output
        written = (results / "results.md").read_text("utf-8")
        assert not re.search(r"swarm|baseline|recall@|runs \|", written, re.IGNORECASE)
        assert "6. FAKE parking for the delivery person" in written
    assert all(table(marked(needed)))
    assert "| Swarm |" in (results / "results.md").read_text("utf-8")


def test_running_again_is_free_and_reads_the_marks(baithak, business):
    baithak("eval", business)
    results = business / "results"
    done = evaluate.load_evaluation(the_only(results, "evaluation-*.json"))
    marks = {
        row: ("y" if guess.same else "n", "" if guess.same else "y")
        for row, guess in enumerate(done.guesses, 1)
    }
    fill_in(the_only(results, "to-check-*.csv"), marks, by="Claude")
    fill_in(the_only(results, "to-check-*.csv"), {1: marks[1], 2: marks[2]})
    result, fake = baithak("eval", business, answer="")
    assert fake.requests == []
    matched = sum(guess.same for guess in done.guesses)
    assert (
        f"{len(marks)} rows are marked, 2 of them by the owner. The marks or the judge saw a match "
        f"in {matched} of them, and they agreed on {matched} of those."
    ) in result.output
    report = (results / "results.md").read_text("utf-8")
    assert "| 6 | FAKE parking for the delivery person | 0 of 3 runs |" in report
    assert "## Guesses marked as worth asking" in report


def test_a_sheet_that_was_filled_in_is_never_overwritten(baithak, business):
    baithak("eval", business)
    sheet = the_only(business / "results", "to-check-*.csv")
    fill_in(sheet, {1: ("n", "y")})
    before = sheet.read_bytes()
    baithak("eval", business)
    assert sheet.read_bytes() == before


def test_marks_can_be_words_or_a_better_match_and_mistakes_are_named(baithak, business):
    baithak("eval", business)
    sheet = the_only(business / "results", "to-check-*.csv")
    done = evaluate.load_evaluation(the_only(business / "results", "evaluation-*.json"))
    fill_in(sheet, {1: ("Yes", ""), 2: ("no", "N"), 3: ("4", "")})
    marks = read_sheet(sheet, done)
    assert (marks[1].matches, marks[2].matches, marks[3].matches) == (done.guesses[0].closest, 0, 4)
    assert marks[2].worth_asking is False and marks[4].matches is None
    assert marks[1].by == ""
    fill_in(sheet, {5: ("maybe", ""), 6: ("7", "?")})
    result, _ = baithak("eval", business)
    assert result.exit_code == 1
    assert "row 5: 'maybe' is not y, n or a number up to 6" in result.output
    assert "row 6: '7'" in result.output and "row 6: '?' is not y or n" in result.output


def test_changing_the_real_objections_is_a_new_evaluation(baithak, business):
    baithak("eval", business)
    file = business / "real_objections.yaml"
    file.write_text(file.read_text("utf-8") + "  - FAKE safai of the box\n", "utf-8")
    result, fake = baithak("eval", business, answer="n\n")
    assert "Start 3 runs of each system" in result.output
    assert fake.requests == []


@pytest.mark.parametrize(
    "broken",
    ["Reaction", "Concerns", "Repeats", "Sorted", "JustAsk", "PlainLines", "Judged"],
)
def test_a_run_with_a_missing_part_is_not_scored(baithak, business, broken):
    def script(request):
        return fake_reply("") if request.reply_name == broken else crowd(request)

    result, _ = baithak("eval", business, script=script)
    assert result.exit_code == 1
    assert re.search("(run(ning)? this|try) again", result.output)
    assert not list((business / "results").glob("evaluation-*.json"))


def test_the_baseline_command_writes_both_lists(baithak, project):
    card = shutil.copy(MADE_UP / "idea.yaml", project / "dabba.yaml")
    result, fake = baithak("baseline", card, "--n", "12", answer="")
    assert result.exit_code == 0, result.output
    folder = the_only(project / "runs", "dabba-baseline-*")
    report = (folder / "baselines.md").read_text("utf-8")
    assert report.count("simulated answers)") > 0 and "> Simulated." in report
    assert "## Baseline A: just ask the model once\n\n1. **FAKE " in report
    saved = json.loads((folder / "baselines.json").read_text("utf-8"))
    assert saved["simulated"] is True and len(saved["just_ask"]) == 10
    answers = [json.loads(line) for line in (folder / "answers.jsonl").open(encoding="utf-8")]
    assert len(answers) == 12 and all(answer["simulated"] for answer in answers)
    # Twelve equal prompts are twelve calls, and a second time none.
    assert sum(request.reply_name == "Reaction" for request in fake.requests) == 12
    _, again = baithak("baseline", card, "--n", "12", answer="")
    assert again.requests == []


def test_forget_deletes_everything_but_asks_first(baithak, business):
    baithak("eval", business)
    kept, _ = baithak("forget", business, answer="n\n")
    assert kept.exit_code == 1 and business.exists()
    gone, _ = baithak("forget", business)
    assert gone.exit_code == 0 and not business.exists()
    assert "real_objections.yaml" in gone.output and "So may Sarvam" in gone.output


def test_forget_only_works_in_eval(baithak, project):
    result, _ = baithak("forget", project / "config")
    assert result.exit_code == 1
    assert (project / "config" / "models.yaml").exists()
