from collections import Counter

import pytest

from baithak.errors import ConfigError, PeopleMissing
from baithak.personas import source
from baithak.personas.jobs import load_job_groups
from baithak.personas.people import Filters, People, check_filters, choose, in_target

OFFICE = Filters(
    state="Madhya Pradesh", districts=("Indore",), zone="urban", jobs=("office", "teaching")
)


@pytest.fixture
def jobs(project):
    return load_job_groups()


@pytest.fixture
def pick(people_on_disk, jobs):
    """Chooses people from the made-up dataset."""

    def choose_people(count=60, run_no=1, **changes):
        filters = OFFICE.model_copy(update=changes)
        return choose(filters, People("hinglish", jobs), jobs, count, run_no)

    return choose_people


def ids(asked):
    return [one.who.id for one in asked]


def test_four_in_five_fit_the_target_and_one_in_five_does_not(pick, jobs):
    asked, notes = pick()
    assert Counter(one.in_target for one in asked) == {True: 48, False: 12}
    assert all(in_target(one.who, OFFICE, jobs) == one.in_target for one in asked)
    assert {one.who.district for one in asked} == {"Indore"}
    assert notes == []


def test_nobody_is_under_18_and_nobody_is_asked_twice(pick):
    asked, _ = pick(count=100, jobs=())
    assert min(one.who.age for one in asked) >= 18
    assert len(set(ids(asked))) == 100


def test_the_same_run_asks_the_same_people(pick):
    assert ids(pick()[0]) == ids(pick()[0])


def test_a_small_run_is_the_first_part_of_a_big_one(pick):
    assert ids(pick(count=10)[0]) == ids(pick(count=60)[0])[:10]


def test_the_three_runs_of_an_evaluation_ask_different_people(pick):
    runs = [set(ids(pick(count=30, run_no=number)[0])) for number in (1, 2, 3)]
    assert not (runs[0] & runs[1] or runs[1] & runs[2] or runs[0] & runs[2])


def test_people_are_spread_evenly(pick):
    inside = [one.who for one in pick()[0] if one.in_target]
    assert abs(Counter(who.sex for who in inside)["male"] - 24) <= 3
    assert abs(Counter(who.job_group for who in inside)["office"] - 24) <= 3


def test_too_few_people_in_the_district_brings_in_others_and_says_so(pick):
    asked, notes = pick(count=60, age_from=18, age_to=40)
    others = Counter(one.who.district for one in asked)["Bhopal"]
    assert 0 < others < 10
    assert notes[0].startswith(f"{others} of these 60 people come from other urban parts")


def test_too_few_people_anywhere_stops_the_run(pick):
    with pytest.raises(PeopleMissing, match="Loosen the filters"):
        pick(age_from=18, age_to=18)


def test_a_target_that_covers_everyone_is_pointed_out_and_nobody_goes_missing(pick):
    asked, notes = pick(count=20, jobs=())
    assert [one.in_target for one in asked] == [True] * 20
    assert len(notes) == 1 and "too broad" in notes[0]


@pytest.mark.parametrize(
    "changes",
    [
        {"age_from": 30, "age_to": 40},
        {"sex": "female"},
        {"jobs": ("teaching",)},
        {"marital_status": ("never_married",)},
        {"education_at_least": "Graduate & above", "jobs": ()},
    ],
)
def test_each_filter_is_applied(pick, jobs, changes):
    inside = [one.who for one in pick(count=10, **changes)[0] if one.in_target]
    assert all(in_target(who, OFFICE.model_copy(update=changes), jobs) for who in inside)
    for field, value in changes.items():
        if field in ("sex", "marital_status"):
            assert {getattr(who, field) for who in inside} <= {value, *value}


def test_filters_edited_by_hand_are_checked(jobs):
    with pytest.raises(ConfigError, match="jobs that do not exist: astronaut"):
        check_filters(OFFICE.model_copy(update={"jobs": ("astronaut",)}), jobs)
    with pytest.raises(ConfigError, match="unknown education_at_least"):
        check_filters(OFFICE.model_copy(update={"education_at_least": "PhD"}), jobs)


def test_missing_people_name_the_command_that_gets_them(jobs):
    with pytest.raises(PeopleMissing, match="uv run baithak people english"):
        People("english", jobs)


def test_hindi_cards_use_the_hinglish_texts(people_on_disk, jobs):
    assert source.missing_mb("hindi") == 0
    assert source.missing_mb("english") == source.DOWNLOAD_MB["english"]
