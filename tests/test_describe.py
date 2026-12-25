import pytest

from baithak.card import load_card
from baithak.personas.clean import Cleaner, load_blocked_words
from baithak.personas.describe import describe
from baithak.personas.jobs import load_job_groups
from baithak.personas.money import load_money_layer
from baithak.personas.people import Asked, Candidate, Filters
from tests.test_card import EXAMPLE

WHO = Candidate(
    id="fake-1",
    sex="female",
    age=29,
    marital_status="never_married",
    education="Graduate & above",
    job="Accounts Clerk",
    job_group="office",
    zone="urban",
    state="Madhya Pradesh",
    district="Indore",
    speaks_hindi=True,
)
FILTERS = Filters(
    state="Madhya Pradesh",
    districts=("Indore",),
    zone="urban",
    lives_without_family=True,
    assumed="often works late",
)
TEXTS = (  # "nakli" means fake
    "Fakiri Fakewala ek nakli shaks hain jo har din apna khana khud banati hain, "
    "jo mandir jati hain",
    "Fakiri Fakewala ek nakli karmchari hain jo apna kaam samay par poora karti hain",
)


@pytest.fixture
def person(project):
    def build(in_target=True, texts=TEXTS):
        return describe(
            7,
            Asked(WHO, in_target),
            texts,
            load_card(EXAMPLE),
            FILTERS,
            load_job_groups(),
            load_money_layer(),
            Cleaner(load_blocked_words(), frozenset({"Indore", "Madhya Pradesh"})),
        )

    return build


def test_the_description_has_facts_but_no_name_and_no_religion(person):
    text = person().described_as
    assert "A 29-year-old woman in Indore, Madhya Pradesh" in text
    assert "Work: Accounts Clerk." in text
    assert "Never married." in text
    assert "apna khana khud banati hain" in text
    for hidden in ("Fakiri", "Fakewala", "mandir", "Hindi", "fake-1"):
        assert hidden not in text


def test_assumed_traits_are_told_only_to_people_in_the_target(person):
    inside, outside = person(in_target=True), person(in_target=False)
    for assumed in ("Lives alone, away from family.", "This person often works late."):
        assert assumed in inside.described_as
        assert assumed not in outside.described_as
    assert inside.money.household_size == 1


def test_the_same_person_always_has_the_same_money(person):
    assert person().money == person().money


def test_a_person_whose_name_cannot_be_found_keeps_only_plain_details(person):
    text = person(texts=("Ek nakli shaks jo khana banati hain", None)).described_as
    assert "More about them" not in text
    assert "Work: Accounts Clerk." in text
