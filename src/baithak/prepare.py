"""Turns an idea card into a neutral pitch and, for an evaluation, the filters that pick people.

They are saved beside the card, where the founder can change them. They are made again only when the
card changes.
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, Field, create_model

from baithak.card import IdeaCard
from baithak.checked import only_numbers_from
from baithak.config import Config, Strict, Written, read_yaml_file
from baithak.errors import BaithakError
from baithak.llm.client import LLMClient
from baithak.llm.cost import PlannedCalls, a_call
from baithak.llm.types import Message
from baithak.personas.clean import BlockedWords
from baithak.personas.jobs import JobGroups
from baithak.personas.people import Filters

SAYS_GENDER = re.compile(
    r"\b(?:wom[ae]n|m[ae]n|females?|males?|girls?|boys?|lad(?:y|ies)|gents?|mothers?|moms?|mums?|"
    r"fathers?|dads?|wi(?:fe|ves)|husbands?|housewi(?:fe|ves)|mahila\w*|aurat\w*|ladki\w*|ladk[ae]\w*|"
    r"purush\w*|pregnant)\b",
    re.IGNORECASE,
)

PITCH_RULES = """\
Rewrite what a founder says about something they sell, so that it states only plain facts.
- Take out praise, promises, urgency and persuasion, for example: best, amazing, trusted, \
hassle-free, limited offer.
- Keep every fact: what is included, how often, where it is delivered, how people order and pay.
- Add nothing. If the founder did not say something, leave it out.
- Write simple English, one line for each field.

Fields
- what_it_is: what the customer gets
- channel: how people order and how they pay"""

FILTER_RULES = """\
Turn a founder's description of their customers into filters for a list of people in India. The \
list shows only each person's age, sex, marital status, education and kind of job.

Set a filter only when the description says it or clearly implies it. Leave the rest open, because \
a filter that is not needed hides people who would have objected.

