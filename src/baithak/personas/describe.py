"""Puts one simulated person into words for the model.

Names never appear, and neither does religion, caste or first language.
"""

import random

from baithak.card import IdeaCard
from baithak.config import Strict
from baithak.personas.clean import Cleaner
from baithak.personas.jobs import JobGroups
from baithak.personas.money import Money, MoneyLayer
from baithak.personas.people import Asked, Filters

WATCHES_PRICES = {
    "high": "Watches every rupee.",
    "medium": "Compares prices before paying.",
    "low": "Does not worry much about small price differences.",
}
PAYS = {
    "upi": "Usually pays by UPI.",
    "cash": "Usually pays in cash.",
    "cash_on_delivery": "Usually pays cash on delivery.",
    "udhaar": "Often buys on udhaar and settles later.",
}
DECIDES = {
    "alone": "Decides alone what to spend on.",
    "with_spouse": "Decides with their spouse what to spend on.",
    "asks_family_first": "Asks family before spending on something new.",
    "elders": "Elders in the family have the last word on spending.",
    "whole_family": "The whole family decides together what to spend on.",
}


class Person(Strict):
    """One simulated person, as saved with a run. id is the row in the people dataset."""

    number: int
    id: str
    in_target: bool
    sex: str
    age: int
    marital_status: str
    education: str
    job: str
    job_group: str
    district: str
    money: Money
    described_as: str


def describe(
    number: int,
    asked: Asked,
    texts: tuple[str | None, str | None],
    card: IdeaCard,
    filters: Filters,
    jobs: JobGroups,
    money_layer: MoneyLayer,
    cleaner: Cleaner,
) -> Person:
    who = asked.who
    alone = asked.in_target and filters.lives_without_family
    money = money_layer.draw(
        random.Random(f"money for {who.id}"),  # so the same person always has the same money
        state=who.state,
        zone=who.zone,
        age=who.age,
        education=who.education,
        marital_status=who.marital_status,
        job_group=who.job_group,
        lives_without_family=alone,
    )
    job = "Not in paid work" if who.job_group == "not_working" else jobs.shown(who.job)
    lines = [
        f"A {who.age}-year-old {'man' if who.sex == 'male' else 'woman'} in {card.where}, "
        f"{'a city' if who.zone == 'urban' else 'a village'}.",
        f"Work: {job}.",
        f"Education: {who.education}. {who.marital_status.replace('_', ' ').capitalize()}.",
    ]
    if alone:
        lines.append("Lives alone, away from family.")
    if asked.in_target and filters.assumed:
        lines.append(f"This person {filters.assumed.rstrip('.')}.")
    household = (
        "Household of one" if money.household_size == 1 else f"Household of {money.household_size}"
    )
    lines.append(
        f"Money: {household}, spending {money.monthly_household_spend_band} a month on everything. "
        f"{WATCHES_PRICES[money.price_sensitivity]} {PAYS[money.usual_payment]} "
        f"{DECIDES[money.who_decides]}"
    )
    if details := cleaner.clean(*texts):
        lines.append("More about them: " + ". ".join(details) + ".")
    return Person(
        number=number,
        id=who.id,
        in_target=asked.in_target,
        sex=who.sex,
        age=who.age,
        marital_status=who.marital_status,
        education=who.education,
        job=job,
        job_group=who.job_group,
        district=who.district,
        money=money,
        described_as="\n".join(lines),
    )
