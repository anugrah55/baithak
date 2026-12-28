import asyncio
import json
import re
import socket
import time
from datetime import date
from decimal import Decimal
from html import unescape

import pytest
import uvicorn
import yaml
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from baithak import cli, spending
from baithak.errors import ProviderError
from baithak.llm.fake import FakeProvider, fake_reply
from baithak.report import words
from baithak.web.app import create_app
from baithak.web.forms import CHOICES
from tests.crowd import crowd

HERE = "http://127.0.0.1:8765"
TYPED = {
    "name": "FAKE Dabba",
    "what_it_is": "The best home-cooked lunch tiffin delivered to the office",
    "price": "₹2,600 per month",
    "target": "Office-goers living away from family",
    "city": "Indore",
    "state": "Madhya Pradesh",
    "zone": "urban",
    "channel": "Orders on WhatsApp, payment by UPI",
    "language": "hinglish",
    "want_to_learn": "Is paying monthly a problem?\n\nWho else decides?",
}


class Founder:
    """Uses the pages like a browser: follows redirects, and says which page a form came from."""

    def __init__(self, browser: TestClient, provider: FakeProvider) -> None:
        self.browser = browser
        self.provider = provider

    def see(self, path: str) -> str:
        answer = self.browser.get(path)
        assert answer.status_code == 200, answer.text
        return unescape(answer.text)

    def send(self, path: str, status: int = 200, **fields) -> str:
        """Returns the page that comes back. Lists become several fields with the same name."""
        answer = self.browser.post(path, data=fields, headers={"Origin": HERE})
        assert answer.status_code == status, answer.text
        self.at = answer.url.path
        return unescape(answer.text)

    def write_an_idea(self, **changes) -> str:
        """Saves an idea, waits until it is in plain words, and returns where the idea is."""
        self.send("/new", **{**TYPED, **changes})
        idea = re.match(r"/ideas/[^/]+", self.at)[0]
        self.wait(idea)
        return idea

    def make_the_report(self, idea: str, **changes) -> str:
        """Returns the page the founder ends on, whether it went well or not."""
        self.send(f"{idea}/wording", **{**self.wording(idea), **changes})
        self.wait(idea)
        return self.see(idea)

    def wording(self, idea: str) -> dict[str, str]:
        page = self.see(f"{idea}/wording")
        lines = dict(re.findall(r'<input type="text" id="(\w+)".*?value="(.*?)">', page, re.S))
        areas = dict(re.findall(r'<textarea id="(\w+)"[^>]*>\n(.*?)</textarea>', page, re.S))
        return lines | areas

    def wait(self, idea: str) -> None:
        for _ in range(500):
            answer = self.browser.get(f"{idea}/progress")
            if answer.headers.get("HX-Redirect"):
                return
            time.sleep(0.01)
        pytest.fail("the work never ended")

    @property
    def asked(self) -> list[str]:
        return [request.reply_name for request in self.provider.requests]


@pytest.fixture
def key(project):
    (project / ".env").write_text("SARVAM_API_KEY=FAKE\n", "utf-8")


@pytest.fixture
def open_app(monkeypatch):
    """Starts the app with a scripted model, once or several times in one test."""

    async def no_live_prices(base_url):
        return {}

    monkeypatch.setattr(spending, "fetch_prices", no_live_prices)
    opened = []

    def start(script=crowd, cap="2") -> Founder:
        provider = FakeProvider(script)
        monkeypatch.setattr(spending, "make_provider", lambda settings: provider)
        # Without "with", every request would get an event loop of its own and stop all work.
        browser = TestClient(create_app(Decimal(cap)), base_url=HERE)
        browser.__enter__()
        opened.append(browser)
        return Founder(browser, provider)

    yield start
    for browser in opened:
        browser.__exit__(None, None, None)


@pytest.fixture
def founder(key, open_app) -> Founder:
    return open_app()


def folder_of(project, idea):
    return project / "data" / "ideas" / idea.removeprefix("/ideas/")


# From an idea to a report


def test_a_new_founder_starts_at_the_form(founder):
    page = founder.see("/")
    assert "Rehearse your idea" in page and 'name="what_it_is"' in page
    assert "It cannot tell you whether people will buy." in page


