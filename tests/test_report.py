import asyncio
import json
from datetime import date

import pytest

from baithak.card import load_card
from baithak.llm.fake import fake_reply
from baithak.objections import Line, put_in_order
from baithak.prepare import Pitch
from baithak.report.analyse import (
    STANDARD_QUESTIONS,
    _about_the_past,
    find_assumptions,
    write_questions,
)
from baithak.report.results import WARNING, Results
from baithak.report.write import write_report
from tests.crowd import crowd
from tests.helpers import a_client
from tests.test_card import EXAMPLE

CARD = load_card(EXAMPLE)
PITCH = Pitch(what_it_is="Tiffin", price="₹2,600 per month", where="Indore", channel="WhatsApp")
DAAM = Line(name="FAKE daam", concern="FAKE costs a lot")
SWAAD = Line(name="FAKE swaad", concern="FAKE dull food")
CONCERNS = put_in_order([[DAAM, SWAAD], [DAAM]])


@pytest.fixture(autouse=True)
def _client_settings(settings):
    a_client_for.settings = settings


def a_client_for(script):
    return a_client(a_client_for.settings, script)


def results_with(**changes):
    values = {
        "card": CARD,
        "pitch": PITCH,
        "run_no": 1,
        "made_on": date(2026, 12, 27),
        "written_by": "fake-model",
        "left_out": 0,
        "concerns": CONCERNS,
        "assumptions": None,
        "interview": asyncio.run(write_questions(a_client_for(crowd), CARD, CONCERNS)),
        "rupees_with_gst": 0.149,
        "reused_rupees_with_gst": 0.0,
    }
    return Results(**{**values, **changes})


def run_analysis(script=crowd):
    client = a_client_for(script)
    return asyncio.run(find_assumptions(client, CARD, PITCH, CONCERNS)), client


def test_the_report_opens_with_the_warning():
    results = results_with()
    report = write_report(results)
    assert report.splitlines()[2] == "> **SIMULATED. This is not market research.**"
    assert "A language model (fake-model) wrote everything below" in report
    assert "Nobody real was asked" in report
    assert "27 December 2026" in report and "₹0.15 with GST" in report
    assert "testimonial" in results.warning == WARNING


def test_what_the_model_says_about_customers_is_labelled():
    assumptions, _ = run_analysis()
    report = write_report(results_with(assumptions=assumptions))
    assert "## What may put people off [simulated]" in report
    assert report.count("Why it is risky [simulated]: FAKE reason") == 5
    with pytest.raises(ValueError, match="simulated"):
        results_with(simulated=False)


def test_every_line_has_its_own_heading():
    report = write_report(results_with())
    assert (
        "- **A. FAKE daam.** FAKE costs a lot\n"
        "- **B. FAKE daam.** FAKE costs a lot\n"
        "- **C. FAKE swaad.** FAKE dull food\n"
    ) in report
    assert "some lines repeat each other" in report
    assert "does not mean that it is common or serious" in report


def test_there_is_no_forecast_of_any_kind():
    assumptions, _ = run_analysis()
    report = write_report(results_with(assumptions=assumptions))
    for banned in ("%", "per cent", "conversion", "revenue", "will buy", "would consider"):
        assert banned not in report


def test_the_report_says_what_the_model_was_told():
    report = write_report(results_with())
    for line in PITCH.text().splitlines():
        assert f"- {line}" in report
    assert "- Who it is for: Office-goers living away from family" in report


def test_the_assumptions_point_to_every_line_behind_them():
    """The model names a concern, and two lists may have used the same name."""
    assumptions, client = run_analysis()
    report = write_report(results_with(assumptions=assumptions))
    assert report.count("Concerns behind it:") == 5
    assert "Concerns behind it: A (FAKE daam), B (FAKE daam)" in report
    assert "Concerns behind it: C (FAKE swaad)" in report
    assert "A. FAKE" not in client.provider.requests[0].messages[1].content


@pytest.mark.parametrize("test", ["Ask if they would pay", "Find out who is willing to pay"])
def test_a_test_that_asks_what_people_would_do_is_refused(test):
    def asks_what_if(request):
        reply = crowd(request)
        return (
            reply
            if len(request.messages) > 2
            else fake_reply(reply.text.replace("FAKE test", test))
        )

    assumptions, client = run_analysis(asks_what_if)
    assert [one.cheap_test for one in assumptions] == ["FAKE test"] * 5
    assert "not at what they would do" in client.provider.requests[1].messages[-1].content