Fields
- jobs: every kind of job that fits the description, or an empty list if any job fits. The kinds:
{jobs}
- age_from and age_to: 18 and 100, unless the description implies an age. People who go out to a \
regular job are usually 18 to 60.
- sex: any, unless the description names one.
- marital_status: an empty list, unless the description names one.
- education_at_least: any, unless the description names a level.
- lives_without_family: true only if the description says these people live alone, away from \
family, in a hostel or in a shared flat.
- not_in_the_list: anything else the description says about these people that no field above can \
hold. Write a short phrase that completes the sentence "This person ...". Leave it empty if \
nothing is left, which is common."""


class Pitch(Strict):
    """The offer in plain words. The model hears nothing else about it."""

    what_it_is: Written
    price: Written
    where: Written
    channel: Written

    def text(self) -> str:
        """The price comes last. With the ordering method there, nearly every first reaction was
        about WhatsApp or UPI. Moving it did not help much, but the price is a better last word."""
        return (
            f"What it is: {self.what_it_is}\n"
            f"Where: {self.where}\n"
            f"How to get it: {self.channel}\n"
            f"Price: {self.price}"
        )


class Prepared(Strict):
    made_from: str
    pitch: Pitch
    filters: Filters | None = None  # only an evaluation picks people


def fingerprint(card: IdeaCard) -> str:
    """Changes when a field that shapes the pitch or the filters changes."""
    used = card.model_dump(include={"what_it_is", "price", "target", "location", "channel"})
    text = json.dumps(used, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def prepared_file(card_path: Path) -> Path:
    return card_path.with_suffix(".prepared.yaml")


def load_prepared(card_path: Path, card: IdeaCard) -> Prepared | None:
    """What is saved for this version of the card, or nothing."""
    path = prepared_file(card_path)
    if not path.exists():
        return None
    prepared = read_yaml_file(Prepared, path)
    return prepared if prepared.made_from == fingerprint(card) else None


def save_prepared(card_path: Path, prepared: Prepared) -> Path:
    path = prepared_file(card_path)
    head = (
        f"# Made by Baithak from {card_path.name}: the offer in plain words, as models hear it.\n"
        f"# Change anything you like, and the next run uses your version.\n"
        f"# If you change {card_path.name}, this file is made again and your changes here go.\n"
    )
    if prepared.filters:
        head += "# The filters say which simulated people count as being in the target.\n"
    saved = prepared.model_dump(mode="json", exclude_none=True)
    body = yaml.safe_dump(saved, sort_keys=False, allow_unicode=True, width=100)
    path.write_text(f"{head}\n{body}", encoding="utf-8")
    return path


def calls_for_the_pitch(settings: Config) -> list[PlannedCalls]:
    return [a_call(settings, "synthesis", len(PITCH_RULES) + 300, 80)]


async def write_pitch(client: LLMClient, card: IdeaCard) -> Pitch:
    """The model never sees the target or the founder's hopes, so neither can leak into the pitch.

    Price and place are copied from the card by code.
    """
    text = only_numbers_from(card.what_it_is, card.channel)
    shape = create_model(
        "NeutralPitch", __base__=Strict, what_it_is=(text, ...), channel=(text, ...)
    )
    messages = (
        Message(role="system", content=PITCH_RULES),
        Message(
            role="user", content=f"What it is: {card.what_it_is}\nHow to get it: {card.channel}"
        ),
    )
    reply = await client.ask("synthesis", messages, shape)
    if reply.value is None:
        raise BaithakError(
            f"The model could not rewrite the pitch ({reply.problem}). Run this again, or write it "
            f"yourself in the .prepared.yaml file next to the card."
        )
    return Pitch(
        what_it_is=_one_line(reply.value.what_it_is),
        price=card.plain_price,
        where=card.where,
        channel=_one_line(reply.value.channel),
    )


async def write_filters(
    client: LLMClient,
    card: IdeaCard,
    state: str,
    districts: tuple[str, ...],
    jobs: JobGroups,
    blocked: BlockedWords,
) -> tuple[Filters, list[str]]:
    """Filters for the target, and notes on anything we refused to use."""
    listed = "\n".join(
        f"  {group.key}: {group.name}" for group in jobs.groups if group.key != "not_working"
    )
    messages = (
        Message(role="system", content=FILTER_RULES.format(jobs=listed)),
        Message(role="user", content=f"The description: {card.target}"),
    )
    reply = await client.ask("synthesis", messages, filter_shape(jobs))
    if reply.value is None:
        raise BaithakError(f"The model could not turn the target into filters ({reply.problem}).")
    said: Any = reply.value
    notes = []
    sex = said.sex
    if sex != "any" and not SAYS_GENDER.search(card.target):
        notes.append("The model limited the target to one sex, but the card does not. Ignored.")
        sex = "any"
    assumed = said.not_in_the_list.strip()
    if assumed and blocked.pattern().search(assumed):
        notes.append("Part of the target hints at religion or caste, so it was left out.")
        assumed = ""
    low, high = sorted((said.age_from, said.age_to))
    return Filters(
        state=state,
        districts=districts,
        zone=card.location.zone,
        age_from=low,
        age_to=high,
        sex=sex,
        jobs=tuple(dict.fromkeys(said.jobs)),
        marital_status=tuple(dict.fromkeys(said.marital_status)),
        education_at_least=said.education_at_least,
        lives_without_family=said.lives_without_family,
        assumed=assumed,
    ), notes


def filter_shape(jobs: JobGroups) -> type[BaseModel]:
    kinds = Literal[tuple(jobs.by_key)]
    statuses = Literal["never_married", "currently_married", "widowed", "divorced", "separated"]
    age = Annotated[int, Field(ge=18, le=100)]
    return create_model(
        "TargetFilters",
        __base__=Strict,
        jobs=(list[kinds], ...),
        age_from=(age, ...),
        age_to=(age, ...),
        sex=(Literal["any", "female", "male"], ...),
        marital_status=(list[statuses], ...),
        education_at_least=(Literal[("any", *jobs.education_order)], ...),
        lives_without_family=(bool, ...),
        not_in_the_list=(str, ...),
    )


def filters_in_words(filters: Filters, jobs: JobGroups) -> list[str]:
    place = " and ".join(filters.districts) or f"all of {filters.state}"
    lines = [f"Place: {filters.zone} {place}, {filters.state}"]
    lines.append(f"Age: {filters.age_from} to {filters.age_to}")
    if filters.sex != "any":
        lines.append(f"Sex: {filters.sex}")
    names = [jobs.by_key[key].name for key in filters.jobs]
    lines.append(f"Work: {'; '.join(names) if names else 'any'}")
    if filters.marital_status:
        lines.append(f"Marital status: {', '.join(filters.marital_status).replace('_', ' ')}")
    if filters.education_at_least != "any":
        lines.append(f"Education: at least {filters.education_at_least}")
    assumed = ["lives alone, away from family"] if filters.lives_without_family else []
    assumed += [filters.assumed] if filters.assumed else []
    if assumed:
        lines.append(f"Assumed, because the data cannot show it: {'; '.join(assumed)}")
    return lines


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().rstrip(".")
