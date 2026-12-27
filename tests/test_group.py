import asyncio
import json

import pytest

from baithak.errors import BaithakError
from baithak.llm.fake import fake_reply
from baithak.simulate.group import (
    NamedConcern,
    Said,
    Theme,
    group_objections,
    label,
    objections_in,
    rank,
)
from baithak.simulate.react import Answer
from baithak.simulate.sameness import near_duplicates, same_concerns
from tests.crowd import crowd
from tests.helpers import a_client


def answer(person, *objections, in_target=True, first=None):
    return Answer(
        person=person,
        in_target=in_target,
        model="fake",
        reaction={
            "today_i": "FAKE today",
            "first_reaction": first or f"FAKE first of {person}",
            "would_consider": "no",
            "objections": [{"category": "other", "text": text} for text in objections],
            "price_reaction": "fair",
            "questions_before_buying": [],
            "who_else_decides": "",
            "what_would_change_my_mind": "",
        },
    )


SILENT = Answer(person=99, in_target=True, model="fake", reaction=None, problem="empty")
ANSWERS = [
    answer(1, "FAKE daam zyada", "FAKE swaad kharab"),
    answer(2, "FAKE daam mehenga"),
    answer(3, "FAKE daam bahut"),
    answer(4, "FAKE swaad pheeka", "FAKE swaad same roz"),
    answer(5),
    SILENT,
]


def group(settings, answers, script=crowd):
    client = a_client(settings, script)
    return asyncio.run(group_objections(client, answers)), client


def test_every_objection_ends_up_in_exactly_one_place(settings):
    many = [
        answer(n, *(f"FAKE {word} {n}" for word in words))
        for n, words in enumerate([("daam", "swaad", "deri"), ("safai",), ("daam", "deri")] * 15, 1)
    ]
    result, client = group(settings, many)
    placed = [said for theme in result.themes for said in theme.said] + list(result.fits_none)
    assert sorted(placed, key=str) == sorted((o.where for o in objections_in(many)), key=str)
    assert len(placed) == len(set(placed)) == 90
    # name, look for repeats, sort by 25, join
    assert len(client.provider.requests) == 1 + 1 + 4 + 1


def test_themes_link_back_to_the_words_behind_them(settings):
    result, _ = group(settings, ANSWERS)
    price, taste = result.themes
    assert (price.letter, price.name) == ("A", "FAKE daam")
    assert price.said == (
        Said(person=1, position=0),
        Said(person=2, position=0),
        Said(person=3, position=0),
    )
    assert {said.person for said in taste.said} == {1, 4}


def test_a_concern_that_is_listed_twice_becomes_one_theme(settings):
    def stutters(request):
        reply = crowd(request)
        if request.reply_name != "Concerns":
            return reply
        once = json.loads(reply.text)["concerns"]
        again = {"name": "FAKE daam again", "concern": "FAKE daam"}
        return fake_reply(json.dumps({"concerns": [*once, again]}))

    result, _ = group(settings, ANSWERS, stutters)
    assert [theme.name for theme in result.themes] == ["FAKE daam", "FAKE swaad"]
    assert len(result.themes[0].said) == 3


@pytest.mark.parametrize("look", ["Repeats", "Changes"])
def test_a_failed_look_for_repeats_is_reported(settings, look):
    def broken(request):
        return fake_reply("") if request.reply_name == look else crowd(request)

    result, _ = group(settings, ANSWERS, broken)
    assert result.may_repeat and len(result.themes) == 2
    assert not group(settings, ANSWERS)[0].may_repeat


def test_concerns_that_one_change_settles_are_joined_and_ranked_again(settings):
    """Two small concerns pass a bigger one together. Nothing that was said gets lost."""

    def joins(*changes):
        text = json.dumps({"changes": [{"change": "FAKE", "settles": one} for one in changes]})
        return lambda request: (
            fake_reply(text) if request.reply_name == "Changes" else crowd(request)
        )

    answers = [
        *(answer(n, "FAKE daam zyada") for n in (1, 2, 3)),
        *(answer(n, "FAKE deri hogi") for n in (4, 5)),
        *(answer(n, "FAKE swaad kharab") for n in (6, 7)),
        answer(8, "FAKE safai nahi"),
    ]
    alone, _ = group(settings, answers)
    assert [(theme.letter, len(theme.said)) for theme in alone.themes] == [
        ("A", 3),
        ("B", 2),
        ("C", 2),
        ("D", 1),
    ]
    # B comes twice and D is forgotten: B counts once, and D stays on its own.
    result, _ = group(settings, answers, joins(["C", "B"], ["A", "B"]))
    assert [(theme.name, len(theme.said)) for theme in result.themes] == [
        (alone.themes[1].name, 4),
        ("FAKE daam", 3),
        ("FAKE safai", 1),
    ]