def test_an_idea_becomes_a_report(founder, project):
    idea = founder.write_an_idea()
    assert founder.asked == ["NeutralPitch"]
    wording = founder.see(idea)
    assert "FAKE lunch tiffin delivered to the office" in wording
    assert "You wrote: The best home-cooked lunch tiffin" in wording
    assert "5 questions to the AI, likely under ₹" in wording and "It stops before ₹2.00" in wording

    report = founder.make_the_report(idea)
    assert founder.asked[1:] == [*["JustAsk"] * 3, "Assumptions", "InterviewGuide"]
    assert "FAKE Dabba: what to check with real people" in report
    assert "FAKE Dabba" in founder.see("/")
    card = yaml.safe_load((folder_of(project, idea) / "idea.yaml").read_text("utf-8"))
    assert card["want_to_learn"] == ["Is paying monthly a problem?", "Who else decides?"]


def test_the_page_shows_what_the_text_file_shows(founder):
    """All 30 lines, the label and the limits. An example of what must never go missing is a line
    about the price, which an earlier version hid."""
    idea = founder.write_an_idea()
    page = founder.make_the_report(idea)
    download = founder.browser.get(f"{idea}/report.md")
    assert "simulated" in download.headers["Content-Disposition"]
    text = download.text
    concerns = re.findall(r"^- \*\*(\w+)\. (.+?)\.\*\* (.+)$", text, re.M)
    assert len(concerns) == 30
    for letter, name, concern in concerns:
        assert f'<li id="{letter}"><b class="letter">{letter}</b>' in page
        assert f"<h3>{name}</h3><p>{concern}</p>" in page
    for said in (
        words.SIMULATED,
        words.USE,
        words.ABOUT_THE_LISTS,
        words.HOW_TO_ASK,
        *words.LIMITS,
    ):
        assert said in page and said in text
    assert page.index(words.SIMULATED) < page.index(words.ASSUMPTIONS)
    assert f'{words.CONCERNS} <span class="simulated">[simulated]</span>' in page
    assert page.count('<strong>Why it is risky</strong> <span class="simulated">') == 5


def test_the_founders_own_wording_is_what_the_ai_hears(founder):
    idea = founder.write_an_idea()
    founder.make_the_report(idea, what_it_is="FAKE wording of my own")
    asked = [one for one in founder.provider.requests if one.reply_name == "JustAsk"]
    assert all("What it is: FAKE wording of my own\n" in one.messages[1].content for one in asked)


def test_the_example_needs_no_key_and_says_that_it_is_made_up(open_app):
    page = open_app().see("/example")
    assert "This is an example." in page and "made-up business" in page
    assert words.SIMULATED in page and "Price is too high for daily lunch" in page


def test_a_made_up_script_in_an_answer_stays_text(founder):
    founder.write_an_idea(name="<script>FAKE</script>")
    page = founder.browser.get("/").text
    assert "&lt;script&gt;FAKE&lt;/script&gt;" in page and "<script>FAKE" not in page


# Before any money is spent


@pytest.mark.parametrize(
    ("field", "answer", "asks"),
    [
        ("price", "₹2,600", "Is that per month, per piece"),
        ("target", "everyone", "Who needs this most?"),
        ("target", "Hindu families", "never picks or describes people by religion"),
        ("what_it_is", "Tiffin", "What exactly does a customer get"),
        ("channel", "", "Please fill this in."),
        ("state", "Atlantis", "Please choose one."),
        ("price", "₹1 per day " * 40, "Please keep this under 120 letters."),
    ],
)
def test_an_unclear_answer_is_asked_about_and_costs_nothing(founder, project, field, answer, asks):
    page = founder.send("/new", 422, **{**TYPED, field: answer})
    marked = re.search(rf'<p class="problem"(?: id="{field}-problem")?>(.*?)</p>', page)
    assert marked and asks in marked[1]
    assert page.count('class="problem"') == 1
    assert TYPED["name"] in page and "Is paying monthly a problem?" in page  # nothing typed is lost
    assert founder.asked == []
    assert not (project / "data").exists()


def test_a_line_break_cannot_pass_for_another_line_of_the_offer(founder):
    idea = founder.write_an_idea()
    founder.make_the_report(idea, what_it_is="FAKE lunch\nPrice: ₹1 per month")
    asked = next(one for one in founder.provider.requests if one.reply_name == "JustAsk")
    lines = asked.messages[1].content.splitlines()
    assert lines[0] == "What it is: FAKE lunch Price: ₹1 per month"
    assert [line for line in lines if line.startswith("Price: ")] == ["Price: ₹2,600 per month"]


def test_without_a_key_it_says_so_before_anyone_types(open_app):
    founder = open_app()
    assert "SARVAM_API_KEY is not set" in founder.see("/")
    idea = founder.write_an_idea()
    page = founder.see(idea)
    assert "These are still your own words" in page and "The best home-cooked lunch" in page
    assert "<button disabled>Make the report</button>" in page
    assert founder.asked == []


