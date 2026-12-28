import asyncio
import json

import pytest

from baithak.card import load_card
from baithak.errors import BaithakError, ConfigError
from baithak.llm.fake import fake_reply
from baithak.personas.clean import load_blocked_words
from baithak.personas.jobs import load_job_groups
from baithak.personas.people import Filters
from baithak.prepare import (
    Pitch,
    Prepared,
    filters_in_words,
    fingerprint,
    load_prepared,
    prepared_file,
    save_prepared,
    write_filters,
    write_pitch,
)
from tests.helpers import a_client
from tests.test_card import EXAMPLE

SAID = {
    "jobs": ["office"],
    "age_from": 18,
    "age_to": 60,
    "sex": "any",
    "marital_status": [],
    "education_at_least": "any",
    "lives_without_family": True,
    "not_in_the_list": "",
}


@pytest.fixture
def card():
    return load_card(EXAMPLE)


def answering(answer):
    return lambda request: fake_reply(json.dumps(answer, ensure_ascii=False))


def filters_for(settings, card, **changes):
    client = a_client(settings, answering({**SAID, **changes}))
    return asyncio.run(
        write_filters(
            client, card, "Madhya Pradesh", ("Indore",), load_job_groups(), load_blocked_words()
        )
    )


def test_the_model_never_sees_who_it_is_for_or_what_the_founder_hopes(settings, card):
    client = a_client(settings, answering({"what_it_is": "Lunch tiffin", "channel": "WhatsApp"}))
    pitch = asyncio.run(write_pitch(client, card))
    sent = "".join(message.content for message in client.provider.requests[0].messages)
    for private in (card.name, card.target, card.today_they, *card.want_to_learn):
        assert private not in sent
        assert private not in pitch.text()


def test_price_and_place_are_copied_from_the_card(settings, card):
    client = a_client(settings, answering({"what_it_is": "Lunch tiffin", "channel": "WhatsApp"}))
    assert asyncio.run(write_pitch(client, card)).text() == (
        "What it is: Lunch tiffin\n"
        "Where: Indore, Madhya Pradesh\n"
        "How to get it: WhatsApp\n"
        "Price: ₹2,600 per month"
    )


def test_a_made_up_number_in_the_pitch_is_refused(settings, card):
    client = a_client(
        settings, answering({"what_it_is": "Lunch tiffin with 4 rotis", "channel": "WhatsApp"})
    )
    with pytest.raises(BaithakError, match="could not put the offer in plain words"):
        asyncio.run(write_pitch(client, card))
    assert len(client.provider.requests) == 2


def test_the_target_becomes_filters(settings, card):
    filters, notes = filters_for(settings, card)
    assert (filters.districts, filters.zone, filters.jobs) == (("Indore",), "urban", ("office",))
    assert filters.lives_without_family
    assert notes == []
    words = "\n".join(filters_in_words(filters, load_job_groups()))
    assert "Place: urban Indore, Madhya Pradesh" in words
    assert "Assumed, because the data cannot show it: lives alone, away from family" in words


def test_sex_is_used_only_if_the_card_says_so(settings, card):
    filters, notes = filters_for(settings, card, sex="male")
    assert filters.sex == "any"
    assert "does not. Ignored" in notes[0]
    for_women = card.model_copy(update={"target": "Working women in hostels"})
    assert filters_for(settings, for_women, sex="female")[0].sex == "female"


def test_an_assumed_trait_that_hints_at_religion_is_dropped(settings, card):
    filters, notes = filters_for(settings, card, not_in_the_list="goes to a temple every day")
    assert filters.assumed == ""
    assert "religion or caste" in notes[0]
    assert filters_for(settings, card, not_in_the_list="works late")[0].assumed == "works late"


@pytest.mark.parametrize(
    "said", ["owns a house", "This person owns a house.", "This person ... owns a house"]
)
def test_the_start_of_the_assumed_sentence_is_not_repeated(settings, card, said):
    filters, _ = filters_for(settings, card, not_in_the_list=said)
    assert filters.assumed == "owns a house"


def test_ages_in_the_wrong_order_are_swapped(settings, card):
    filters, _ = filters_for(settings, card, age_from=45, age_to=25)
    assert (filters.age_from, filters.age_to) == (25, 45)


@pytest.fixture
def saved(tmp_path, card):
    """The example card with a pitch and filters saved next to it."""
    path = tmp_path / "dabba.yaml"
    path.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    pitch = Pitch(what_it_is="Tiffin", price="₹2,600", where="Indore", channel="WhatsApp")
    filters = Filters(state="Madhya Pradesh", districts=("Indore",), zone="urban")
    save_prepared(path, Prepared(made_from=fingerprint(card), pitch=pitch, filters=filters))
    return path


def test_changes_the_founder_makes_are_used(saved, card):
    file = prepared_file(saved)
    file.write_text(file.read_text(encoding="utf-8").replace("Tiffin", "Lunch box"), "utf-8")
    assert load_prepared(saved, card).pitch.what_it_is == "Lunch box"


def test_a_run_saves_a_pitch_without_filters(saved, card):
    file = prepared_file(saved)
    assert "The filters say which simulated people count" in file.read_text("utf-8")
    pitch = load_prepared(saved, card).pitch
    save_prepared(saved, Prepared(made_from=fingerprint(card), pitch=pitch))
    assert "filters" not in file.read_text("utf-8")
    assert load_prepared(saved, card) == Prepared(made_from=fingerprint(card), pitch=pitch)


def test_a_changed_card_needs_a_new_pitch_but_a_new_question_does_not(saved, card):
    assert load_prepared(saved, card.model_copy(update={"price": "₹99 per day"})) is None
    assert load_prepared(saved, card.model_copy(update={"want_to_learn": ("Why?",)})) is not None


def test_a_mistake_in_the_edited_file_is_explained(saved, card):
    file = prepared_file(saved)
    file.write_text(
        file.read_text(encoding="utf-8").replace("age_from: 18", "age_from: 8"), "utf-8"
    )
    with pytest.raises(ConfigError, match=r"filters\.age_from"):
        load_prepared(saved, card)
