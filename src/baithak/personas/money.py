"""Adds a money situation to a person, because the dataset has none.

Spending starts from official averages (config/spending_official.yaml). How they are combined, and
everything else here, is an assumption (config/spending_assumptions.yaml).
"""

import random
from collections.abc import Mapping
from itertools import pairwise
from typing import Literal, TypeVar

from pydantic import Field, model_validator

from baithak.config import Strict, read_settings
from baithak.errors import ConfigError

Zone = Literal["urban", "rural"]
Sensitivity = Literal["high", "medium", "low"]
Payment = Literal["upi", "cash", "cash_on_delivery", "udhaar"]
Decider = Literal["alone", "with_spouse", "asks_family_first", "elders", "whole_family"]
AgeGroup = Literal["under_35", "35_to_59", "60_and_over"]

K = TypeVar("K")

BANDS = (5_000, 7_500, 10_000, 15_000, 20_000, 25_000, 30_000, 40_000, 50_000, 75_000, 100_000)


class Money(Strict):
    """One person's money situation. All of it is assumed."""

    household_size: int
    monthly_household_spend_band: str
    price_sensitivity: Sensitivity
    usual_payment: Payment
    who_decides: Decider


class OfficialSpending(Strict):
    source: str
    url: str
    class_shares: tuple[int, ...]
    by_class: dict[Zone, dict[str, tuple[int, ...]]]
    household_types: dict[Zone, tuple[str, ...]]
    by_household_type: dict[Zone, dict[str, tuple[int | None, ...]]]
    by_household_size: dict[Zone, tuple[int, ...]]

    @model_validator(mode="after")
    def _complete(self) -> "OfficialSpending":
        if sum(self.class_shares) != 100:
            raise ValueError("class_shares must add up to 100")
        for zone in ("rural", "urban"):
            for state, row in self.by_class[zone].items():
                if len(row) != len(self.class_shares) + 1:
                    raise ValueError(f"by_class {zone} {state} has {len(row)} numbers")
            for state, row in self.by_household_type[zone].items():
                if len(row) != len(self.household_types[zone]) + 1:
                    raise ValueError(f"by_household_type {zone} {state} has {len(row)} numbers")
        return self

    def per_person(self, state: str, zone: Zone, group: int, earns: str, size: int) -> float:
        """Monthly rupees for one person: the group's average, scaled by job type and household."""
        if state not in self.by_class[zone]:
            raise ConfigError(f"config/spending_official.yaml has no row for {state}.")
        return (
            self.by_class[zone][state][group]
            * self._job_factor(state, zone, earns)
            * self._size_factor(zone, size)
        )

    def _job_factor(self, state: str, zone: Zone, earns: str) -> float:
        types = self.household_types[zone]
        # The urban table has no separate columns for farm work.
        column = earns if earns in types else earns.removeprefix("farm_")
        row = self.by_household_type[zone][state]
        figure = row[types.index(column)] if column in types else None
        return figure / row[-1] if figure else 1.0

    def _size_factor(self, zone: Zone, size: int) -> float:
        by_size = self.by_household_size[zone]
        everybody = self.by_class[zone]["All-India"][-1]
        return by_size[min(size, len(by_size)) - 1] / everybody


class Assumptions(Strict):
    earns_by_job: dict[str, str]
    better_of_two: tuple[str, ...]
    lower_of_two: tuple[str, ...]
    household_size: dict[int, float] = Field(min_length=1)
    price_sensitivity: dict[
        Literal["lowest_40_percent", "middle_40_percent", "highest_20_percent"],
        dict[Sensitivity, float],
    ]
    usual_payment: dict[Zone, dict[AgeGroup, dict[Payment, float]]]
    who_decides: dict[
        Literal["lives_without_family", "never_married", "currently_married", "other"],
        dict[Decider, float],
    ]


class MoneyLayer:
    def __init__(self, official: OfficialSpending, assumed: Assumptions) -> None:
        self.official = official
        self.assumed = assumed

    def draw(
        self,
        rng: random.Random,
        *,
        state: str,
        zone: Zone,
        age: int,
        education: str,
        marital_status: str,
        job_group: str,
        lives_without_family: bool,
    ) -> Money:
        size = 1 if lives_without_family else _pick(rng, self.assumed.household_size)
        group = self._spending_group(rng, education)
        earns = self.assumed.earns_by_job[job_group]
        per_person = self.official.per_person(state, zone, group, earns, size)
        return Money(
            household_size=size,
            monthly_household_spend_band=band(per_person * size),
            price_sensitivity=_pick(rng, self.assumed.price_sensitivity[self._standing(group)]),
            usual_payment=_pick(rng, self.assumed.usual_payment[zone][_age_group(age)]),
            who_decides=_pick(rng, self._deciders(marital_status, lives_without_family)),
        )

    def _spending_group(self, rng: random.Random, education: str) -> int:
        shares = self.official.class_shares
        # Always two draws, so changing one person's schooling cannot shift anything drawn later.
        first, second = rng.choices(range(len(shares)), shares, k=2)
        if education in self.assumed.better_of_two:
            return max(first, second)
        if education in self.assumed.lower_of_two:
            return min(first, second)
        return first

    def _standing(self, group: int) -> str:
        below = sum(self.official.class_shares[:group])
        if below < 40:
            return "lowest_40_percent"
        return "middle_40_percent" if below < 80 else "highest_20_percent"

    def _deciders(self, marital_status: str, lives_without_family: bool) -> dict[Decider, float]:
        if lives_without_family:
            return self.assumed.who_decides["lives_without_family"]
        key = marital_status.lower().replace(" ", "_")
        return self.assumed.who_decides.get(key, self.assumed.who_decides["other"])


def band(rupees: float) -> str:
    """A range, because a single figure would look like something we know."""
    if rupees < BANDS[0]:
        return f"under ₹{BANDS[0]:,}"
    for low, high in pairwise(BANDS):
        if rupees < high:
            return f"₹{low:,} to ₹{high:,}"
    return "over ₹1 lakh"


def _age_group(age: int) -> AgeGroup:
    return "under_35" if age < 35 else "35_to_59" if age < 60 else "60_and_over"


def _pick(rng: random.Random, weights: Mapping[K, float]) -> K:
    [choice] = rng.choices(list(weights), list(weights.values()))
    return choice


def load_money_layer() -> MoneyLayer:
    return MoneyLayer(
        read_settings(OfficialSpending, "spending_official.yaml"),
        read_settings(Assumptions, "spending_assumptions.yaml"),
    )
