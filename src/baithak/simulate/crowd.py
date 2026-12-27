"""Picks the simulated people. Only an evaluation asks them: see DECISIONS.md for why."""

from dataclasses import dataclass, field

from baithak.card import IdeaCard
from baithak.config import Config
from baithak.llm.client import LLMClient
from baithak.llm.cost import PlannedCalls, a_call
from baithak.personas.clean import Cleaner, load_blocked_words
from baithak.personas.describe import Person, describe
from baithak.personas.jobs import load_job_groups
from baithak.personas.money import load_money_layer
from baithak.personas.people import Filters, People, check_filters, choose
from baithak.personas.places import find_place, load_renamed_cities
from baithak.prepare import (
    FILTER_RULES,
    Pitch,
    Prepared,
    calls_for_the_pitch,
    fingerprint,
    write_filters,
    write_pitch,
)
from baithak.simulate.group import BATCH, NAMING, REPEATS, SORTING
from baithak.simulate.prompts import reaction_messages
from baithak.simulate.react import Voice

# Sizes for the estimate, in characters of input, measured on the first run with 60 people. The
# estimate ignores the provider's cache, so the real cost is usually about a third less.
USUAL_PERSON_CHARS = 870
USUAL_OBJECTIONS = 2.9
OBJECTION_CHARS = 115
THEMES_CHARS = 2_000


@dataclass
class Crowd:
    """The people picked for a run, and anything the founder should know about the choice."""

    people: list[Person]
    notes: list[str] = field(default_factory=list)

    @property
    def voices(self) -> list[Voice]:
        return [
            Voice(number=p.number, in_target=p.in_target, described_as=p.described_as)
            for p in self.people
        ]


async def prepare_crowd(
    client: LLMClient, card: IdeaCard, dataset: People, pitch: Pitch | None = None
) -> tuple[Prepared, list[str]]:
    """The filters that pick the people, and a pitch if there is none yet."""
    state, districts = find_place(card.location, dataset.places(), load_renamed_cities())
    pitch = pitch or await write_pitch(client, card)
    filters, notes = await write_filters(
        client, card, state, districts, load_job_groups(), load_blocked_words()
    )
    return Prepared(made_from=fingerprint(card), pitch=pitch, filters=filters), notes


def gather(card: IdeaCard, filters: Filters, dataset: People, count: int, run_no: int) -> Crowd:
    jobs = load_job_groups()
    check_filters(filters, jobs)
    asked, notes = choose(filters, dataset, jobs, count, run_no)
    places = dataset.places()
    cleaner = Cleaner(
        load_blocked_words(),
        frozenset(name for state in places for name in (state, *places[state])),
    )
    money = load_money_layer()
    texts = dataset.texts([one.who.id for one in asked])
    people = [
        describe(number, one, texts[one.who.id], card, filters, jobs, money, cleaner)
        for number, one in enumerate(asked, 1)
    ]
    if card.language != "english":
        here = dataset.living_in(filters.state, filters.zone, filters.districts)
        share = sum(who.speaks_hindi for who in here) / max(len(here), 1)
        if share < 0.5:
            notes.append(
                f"Hindi is the first language of only {share:.0%} of people here in the data. "
                f"Set language: english in the card, so they do not have to answer in "
                f"{card.language.capitalize()}."
            )
    return Crowd(people, notes)


def calls_to_ask(
    settings: Config, card: IdeaCard, pitch: Pitch | None, person_chars: float, count: int
) -> list[PlannedCalls]:
    """Asking everyone, and sorting what they say into concerns."""
    heard = pitch or Pitch(
        what_it_is=card.what_it_is, price=card.price, where=card.where, channel=card.channel
    )
    shared, _ = reaction_messages(heard.text(), "", card.language)
    objections = round(count * USUAL_OBJECTIONS)
    batches = -(-objections // BATCH)
    sorting = len(SORTING) + THEMES_CHARS + BATCH * OBJECTION_CHARS
    return [
        a_call(settings, "reaction", len(shared.content) + person_chars, 400, count),
        a_call(settings, "synthesis", len(NAMING) + objections * OBJECTION_CHARS, 1_000),
        a_call(settings, "synthesis", len(REPEATS) + THEMES_CHARS, 450),
        a_call(settings, "synthesis", sorting, 250, batches),
        a_call(settings, "synthesis", THEMES_CHARS, 80, 3),  # what is left gets a second look
    ]


def calls_to_prepare(settings: Config) -> list[PlannedCalls]:
    return [
        *calls_for_the_pitch(settings),
        a_call(settings, "synthesis", len(FILTER_RULES) + 900, 120),
    ]
