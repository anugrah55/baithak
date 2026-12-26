import asyncio
import json
import re
from datetime import date

import pytest

from baithak.card import load_card
from baithak.llm.fake import fake_reply
from baithak.personas.describe import Person
from baithak.personas.jobs import load_job_groups
from baithak.personas.money import Money
from baithak.personas.people import Filters
from baithak.prepare import Pitch
from baithak.report.analyse import (
    STANDARD_QUESTIONS,
    _about_the_past,
    analyse,
    write_questions,
)
from baithak.report.results import WARNING, Quote, make_results
from baithak.report.write import make_up, write_report
from baithak.simulate.group import Grouping, Said, Theme, label
from tests.crowd import crowd
from tests.helpers import a_client
from tests.test_card import EXAMPLE
from tests.test_group import ANSWERS

CARD = load_card(EXAMPLE)
PITCH = Pitch(what_it_is="Tiffin", price="₹2,600 per month", where="Indore", channel="WhatsApp")
FILTERS = Filters(state="Madhya Pradesh", districts=("Indore",), zone="urban")
MONEY = Money(
    household_size=1,
    monthly_household_spend_band="₹10,000 to ₹15,000",
    price_sensitivity="high",
    usual_payment="upi",
    who_decides="alone",
)


def person(number):
    return Person(
        number=number,
        id=f"fake-{number}",
        in_target=True,
        sex="female",
        age=20 + number % 40,
        marital_status="never_married",
        education="Middle",
        job="FAKE clerk",
        job_group=("office", "teaching", "trades")[number % 3],
        district="Indore",
        money=MONEY,
        described_as="FAKE",
    )


PEOPLE = {number: person(number) for number in (1, 2, 3, 4, 5, 99)}


def said(*pairs):
    return tuple(Said(person=who, position=position) for who, position in pairs)


THEMES = (
    Theme(
        letter="A", name="FAKE daam", concern="FAKE costs a lot", said=said((1, 0), (2, 0), (3, 0))
    ),
    Theme(letter="B", name="FAKE swaad", concern="FAKE dull food", said=said((4, 0), (4, 1))),
)


def results_with(analysis=None, interview=None, grouping=None, answers=ANSWERS):
    questions = asyncio.run(write_questions(a_client_for(crowd), CARD, THEMES))
    return make_results(
        card=CARD,
        pitch=PITCH,
        filters=FILTERS,
        people=PEOPLE,
        answers=answers,
        grouping=grouping or Grouping(themes=THEMES, fits_none=said((1, 1))),
        analysis=analysis,
        interview=interview or questions,
        run_no=1,
        made_on=date(2026, 12, 26),
        notes=["FAKE note"],
        rupees_with_gst=1.234,
        reused_rupees_with_gst=0.0,
    )


@pytest.fixture(autouse=True)
def _client_settings(settings):
    a_client_for.settings = settings


def a_client_for(script):
    return a_client(a_client_for.settings, script)


def run_analysis(script=crowd):
    client = a_client_for(script)
    return asyncio.run(analyse(client, CARD, PITCH, THEMES, PEOPLE, ANSWERS)), client


def report_of(results):
    return write_report(results, PEOPLE, load_job_groups())


def test_counts_are_people_with_a_usable_answer():
    results = results_with()
    assert (results.asked, results.answered) == (6, 5)
    assert [theme.people for theme in results.themes] == [3, 1]
    report = report_of(results)
    assert "**3 of 5 simulated people**" in report
    assert "**1 of 5 simulated people**" in report  # said it twice, still one person
    assert "1 more gave no usable answer" in report


def test_every_quote_is_labelled_in_the_report_and_in_the_file():
    results = results_with()
    report = report_of(results)
    for line in report.splitlines():
        if re.search(r'"FAKE', line):
            assert line.startswith("- [simulated] ")
    for theme in json.loads(results.model_dump_json())["themes"]:
        assert all(quote["simulated"] is True for quote in theme["quotes"])
    with pytest.raises(ValueError, match="simulated"):
        Quote(simulated=False, person=1, said_by="FAKE", text="FAKE")


def test_what_the_analysis_says_about_people_is_labelled_too():
    analysis, _ = run_analysis()
    report = report_of(results_with(analysis))
    assert report.count("Why it is risky [simulated]: FAKE reason") == 5
    assert "**More open [simulated]:** FAKE leaned in" in report
    assert "**Less open [simulated]:** FAKE held back" in report


def test_a_long_list_of_concerns_comes_with_a_warning():
    many = tuple(
        Theme(letter=label(place), name="FAKE", concern="FAKE", said=said((1, 0)))
        for place in range(21)
    )
    longer = report_of(results_with(grouping=Grouping(themes=many, fits_none=())))
    assert "This run lists 21 separate concerns, more than the 20 asked for." in longer
    shorter = report_of(results_with(grouping=Grouping(themes=many[:20], fits_none=())))
    assert "Read related concerns together" not in shorter


def test_a_failed_look_for_repeats_is_mentioned():
    unsure = Grouping(themes=THEMES, fits_none=(), may_repeat=True)
    assert "may be the same one" in report_of(results_with(grouping=unsure))
    assert "may be the same one" not in report_of(results_with())


def test_the_report_opens_with_the_warning_and_ends_with_the_credit():
    results = results_with()
    report = report_of(results)
    assert report.splitlines()[2] == "> **SIMULATED. This is not market research.**"
    assert "26 December 2026" in report and "₹1.23 with GST" in report
    assert "Nemotron-Personas-India" in report.splitlines()[-1]
    assert "CC BY 4.0" in report.splitlines()[-1]
    assert "testimonial" in results.warning == WARNING