def test_a_very_long_list_of_concerns_is_cut_and_nothing_gets_lost(settings):
    """The solar comparison stopped twice because the model named 46 to 64 concerns, not 20."""
    names = ["FAKE daam", *(f"FAKE word{'x' * n}" for n in range(62)), "FAKE swaad"]
    long_list = json.dumps({"concerns": [{"name": name, "concern": "FAKE"} for name in names]})
    sizes = []

    def endless(request):
        if request.reply_name == "Repeats":
            sizes.append(len(request.reply_schema["properties"]))
        first_round = request.reply_name == "Concerns" and not sizes
        return fake_reply(long_list) if first_round else crowd(request)

    result, _ = group(settings, ANSWERS, endless)
    assert sizes == [40]
    assert [theme.name for theme in result.themes] == ["FAKE daam", "FAKE swaad"]
    assert result.fits_none == ()


def test_objections_that_fit_nothing_get_a_second_chance(settings):
    """The first list of concerns misses one, so a second round names it."""
    rounds = []

    def forgetful(request):
        reply = crowd(request)
        if request.reply_name == "Concerns":
            rounds.append(request)
            if len(rounds) == 1:
                concerns = json.loads(reply.text)["concerns"]
                kept = [one for one in concerns if one["name"] != "FAKE swaad"]
                return fake_reply(json.dumps({"concerns": kept}))
        return reply

    result, _ = group(settings, ANSWERS, forgetful)
    assert [theme.name for theme in result.themes] == ["FAKE daam", "FAKE swaad"]
    covered, _, still_open = rounds[1].messages[1].content.partition("What puts them off")
    assert "FAKE daam" in covered and "daam" not in still_open
    assert result.fits_none == ()


def test_objections_the_model_fails_to_sort_are_reported_not_lost(settings):
    def broken(request):
        return fake_reply("") if request.reply_name == "Sorted" else crowd(request)

    result, _ = group(settings, ANSWERS, broken)
    assert result.themes == result.fits_none == ()
    assert len(result.failed) == 6


def test_a_run_without_a_list_of_concerns_stops_and_says_so(settings):
    with pytest.raises(BaithakError, match="could not sort the objections"):
        group(settings, ANSWERS, lambda request: fake_reply(""))


def test_the_model_cannot_add_numbers_to_a_concern(settings):
    def counting(request):
        concern = {"name": "FAKE", "concern": "FAKE 14 people said so"}
        text = json.dumps({"concerns": [concern]})
        return fake_reply(text) if request.reply_name == "Concerns" else crowd(request)

    with pytest.raises(BaithakError, match="wrong_shape"):
        group(settings, ANSWERS, counting)


def test_nobody_objecting_makes_no_calls(settings):
    result, client = group(settings, [answer(1), SILENT])
    assert result.themes == result.fits_none == ()
    assert client.provider.requests == []


def test_themes_are_ranked_by_different_people_not_by_mentions():
    def theme(name, *people):
        said = [Said(person=person, position=n) for n, person in enumerate(people)]
        return NamedConcern(name=name, concern=name), said

    ranked = rank(
        [
            theme("one person three times", 1, 1, 1),
            theme("two, both in the target", 1, 2),
            theme("three, none in the target", 7, 8, 9),
            theme("nobody"),
            theme("three, two in the target", 1, 2, 7),
        ],
        target={1, 2, 3},
    )
    assert [concern.name for concern, _ in ranked] == [
        "three, two in the target",
        "three, none in the target",
        "two, both in the target",
        "one person three times",
    ]


def test_labels_do_not_run_out():
    assert [label(place) for place in (0, 25, 26, 27, 52)] == ["A", "Z", "AA", "AB", "BA"]


def test_near_duplicates_are_people_who_said_nearly_the_same():
    words = "mujhe yeh bahut mehenga lagta hai aur main ghar se khana lata hoon"
    answers = [
        answer(1, first=words),
        answer(2, first=words.upper() + "!"),
        answer(3, first="canteen ka khana theek hai, mujhe kuch aur nahi chahiye abhi"),
        SILENT,
    ]
    assert near_duplicates(answers) == {1, 2}


def test_people_with_the_same_reasons_in_other_words_sound_alike():
    def theme(letter, *people):
        said = tuple(Said(person=person, position=0) for person in people)
        return Theme(letter=letter, name="FAKE", concern="FAKE", said=said)

    # 1 and 2 raise A and B. 3 adds C. 4 and 5 only raise A, which says little.
    themes = [theme("A", 1, 2, 3, 4, 5), theme("B", 1, 2, 3), theme("C", 3)]
    assert same_concerns(themes) == {1, 2}