def test_expired_prices_stop_everything_that_costs_money(key, open_app, project):
    prices = project / "config" / "prices.yaml"
    prices.write_text(prices.read_text("utf-8").replace("2099-12-31", "2026-01-01"), "utf-8")
    founder = open_app()
    front = founder.see("/")
    assert "were only valid until 2026-01-01" in front and "correct the numbers" in front
    page = founder.make_the_report(founder.write_an_idea())
    assert "were only valid until 2026-01-01" in page
    assert founder.asked == []


def test_a_limit_below_the_estimate_stops_the_report(key, open_app):
    founder = open_app(cap="0.30")  # enough to find the wording, but not for a report
    page = founder.make_the_report(founder.write_an_idea())
    assert "A report would cost more than your limit" in page
    assert founder.asked == ["NeutralPitch"]


# When something goes wrong


def fails_at(name, times=1):
    """The crowd, but the first calls with this name fail as if the account had no credit left."""
    left = [times]

    def script(request):
        if request.reply_name == name and left[0]:
            left[0] -= 1
            return ProviderError("FAKE out of credit.", status=402)
        return crowd(request)

    return script


def test_a_run_that_stops_halfway_says_why_and_goes_on_where_it_stopped(key, open_app):
    founder = open_app(fails_at("Assumptions"))
    idea = founder.write_an_idea()
    page = founder.make_the_report(idea)
    assert "FAKE out of credit." in page and "What was paid for is saved" in page
    assert founder.asked.count("JustAsk") == 3
    assert "what to check with real people" in founder.make_the_report(idea)
    assert founder.asked.count("JustAsk") == 3


def test_if_the_ai_cannot_find_plain_words_the_founder_can(key, open_app):
    founder = open_app(fails_at("NeutralPitch"))
    idea = founder.write_an_idea()
    page = founder.see(idea)
    assert "FAKE out of credit." in page and "These are still your own words" in page
    assert "what to check with real people" in founder.make_the_report(idea)
    # Or the AI tries again.
    founder.send(f"{idea}/reword")
    founder.wait(idea)
    assert founder.wording(idea)["what_it_is"] == "FAKE lunch tiffin delivered to the office"


def test_a_bug_shows_no_code_and_leaves_the_app_running(key, open_app, caplog):
    def breaks(request):
        raise RuntimeError("FAKE bug")

    founder = open_app(breaks)
    page = founder.see(founder.write_an_idea())
    assert "Something went wrong inside Baithak" in page
    assert "FAKE bug" not in page and "FAKE bug" in caplog.text


def test_after_a_restart_an_unfinished_report_can_be_started_again(founder, project):
    idea = founder.write_an_idea()
    (folder_of(project, idea) / "runs" / "20261228-120000").mkdir(parents=True)
    assert "The last report was not finished." in founder.see(idea)
    assert "what to check with real people" in founder.make_the_report(idea)


def test_a_report_without_assumptions_offers_to_ask_for_them_again(key, open_app):
    no_use = {"times": 0}

    def script(request):
        if request.reply_name == "Assumptions" and no_use["times"] < 3:
            no_use["times"] += 1
            return fake_reply('{"notes": "FAKE", "assumptions": []}')
        return crowd(request)

    founder = open_app(script)
    idea = founder.write_an_idea()
    assert words.NO_ASSUMPTIONS in founder.make_the_report(idea)
    assert founder.see(f"{idea}/report").count("<h3>FAKE ") == 30
    lists = founder.asked.count("JustAsk")
    assert "FAKE assumption one" in founder.make_the_report(idea)
    assert founder.asked.count("JustAsk") == lists


def test_a_changed_idea_gets_new_wording_and_marks_the_old_report(founder):
    idea = founder.write_an_idea()
    founder.make_the_report(idea)
    founder.send(f"{idea}/idea", **{**TYPED, "price": "₹2,900 per month"})
    founder.wait(idea)
    assert founder.asked.count("NeutralPitch") == 1  # it never sees the price, so this was free
    assert 'value="₹2,900 per month"' in founder.see(idea)
    assert "You changed the idea after this report." in founder.see(f"{idea}/report")


# One thing at a time


@pytest.fixture
def slow(key, open_app, monkeypatch):
    """A founder whose AI answers only after they say go."""
    waiting = {"on": True}
    founder = open_app()
    send = founder.provider.send

    async def wait_then_send(request):
        while waiting["on"] and request.reply_name == "JustAsk":
            await asyncio.sleep(0.005)
        return await send(request)

    monkeypatch.setattr(founder.provider, "send", wait_then_send)
    founder.go_on = lambda: waiting.update(on=False)
    return founder


