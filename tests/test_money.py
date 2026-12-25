"""The money layer. The first tests check the figures we ship; the rest use a made-up table."""

import random
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from baithak.config import read_settings
from baithak.errors import ConfigError
from baithak.personas.jobs import JobGroups
from baithak.personas.money import Assumptions, MoneyLayer, OfficialSpending, band

HERE = Path(__file__).parents[1]
OFFICIAL = read_settings(OfficialSpending, "spending_official.yaml", HERE)
ASSUMED = read_settings(Assumptions, "spending_assumptions.yaml", HERE)

# Every state and territory in the people dataset, spelled as it spells them.
STATES = """Andaman & Nicobar Islands|Andhra Pradesh|Arunachal Pradesh|Assam|Bihar|Chandigarh|
Chhattisgarh|Dadra & Nagar Haveli|Daman & Diu|Delhi|Goa|Gujarat|Haryana|Himachal Pradesh|
Jammu & Kashmir|Jharkhand|Karnataka|Kerala|Lakshadweep|Madhya Pradesh|Maharashtra|Manipur|
Meghalaya|Mizoram|Nagaland|Odisha|Puducherry|Punjab|Rajasthan|Sikkim|Tamil Nadu|Telangana|
Tripura|Uttar Pradesh|Uttarakhand|West Bengal""".replace("\n", "").split("|")


@pytest.mark.parametrize("zone", ["rural", "urban"])
def test_every_state_in_the_people_dataset_has_official_figures(zone):
    assert not set(STATES) - set(OFFICIAL.by_class[zone])
    assert not set(STATES) - set(OFFICIAL.by_household_type[zone])


@pytest.mark.parametrize("zone", ["rural", "urban"])
def test_the_copied_figures_agree_with_the_printed_averages(zone):
    """The groups must rise, and their weighted average must match the report's own average."""
    for state, (*groups, everybody) in OFFICIAL.by_class[zone].items():
        assert groups == sorted(groups), state
        average = sum(a * b for a, b in zip(groups, OFFICIAL.class_shares, strict=True)) / 100
        assert average == pytest.approx(everybody, rel=0.012), state
        assert OFFICIAL.by_household_type[zone][state][-1] == everybody, state


def test_figures_spot_checked_against_the_report():
    assert OFFICIAL.by_class["urban"]["Madhya Pradesh"][0] == 2187
    assert OFFICIAL.by_class["urban"]["Madhya Pradesh"][-1] == 5538
    assert OFFICIAL.by_household_type["urban"]["Madhya Pradesh"] == (5380, 6077, 3973, 7667, 5538)
    assert OFFICIAL.by_class["rural"]["All-India"][-1] == 4122


def test_every_job_group_has_a_way_of_earning():
    groups = read_settings(JobGroups, "job_groups.yaml", HERE)
    assert set(ASSUMED.earns_by_job) == set(groups.by_key)
    known = {name for names in OFFICIAL.household_types.values() for name in names} | {"average"}
    assert set(ASSUMED.earns_by_job.values()) <= known


def small_table(**changes) -> OfficialSpending:
    figures = {
        "source": "made up for tests",
        "url": "https://example.test",
        "class_shares": [50, 50],
        "by_class": {
            z: {"X": [1000, 3000, 2000], "All-India": [1, 1, 2000]} for z in ("urban", "rural")
        },
        "household_types": {
            "urban": ["self_employed", "regular_wage"],
            "rural": ["farm_self_employed"],
        },
        "by_household_type": {"urban": {"X": [2000, 3000, 2000]}, "rural": {"X": [None, 2000]}},
        "by_household_size": {"urban": [4000, 2000], "rural": [2000, 2000]},
    }
    return OfficialSpending.model_validate(figures | changes)


def test_spending_is_scaled_by_job_and_household():
    table = small_table()
    assert table.per_person("X", "urban", 0, "average", 2) == 1000
    assert table.per_person("X", "urban", 1, "average", 2) == 3000
    assert table.per_person("X", "urban", 0, "regular_wage", 2) == 1500
    assert table.per_person("X", "urban", 0, "average", 1) == 2000
    assert table.per_person("X", "urban", 0, "average", 9) == 1000  # as for the largest size known


def test_gaps_in_the_official_table_fall_back_to_the_average():
    table = small_table()
    assert table.per_person("X", "rural", 0, "farm_self_employed", 1) == 1000
    assert table.per_person("X", "urban", 0, "farm_self_employed", 2) == 1000  # as self-employed


def test_an_unknown_state_is_named():
    with pytest.raises(ConfigError, match="no row for Atlantis"):
        small_table().per_person("Atlantis", "urban", 0, "average", 1)


def test_a_row_with_a_missing_number_is_refused():
    with pytest.raises(ValidationError, match="by_class urban X has 2 numbers"):
        small_table(by_class={"urban": {"X": [1, 2]}, "rural": {}})


def draw(seed=0, **changes):
    person = {
        "state": "Madhya Pradesh",
        "zone": "urban",
        "age": 30,
        "education": "Graduate & above",
        "marital_status": "Currently Married",
        "job_group": "office",
        "lives_without_family": False,
    }
    return MoneyLayer(OFFICIAL, ASSUMED).draw(random.Random(seed), **(person | changes))


def test_the_same_seed_gives_the_same_money():
    assert draw(5) == draw(5)
    assert len({draw(seed).model_dump_json() for seed in range(30)}) > 20


def test_living_away_from_family_fits_the_rest_of_the_picture():
    people = [draw(seed, lives_without_family=True) for seed in range(200)]
    assert {p.household_size for p in people} == {1}
    assert {p.who_decides for p in people} <= {"alone", "asks_family_first"}


def test_schooling_shifts_spending_but_does_not_fix_it():
    def lowest(education):
        many = (draw(seed, education=education) for seed in range(400))
        return sum(p.price_sensitivity == "high" for p in many)

    assert lowest("Graduate & above") < lowest("Middle") < lowest("Illiterate")


def test_shares_come_out_near_the_weights():
    payments = Counter(draw(seed, age=70).usual_payment for seed in range(2000))
    assert payments["cash"] / 2000 == pytest.approx(0.68, abs=0.04)


@pytest.mark.parametrize(
    ("rupees", "words"),
    [
        (4_999, "under ₹5,000"),
        (5_000, "₹5,000 to ₹7,500"),
        (24_999, "₹20,000 to ₹25,000"),
        (99_999, "₹75,000 to ₹100,000"),
        (100_000, "over ₹1 lakh"),
    ],
)
def test_bands(rupees, words):
    assert band(rupees) == words