def test_there_is_no_forecast_of_any_kind():
    analysis, _ = run_analysis()
    report = report_of(results_with(analysis))
    for banned in ("%", "per cent", "conversion", "revenue", "will buy", "would consider"):
        assert banned not in report
    assert "would_consider" not in results_with(analysis).model_dump_json()


def test_quotes_come_from_different_people_and_match_their_words():
    first, second = results_with().themes
    assert [quote.text for quote in first.quotes] == ["FAKE daam zyada", "FAKE daam mehenga"]
    assert [quote.person for quote in second.quotes] == [4]


def test_objections_that_fit_no_theme_are_shown_too():
    report = report_of(results_with())
    assert "### Did not fit any concern above" in report
    assert '"FAKE swaad kharab"' in report


def test_objections_the_model_did_not_sort_are_not_said_to_fit_nothing():
    failed = Grouping(themes=THEMES, fits_none=(), failed=said((1, 1)))
    report = report_of(results_with(grouping=failed))
    assert "### Did not fit any concern above" not in report
    assert "### Not sorted" in report
    assert "some counts above may be too low" in report


def test_the_assumptions_point_to_their_concerns():
    analysis, _ = run_analysis()
    report = report_of(results_with(analysis))
    assert report.count("Concerns behind it:") == 5
    assert "Concerns behind it: B (FAKE swaad)" in report


def test_the_analysis_never_sees_anyones_gender_or_place():
    _, client = run_analysis()
    sent = client.provider.requests[0].messages[1].content
    assert "FAKE clerk" in sent
    assert MONEY.monthly_household_spend_band not in sent
    assert not re.search(r"\b(?:female|male|woman|man)\b", sent)


def test_ages_and_spending_are_listed_in_order():
    bands = ["₹10,000 to ₹15,000", "under ₹5,000", "₹5,000 to ₹7,500"]
    crowded = [
        person(n).model_copy(
            update={"money": MONEY.model_copy(update={"monthly_household_spend_band": band})}
        )
        for n, band in enumerate(bands, 1)
    ]
    rows = [value for name, value, *_ in make_up(crowded, load_job_groups()) if "spend" in name]
    assert rows == ["under ₹5,000", "₹5,000 to ₹7,500", "₹10,000 to ₹15,000"]


def test_a_refused_analysis_is_tried_again_with_the_reason():
    def counting_once(request):
        reply = crowd(request)
        if len(request.messages) > 2:
            return reply
        return fake_reply(reply.text.replace("FAKE reason", "FAKE 30 people said so"))

    analysis, client = run_analysis(counting_once)
    assert analysis is not None
    refused, correction = client.provider.requests[1].messages[-2:]
    assert refused.role == "assistant" and "FAKE 30 people" in refused.content
    assert "leave out numbers you were not given: 30" in correction.content


def test_the_analysis_is_told_who_was_open_to_it():
    """Left to work this out alone, a model once wrote that someone who said no had said maybe."""
    _, client = run_analysis()
    sent = client.provider.requests[0].messages[1].content
    open_to_it, _, not_open = sent.partition("Not open to it: they said no\n")
    assert "Open to it: they said yes or maybe\n- nobody" in open_to_it
    assert not_open.count("\n- ") == 4


def test_whom_to_find_must_be_in_english():
    def in_hinglish(request):
        reply = json.loads(crowd(request).text)
        whom = "Aise office-goers ko dhoondiye jo ghar se door rehte hain"
        return fake_reply(json.dumps({**reply, "whom_to_find_in_english": whom}))

    guide = asyncio.run(write_questions(a_client_for(in_hinglish), CARD, THEMES))
    assert not guide.written_by_model


def find(whom, card=CARD):
    """The interview guide when the model answers with these words."""

    def says(request):
        reply = json.loads(crowd(request).text)
        return fake_reply(json.dumps({**reply, "whom_to_find_in_english": whom}))

    return asyncio.run(write_questions(a_client_for(says), card, THEMES))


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


def test_the_analysis_cannot_mention_religion_either():
    def mentions_it(request):
        return fake_reply(crowd(request).text.replace("FAKE held back", "FAKE Hindu families"))

    analysis, client = run_analysis(mentions_it)
    assert analysis is None
    assert "leave out religion, caste and community: hindu" in (
        client.provider.requests[1].messages[-1].content
    )


def test_a_made_up_count_is_refused_and_the_report_still_works():
    def counting(request):
        text = crowd(request).text.replace("FAKE reason", "FAKE 30 people said so")
        return fake_reply(text)

    analysis, client = run_analysis(counting)
    assert analysis is None
    assert len(client.provider.requests) == 2
    assert "The model gave no usable list" in report_of(results_with(analysis))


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
    guide = asyncio.run(write_questions(client, CARD, THEMES))
    assert not guide.written_by_model
    assert guide.questions == STANDARD_QUESTIONS["hinglish"]
    assert "These are standard questions" in report_of(results_with(interview=guide))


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


def test_many_near_duplicates_lead_to_a_warning():
    same = [one.model_copy(update={"person": n}) for n, one in enumerate([ANSWERS[4]] * 5, 1)]
    copies = [
        one.model_copy(
            update={
                "reaction": one.reaction.model_copy(
                    update={"first_reaction": "FAKE mujhe iski zaroorat nahi lagti abhi"}
                )
            }
        )
        for one in same
    ]
    nothing = Grouping(themes=(), fits_none=())
    report = report_of(results_with(answers=copies, grouping=nothing))
    assert "5 of 5 simulated people gave the same reasons as someone else" in report
    assert "Nobody raised an objection" in report
    assert "gave the same reasons" not in report_of(results_with())
