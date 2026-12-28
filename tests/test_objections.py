import asyncio

import pytest

from baithak.card import load_card
from baithak.errors import BaithakError
from baithak.llm.fake import fake_reply
from baithak.objections import (
    LISTS,
    TOP,
    Line,
    ask_for_lists,
    leave_out_religion,
    put_in_order,
)
from baithak.prepare import Pitch
from tests.crowd import CONCERNS, crowd
from tests.helpers import a_client
from tests.test_card import EXAMPLE

CARD = load_card(EXAMPLE)
PITCH = Pitch(what_it_is="Tiffin", price="₹2,600 per month", where="Indore", channel="WhatsApp")


def a_list(*words):
    return [Line(name=f"FAKE {word}", concern=f"FAKE people worry about {word}") for word in words]


def test_every_list_answers_the_same_question_without_seeing_the_others(settings):
    client = a_client(settings, crowd)
    lists = asyncio.run(ask_for_lists(client, CARD, PITCH, run_no=4))
    assert [len(lines) for lines in lists] == [TOP] * LISTS
    asked = client.provider.requests
    assert len({request.messages for request in asked}) == 1
    assert {(request.run_no, request.call_no) for request in asked} == {(4, 0), (4, 1), (4, 2)}


def test_a_missing_list_stops_the_run_and_says_what_to_do(settings):
    def second_fails(request):
        return fake_reply("") if request.call_no == 1 else crowd(request)

    with pytest.raises(BaithakError, match=r"no usable list.*run this again"):
        asyncio.run(ask_for_lists(a_client(settings, second_fails), CARD, PITCH))


def test_every_line_stays_and_gets_a_letter_of_its_own(settings):
    lists = asyncio.run(ask_for_lists(a_client(settings, crowd), CARD, PITCH))
    concerns = put_in_order(lists)
    assert len(concerns) == len({concern.letter for concern in concerns}) == LISTS * TOP
    assert {(one.list_no, one.rank, one.text) for one in concerns} == {
        (list_no, rank, line.text)
        for list_no, lines in enumerate(lists, 1)
        for rank, line in enumerate(lines, 1)
    }


def test_what_is_high_on_any_list_comes_first():
    lists = [a_list("safai", "deri", "swaad"), a_list("daam", "chhutti"), a_list("canteen")]
    concerns = put_in_order(lists)
    assert [one.name for one in concerns] == [
        f"FAKE {word}" for word in ("safai", "daam", "canteen", "deri", "chhutti", "swaad")
    ]
    assert [one.letter for one in concerns] == ["A", "B", "C", "D", "E", "F"]


def test_lines_with_similar_words_stand_together():
    """Every line is about the lunch. That alone does not make two of them alike."""
    lists = [
        [
            Line(name="FAKE dirty kitchen", concern="FAKE lunch comes from a dirty kitchen"),
            Line(name="FAKE slow WhatsApp", concern="FAKE ordering lunch on WhatsApp is slow"),
        ],
        [
            Line(name="FAKE costs too much", concern="FAKE lunch costs more than the canteen"),
            Line(name="FAKE unseen kitchen", concern="FAKE lunch comes from an unseen kitchen"),
        ],
        [
            Line(name="FAKE high cost", concern="FAKE lunch in the canteen costs less"),
            Line(name="FAKE WhatsApp chore", concern="FAKE ordering lunch is a WhatsApp chore"),
        ],
    ]
    assert [one.name.removeprefix("FAKE ") for one in put_in_order(lists)] == [
        "dirty kitchen",
        "unseen kitchen",
        "costs too much",
        "high cost",
        "slow WhatsApp",
        "WhatsApp chore",
    ]


def test_no_lines_are_no_problem():
    assert put_in_order([[], []]) == []


def test_lines_about_religion_are_left_out_unless_the_card_brings_it_up():
    lists = [
        a_list("daam"),
        [Line(name="FAKE fasting", concern="FAKE no option for Navratri"), *a_list("deri")],
    ]
    kept, left_out = leave_out_religion(lists, CARD)
    assert ([len(lines) for lines in kept], left_out) == ([1, 1], 1)
    festive = CARD.model_copy(update={"what_it_is": "Fasting lunch box for Navratri"})
    assert leave_out_religion(lists, festive) == (lists, 0)


def test_the_stand_in_adds_something_on_every_list():
    """Otherwise no test could tell whether the second and third list are used at all."""
    assert LISTS == 3 and len(CONCERNS) == TOP + 3