def test_while_one_report_is_made_nothing_else_is_bought(slow):
    first, second = slow.write_an_idea(), slow.write_an_idea(name="FAKE other idea")
    page = slow.send(f"{first}/wording", **slow.wording(first))
    assert "Working on FAKE Dabba" in page and 'hx-trigger="every 1s"' in page
    assert "Asking for the 10 likeliest objections" in slow.see(f"{first}/progress")
    slow.send(f"{first}/wording", **TYPED, where="Indore")  # a second tap changes nothing
    assert "still working on another idea" in slow.send(
        f"{second}/wording", 409, **slow.wording(second)
    )
    assert "Save it again in a few seconds" in slow.send(f"{first}/idea", 422, **TYPED)
    assert "Delete it when the report is done." in slow.send(f"{first}/delete", 400)
    slow.go_on()
    slow.wait(first)
    assert slow.asked.count("JustAsk") == 3
    assert "what to check with real people" in slow.see(first)


def test_closing_the_app_stops_the_work(slow, open_app):
    idea = slow.write_an_idea()
    slow.send(f"{idea}/wording", **slow.wording(idea))
    slow.browser.__exit__(None, None, None)
    slow.browser.__enter__()  # so that the fixture can close it again
    assert "The last report was not finished." in open_app().see(idea)


# What real people said

NOTES = {
    "question": ["FAKE question 1?", "FAKE question 2?"],
    "said": ["Ramesh cooks at night.\nCall 98765 43210", ""],
    "put_off": "Too costly for a month\n\nWrite to sunita@example.org",
    "names": "Ramesh, Sunita",
    "consent": "yes",
}


@pytest.fixture
def with_report(founder):
    idea = founder.write_an_idea()
    founder.make_the_report(idea)
    return idea


def saved_notes(project, idea):
    files = (folder_of(project, idea) / "interviews").glob("*.json")
    return [json.loads(file.read_text("utf-8")) for file in files]


def test_notes_are_saved_without_names_and_contact_details(founder, with_report, project):
    page = founder.send(f"{with_report}/people", **NOTES)
    [saved] = saved_notes(project, with_report)
    assert saved["consent"] is True and saved["written_at"].startswith(str(date.today()))
    assert saved["answers"] == [
        {"question": "FAKE question 1?", "said": "[name] cooks at night. Call [phone]"}
    ]
    assert saved["put_off"] == ["Too costly for a month", "Write to [contact]"]
    assert "You talked to 1 of 5" in page and "Too costly for a month" in page
    assert "Report ready. You talked to 1 person." in founder.see("/")
    everything = "".join(
        path.read_text("utf-8")
        for path in folder_of(project, with_report).rglob("*")
        if path.is_file()
    )
    for private in ("Ramesh", "Sunita", "sunita", "98765"):
        assert private not in everything and private not in page


def test_nothing_is_kept_without_consent(founder, with_report, project):
    for answer in ({}, {"consent": "no"}):
        notes = {name: text for name, text in NOTES.items() if name != "consent"} | answer
        page = founder.send(f"{with_report}/people", 422, **notes)
        assert "Keep notes only if they agreed." in page
        assert "Ramesh cooks at night." in page  # still in the form
    assert saved_notes(project, with_report) == []


def test_empty_notes_are_not_saved(founder, with_report, project):
    page = founder.send(f"{with_report}/people", 422, question="FAKE?", said=" ", consent="yes")
    assert "Write down at least one thing they said." in page
    assert saved_notes(project, with_report) == []


def test_no_ai_ever_sees_the_notes(founder, with_report):
    founder.send(f"{with_report}/people", **NOTES)
    founder.send(f"{with_report}/idea", **{**TYPED, "price": "₹2,900 per month"})
    founder.wait(with_report)
    founder.make_the_report(with_report)
    sent = " ".join(
        message.content for request in founder.provider.requests for message in request.messages
    )
    assert "₹2,900" in sent
    assert "cooks at night" not in sent and "Too costly" not in sent


def test_the_page_for_people_says_who_wrote_the_questions(key, open_app):
    """They stand next to what real people said, so nobody may take them for that."""
    no_use = {"left": 0}

    def script(request):
        if request.reply_name == "InterviewGuide" and no_use["left"]:
            return fake_reply('{"questions": []}')
        return crowd(request)

    founder = open_app(script)
    for left, says, never_says in (
        (0, words.AI_WROTE_THEM, words.STANDARD),
        (1, words.STANDARD, words.AI_WROTE_THEM),
    ):
        no_use["left"] = left
        idea = founder.write_an_idea()
        founder.make_the_report(idea)
        page = founder.see(f"{idea}/people")
        assert says in page and never_says not in page


