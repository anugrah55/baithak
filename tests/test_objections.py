import asyncio
import json

import pytest

from baithak.card import load_card
from baithak.errors import BaithakError
from baithak.llm.fake import fake_reply
from baithak.objections import (
    LISTS,
    TOP,
    Line,
    ask_for_lists,
    in_order,
    leave_out_religion,
    link,
    merge,
)
from baithak.prepare import Pitch
from tests.crowd import CONCERNS, crowd
from tests.helpers import a_client
from tests.test_card import EXAMPLE

CARD = load_card(EXAMPLE)
PITCH = Pitch(what_it_is="Tiffin", price="₹2,600 per month", where="Indore", channel="WhatsApp")


def a_list(*words):
    return [Line(name=f"FAKE {word}", concern=f"FAKE people worry about {word}") for word in words]


def merged(settings, lists, script=crowd):
    client = a_client(settings, script)
    return asyncio.run(merge(client, lists)), client.provider.requests


def names(concerns):
    return [concern.name.removeprefix("FAKE ") for concern in concerns]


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


def test_merging_loses_no_concern_and_links_every_line_once(settings):
    lists = asyncio.run(ask_for_lists(a_client(settings, crowd), CARD, PITCH))
    concerns, _ = merged(settings, lists)
    said = {line.name for lines in lists for line in lines}
    assert len(said) == TOP + 2
    assert sorted(names(concerns)) == sorted(name.removeprefix("FAKE ") for name in said)
    linked = [place for concern in concerns for place in concern.lines]
    assert sorted(linked, key=lambda p: (p.list_no, p.rank)) == in_order(lists)[0]
    for concern in concerns:
        for place in concern.lines:
            assert lists[place.list_no - 1][place.rank - 1].name == concern.name


def test_a_line_is_only_compared_with_earlier_lists(settings):
    _, (request,) = merged(settings, [a_list("daam", "swaad"), a_list("deri"), a_list("daam")])
    looks = request.reply_schema["properties"]
    assert list(looks) == ["C", "D"]
    assert "List 2\nC. FAKE deri: FAKE people worry about deri" in request.messages[1].content
    schema = json.dumps(request.reply_schema)
    assert '["A", "B", "none"]' in schema and '["A", "B", "C", "none"]' in schema


def test_a_repeat_of_a_repeat_is_still_one_concern_in_its_first_words():
    lists = [
        a_list("daam"),
        [Line(name="FAKE mehenga", concern="FAKE")],
        [Line(name="FAKE paisa", concern="FAKE")],
    ]
    (concern,) = link(lists, {1: 0, 2: 1})
    assert (concern.name, concern.lists, len(concern.lines)) == ("FAKE daam", 3, 3)


def test_what_comes_back_most_goes_first_and_then_what_a_list_puts_high():
    lists = [a_list("daam", "swaad", "deri"), a_list("safai", "deri"), a_list("canteen")]
    concerns = link(lists, {4: 2})
    assert names(concerns) == ["deri", "daam", "safai", "canteen", "swaad"]
    assert [concern.letter for concern in concerns] == ["A", "B", "C", "D", "E"]


def test_two_lines_of_one_list_count_as_one_list():
    (concern,) = link([a_list("daam"), a_list("mehenga", "paisa")], {1: 0, 2: 0})
    assert (concern.lists, len(concern.lines)) == (2, 3)


def test_one_list_needs_no_merging_and_no_list_is_no_problem(settings):
    concerns, requests = merged(settings, [a_list("daam", "swaad")])
    assert (names(concerns), requests) == (["daam", "swaad"], [])
    assert merged(settings, [[], []]) == ([], [])


def test_a_failed_merge_says_so(settings):
    concerns, _ = merged(settings, [a_list("daam"), a_list("daam")], lambda r: fake_reply(""))
    assert concerns is None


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
