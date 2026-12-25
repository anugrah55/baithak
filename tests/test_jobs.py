"""Sorting job titles into groups. The first test uses the groups we ship."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from baithak.config import read_settings
from baithak.personas.jobs import JobGroups

SHIPPED = read_settings(JobGroups, "job_groups.yaml", Path(__file__).parents[1])


def small_set(**changes) -> JobGroups:
    settings = {
        "hide_titles": ["priest"],
        "education_order": ["None", "School", "Degree"],
        "groups": [
            {
                "key": "desk",
                "name": "desk work",
                "words": ["clerk", "counter$", "*ologist"],
                "min_education": "School",
            },
            {"key": "rest", "name": "everything else", "words": [""]},
        ],
    }
    return JobGroups.model_validate(settings | changes)


@pytest.mark.parametrize(
    ("title", "group"),
    [
        ("No Occupation / Retired / Homemaker", "not_working"),
        ("Primary School Teacher", "teaching"),
        ("Head Master", "teaching"),
        ("Counter", "labour"),
        ("Counter Moulder", "trades"),
        ("Nursery Workers and Gardeners, Other", "farming"),
        ("Nurse, General", "health"),
        ("Shoemaker, Orthopaedic", "trades"),
        ("Zoologist, General", "office"),
        ("Retail Dealer", "trader"),
        ("Shop Assistant", "shop_staff"),
        ("Loco Driver, Mines", "transport"),
        ("Domestic Servant", "services"),
        ("Dancer", "arts"),
        ("Stone Mason", "trades"),
    ],
)
def test_titles_land_where_a_founder_would_expect(title, group):
    assert SHIPPED.group_of(title) == group


@pytest.mark.parametrize(
    "title", ["Purohit", "Priest", "Ordained Religious Workers, Other", "Dhobi"]
)
def test_titles_that_hint_at_religion_or_caste_are_not_shown(title):
    assert SHIPPED.shown(title) == SHIPPED.by_key["services"].name


def test_word_rules():
    jobs = small_set()
    assert jobs.group_of("Accounts Clerk") == "desk"
    assert jobs.group_of("Counter") == "desk"
    assert jobs.group_of("Counter Moulder") == "rest"
    assert jobs.group_of("Zoologist") == "desk"
    assert jobs.group_of("Disclerk") == "rest"


def test_other_is_dropped_from_a_title():
    assert small_set().shown("Office Clerks, Other") == "Office Clerks"


def test_some_groups_need_schooling():
    jobs = small_set()
    assert not jobs.schooled_enough("Clerk", "None")
    assert jobs.schooled_enough("Clerk", "School")
    assert jobs.schooled_enough("Clerk", "Degree")
    assert jobs.schooled_enough("Mason", "None")


def test_a_misspelt_education_level_is_refused():
    groups = [{"key": "a", "name": "a", "words": [""], "min_education": "Colege"}]
    with pytest.raises(ValidationError, match="min_education"):
        small_set(groups=groups)