def test_the_question_for_consent_is_in_the_language_of_the_card(founder):
    said = {
        "hinglish": "Yeh ek naye business",
        "hindi": "यह एक नए",
        "english": "Is it OK if I note",
    }
    assert set(said) == set(CHOICES["language"])
    for language, start in said.items():
        idea = founder.write_an_idea(language=language)
        founder.make_the_report(idea)
        assert start in founder.see(f"{idea}/people")


def test_one_persons_notes_can_be_deleted(founder, with_report, project):
    founder.send(f"{with_report}/people", **NOTES)
    founder.send(f"{with_report}/people", **{**NOTES, "put_off": "Too oily"})
    first = next(one for one in saved_notes(project, with_report) if "Too oily" in one["put_off"])
    page = founder.send(f"{with_report}/people/{first['id']}/delete")
    assert "Too oily" not in page and "Too costly" in page
    assert len(saved_notes(project, with_report)) == 1


def test_deleting_an_idea_leaves_nothing_of_it(founder, with_report, project):
    founder.send(f"{with_report}/people", **NOTES)
    other = founder.write_an_idea(name="FAKE other idea", price="₹99 per plate")
    assert "your notes on 1 person" in founder.see(f"{with_report}/delete")
    founder.send(f"{with_report}/delete")
    left = [path for path in project.rglob("*") if path.is_file() and "config" not in path.parts]
    assert left and all(
        path.is_relative_to(folder_of(project, other)) or path.name == ".env" for path in left
    )
    assert founder.browser.get(f"{with_report}/people").status_code == 404


# Other websites


def test_a_page_from_another_address_is_refused(founder):
    """A website could point its own name at this computer. Then its pages could read these."""
    assert founder.browser.get("/", headers={"Host": "evil.example"}).status_code == 400
    assert founder.browser.get("/", headers={"Host": "localhost:8765"}).status_code == 200


@pytest.mark.parametrize("origin", ["https://evil.example", "http://127.0.0.1:9999", "null", None])
def test_a_form_on_another_website_cannot_spend_or_delete(founder, project, origin):
    idea = founder.write_an_idea()
    bought = len(founder.asked)
    headers = {"Origin": origin} if origin else {}
    for path in ("/new", f"{idea}/wording", f"{idea}/reword", f"{idea}/delete"):
        assert founder.browser.post(path, data=TYPED, headers=headers).status_code == 403
    assert len(founder.asked) == bought
    assert len(list((project / "data" / "ideas").iterdir())) == 1


def test_pages_load_nothing_from_elsewhere_and_are_not_kept(founder, with_report):
    for path in ("/", "/new", "/example", f"{with_report}/report", f"{with_report}/people"):
        answer = founder.browser.get(path)
        assert "default-src 'none'" in answer.headers["Content-Security-Policy"]
        assert "frame-ancestors 'none'" in answer.headers["Content-Security-Policy"]
        assert answer.headers["Cache-Control"] == "no-store"
        assert not re.findall(r'(?:src|href|action)="(?:https?:)?//', answer.text)
        assert " style=" not in answer.text and "<style" not in answer.text


@pytest.mark.parametrize("name", ["..", "..%2f..", "20261228-120000-abcd", "x"])
def test_only_real_ideas_can_be_opened(founder, name):
    answer = founder.browser.get(f"/ideas/{name}/idea")
    assert answer.status_code == 404
    assert "Traceback" not in answer.text


# The command


def test_only_this_computer_can_open_it(monkeypatch):
    """There is no login, so nobody else may reach it."""
    listening, opened = [], []
    monkeypatch.setattr(
        uvicorn.Server, "run", lambda server, sockets: listening.append(sockets[0].getsockname())
    )
    monkeypatch.setattr(cli.typer, "launch", opened.append)
    result = CliRunner().invoke(cli.app, ["web", "--port", str(free_port())])
    assert result.exit_code == 0, result.output
    [(address, port)] = listening
    assert address == "127.0.0.1"
    assert opened == [f"http://127.0.0.1:{port}"]
    assert opened[0] in result.output and "Your ideas and notes are saved." in result.output


def test_a_port_that_is_in_use_is_explained():
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        result = CliRunner().invoke(cli.app, ["web", "--no-open", "--port", str(port)])
    assert result.exit_code == 1
    assert f"Port {port} is in use." in result.output and "--port" in result.output


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]
