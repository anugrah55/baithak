"""One rehearsal from start to end: choose people, ask them, sort what they said, write it up."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

from baithak.card import IdeaCard
from baithak.config import Config
from baithak.llm.client import LLMClient
from baithak.llm.cost import PlannedCalls, add_gst
from baithak.personas.clean import Cleaner, load_blocked_words
from baithak.personas.describe import Person, describe
from baithak.personas.jobs import load_job_groups
from baithak.personas.money import load_money_layer
from baithak.personas.people import Filters, People, check_filters, choose
from baithak.personas.places import find_place, load_renamed_cities
from baithak.prepare import (
    FILTER_RULES,
    PITCH_RULES,
    Pitch,
    Prepared,
    fingerprint,
    write_filters,
    write_pitch,
)
from baithak.report.analyse import ANALYSIS, QUESTIONS, analyse, write_questions
from baithak.report.results import Results, make_results
from baithak.report.write import write_report
from baithak.simulate.group import BATCH, JOINING, NAMING, REPEATS, SORTING, group_objections
from baithak.simulate.prompts import reaction_messages
from baithak.simulate.react import Voice, ask_everyone

# Sizes for the estimate, in characters of input, measured on the first run with 60 people. The
# estimate ignores the provider's cache, so a run usually costs about a third less.
USUAL_PERSON_CHARS = 870
USUAL_OBJECTIONS = 2.9
OBJECTION_CHARS = 115
ANSWER_CHARS = 590
THEMES_CHARS = 2_000


@dataclass
class Crowd:
    """The people picked for a run, and anything the founder should know about the choice."""

    people: list[Person]
    notes: list[str] = field(default_factory=list)

    @property
    def by_number(self) -> dict[int, Person]:
        return {person.number: person for person in self.people}

    @property
    def voices(self) -> list[Voice]:
        return [
            Voice(number=p.number, in_target=p.in_target, described_as=p.described_as)
            for p in self.people
        ]


async def prepare(client: LLMClient, card: IdeaCard, dataset: People) -> tuple[Prepared, list[str]]:
    jobs = load_job_groups()
    state, districts = find_place(card.location, dataset.places(), load_renamed_cities())
    pitch = await write_pitch(client, card)
    filters, notes = await write_filters(client, card, state, districts, jobs, load_blocked_words())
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


async def rehearse(
    client: LLMClient,
    card: IdeaCard,
    prepared: Prepared,
    crowd: Crowd,
    folder: Path,
    *,
    run_no: int = 1,
    today: date | None = None,
    on_answer: Callable[[], None] = lambda: None,
    say: Callable[[str], None] = lambda text: None,
) -> Results:
    """Ask, sort and write up. Each step is saved as soon as it is done."""
    _save_yaml(folder / "card.yaml", card)
    _save_yaml(folder / "prepared.yaml", prepared)
    save_lines(folder / "people.jsonl", crowd.people)
    pitch = prepared.pitch.text()
    answers = await ask_everyone(
        client, pitch, crowd.voices, card.language, run_no=run_no, on_answer=on_answer
    )
    save_lines(folder / "answers.jsonl", answers, simulated=True)
    say("Sorting what they said into concerns.")
    grouping = await group_objections(client, answers, run_no=run_no)
    say("Writing the report.")
    people = crowd.by_number
    analysis = await analyse(
        client, card, prepared.pitch, grouping.themes, people, answers, run_no=run_no
    )
    guide = await write_questions(client, card, grouping.themes, run_no=run_no)
    results = make_results(
        card=card,
        pitch=prepared.pitch,
        filters=prepared.filters,
        people=people,
        answers=answers,
        grouping=grouping,
        analysis=analysis,
        interview=guide,
        run_no=run_no,
        made_on=today or date.today(),
        notes=crowd.notes,
        rupees_with_gst=float(client.meter.spent_with_gst),
        reused_rupees_with_gst=float(add_gst(client.meter.prices, client.meter.reused)),
    )
    (folder / "results.json").write_text(results.model_dump_json(indent=2), encoding="utf-8")
    report = write_report(results, people, load_job_groups())
    (folder / "report.md").write_text(report, encoding="utf-8")
    return results


def planned_calls(
    settings: Config,
    card: IdeaCard,
    prepared: Prepared | None,
    people: Sequence[Person] | None,
    count: int,
) -> list[PlannedCalls]:
    """What a run will send. It uses the real prompts where they are known, else usual sizes."""
    person = (
        sum(len(one.described_as) for one in people) / len(people) if people else USUAL_PERSON_CHARS
    )
    calls = [
        *calls_to_ask(settings, card, prepared, person, count),
        a_call(settings, "synthesis", len(ANALYSIS) + THEMES_CHARS + count * ANSWER_CHARS, 900),
        a_call(settings, "synthesis", len(QUESTIONS) + THEMES_CHARS, 250),
    ]
    return calls if prepared else [*calls, *calls_to_prepare(settings)]


def calls_to_ask(
    settings: Config, card: IdeaCard, prepared: Prepared | None, person_chars: float, count: int
) -> list[PlannedCalls]:
    """Asking everyone, and sorting what they say into concerns."""
    pitch = prepared.pitch if prepared else plain_pitch(card)
    shared, _ = reaction_messages(pitch.text(), "", card.language)
    objections = round(count * USUAL_OBJECTIONS)
    batches = -(-objections // BATCH)
    sorting = len(SORTING) + THEMES_CHARS + BATCH * OBJECTION_CHARS
    return [
        a_call(settings, "reaction", len(shared.content) + person_chars, 400, count),
        a_call(settings, "synthesis", len(NAMING) + objections * OBJECTION_CHARS, 1_000),
        a_call(settings, "synthesis", len(REPEATS) + THEMES_CHARS, 450),
        a_call(settings, "synthesis", sorting, 250, batches),
        a_call(settings, "synthesis", THEMES_CHARS, 80, 3),  # what is left gets a second look
        a_call(settings, "synthesis", len(JOINING) + THEMES_CHARS, 600),
    ]


def calls_to_prepare(settings: Config) -> list[PlannedCalls]:
    return [
        a_call(settings, "synthesis", len(PITCH_RULES) + 300, 80),
        a_call(settings, "synthesis", len(FILTER_RULES) + 900, 120),
    ]


def a_call(
    settings: Config, job: str, chars: float, output_tokens: int, times: int = 1
) -> PlannedCalls:
    return PlannedCalls(
        model=settings.models.jobs[job].model,
        count=times,
        input_chars=round(chars),
        output_tokens=output_tokens,
    )


def plain_pitch(card: IdeaCard) -> Pitch:
    return Pitch(
        what_it_is=card.what_it_is, price=card.price, where=card.where, channel=card.channel
    )


def _save_yaml(path: Path, value: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(value.model_dump(mode="json"), sort_keys=False, allow_unicode=True)
    path.write_text(text, encoding="utf-8")


def save_lines(path: Path, values: Sequence[BaseModel], **extra: Any) -> None:
    lines = (json.dumps({**extra, **v.model_dump(mode="json")}, ensure_ascii=False) for v in values)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