def test_without_concerns_there_is_nothing_to_ask_the_model():
    client = a_client_for(crowd)
    assert asyncio.run(find_assumptions(client, CARD, PITCH, [])) is None
    assert client.provider.requests == []


def test_a_refused_analysis_is_tried_again_with_the_reason():
    def counting_once(request):
        reply = crowd(request)
        if len(request.messages) > 2:
            return reply
        return fake_reply(reply.text.replace("FAKE reason", "FAKE 30 people said so"))

    assumptions, client = run_analysis(counting_once)
    assert assumptions is not None
    refused, correction = client.provider.requests[1].messages[-2:]
    assert refused.role == "assistant" and "FAKE 30 people" in refused.content
    assert "leave out numbers you were not given: 30" in correction.content


def test_a_made_up_count_is_refused_and_the_report_still_works():
    def counting(request):
        return fake_reply(crowd(request).text.replace("FAKE reason", "FAKE 30 people said so"))

    assumptions, client = run_analysis(counting)
    assert assumptions is None
    assert len(client.provider.requests) == 2
    assert "The model gave no usable list" in write_report(results_with())


def test_the_analysis_cannot_mention_religion():
    def mentions_it(request):
        return fake_reply(crowd(request).text.replace("FAKE reason", "FAKE Hindu families"))

    assumptions, client = run_analysis(mentions_it)
    assert assumptions is None
    assert "leave out religion, caste and community: hindu" in (
        client.provider.requests[1].messages[-1].content
    )


def test_whom_to_find_must_be_in_english():
    def in_hinglish(request):
        reply = json.loads(crowd(request).text)
        whom = "Aise office-goers ko dhoondiye jo ghar se door rehte hain"
        return fake_reply(json.dumps({**reply, "whom_to_find_in_english": whom}))

    guide = asyncio.run(write_questions(a_client_for(in_hinglish), CARD, CONCERNS))
    assert not guide.written_by_model


def find(whom, card=CARD):
    """The interview guide when the model answers with these words."""

    def says(request):
        reply = json.loads(crowd(request).text)
        return fake_reply(json.dumps({**reply, "whom_to_find_in_english": whom}))

    return asyncio.run(write_questions(a_client_for(says), card, CONCERNS))


@pytest.mark.parametrize(
    "whom",
    [
        "Hindu families who live near the office",
        "Office workers you meet outside a temple",
        "People of an upper caste in Vijay Nagar",
        "A family man who works in the same area",
    ],
)
def test_nobody_is_picked_by_religion_caste_or_gender(whom):
    guide = find(whom)
    assert not guide.written_by_model
    assert guide.whom_to_find.startswith("Office-goers living away from family, in Indore.")


def test_words_from_the_card_itself_are_fine():
    sweets = CARD.model_copy(
        update={"what_it_is": "A box of Diwali sweets", "target": "Working women in offices"}
    )
    whom = "Women who bought Diwali gifts for their office last year"
    assert find(whom, sweets).whom_to_find == whom


@pytest.mark.parametrize(
    "question",
    [
        "Would you pay for this service?",
        "Kya aap isse khareedenge?",
        "क्या आप इसे खरीदेंगे?",
        "क्या आप अगले महीने इसे लेंगी?",
        "Will you try it next month?",
        "Kya aap batayenge ki aap kitna paisa denge?",
        "Would you tell me what you would pay?",
    ],
)
def test_questions_about_the_future_are_replaced_by_standard_ones(question):
    def asks_about_the_future(request):
        reply = json.loads(crowd(request).text)
        return fake_reply(json.dumps({**reply, "questions": [question] * 5}))

    client = a_client_for(asks_about_the_future)
    guide = asyncio.run(write_questions(client, CARD, CONCERNS))
    assert not guide.written_by_model
    assert guide.questions == STANDARD_QUESTIONS["hinglish"]
    assert "These are standard questions" in write_report(results_with(interview=guide))


@pytest.mark.parametrize("language", ["english", "hinglish", "hindi"])
def test_questions_about_last_time_are_accepted(language):
    polite = (
        "Sabse bada challenge kya tha pichhli baar?",
        "Kya aap batayenge ki pichhli baar aapne kya kiya tha?",
        "Kya aap bata denge ki usme kitna kharcha hua tha?",
        "क्या आप बताएंगे कि पिछली बार क्या हुआ था?",
        "Would you tell me about the last time you ate out at lunch?",
    )
    for question in (*STANDARD_QUESTIONS[language], *polite):
        assert _about_the_past(question) == question
