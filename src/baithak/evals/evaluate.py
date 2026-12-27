"""Runs one comparison from start to end, and keeps everything it writes inside the business."""

import hashlib
import json
import random
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from baithak import config
from baithak.card import IdeaCard
from baithak.config import Config
from baithak.errors import BaithakError
from baithak.evals.business import Business
from baithak.evals.judge import (
    GUESSES_AT_ONCE,
    JUDGE,
    LINES_AT_ONCE,
    PLAIN,
    in_plain_words,
    judge,
)
from baithak.evals.score import RUNS, SYSTEMS, Evaluation, Guess, Marks, System
from baithak.evals.sheet import read_sheet
from baithak.evals.systems import (
    NOBODY,
    ask_and_sort,
    top_ten,
    voices_without_personas,
)
from baithak.llm.client import LLMClient
from baithak.llm.cost import PlannedCalls, a_call, add_gst
from baithak.objections import JUST_ASK, TOP, Line, just_ask
from baithak.personas.people import People
from baithak.prepare import Pitch, Prepared
from baithak.simulate.crowd import (
    USUAL_PERSON_CHARS,
    calls_to_ask,
    calls_to_prepare,
    gather,
)
from baithak.simulate.group import NAMING, REPEATS, SORTING
from baithak.simulate.prompts import RULES, WRITE_IN

PEOPLE = 60
PROMPTS = (RULES, WRITE_IN, NAMING, REPEATS, SORTING, JUST_ASK, NOBODY, PLAIN, JUDGE)
GUESS_CHARS = 130


def setup_of(settings: Config, business: Business, prepared: Prepared) -> str:
    """Changes with anything that shapes a guess or a score. A business that was kept back may only
    ever be scored with one setup."""
    parts = {
        "real": business.real,
        "used_for": business.used_for,
        "target": business.card.target,
        "language": business.card.language,
        "pitch": prepared.pitch.model_dump(),
        "filters": prepared.filters.model_dump(mode="json"),
        "jobs": {name: job.model_dump() for name, job in settings.models.jobs.items()},
        "prompts": PROMPTS,
        "size": (PEOPLE, RUNS, TOP),
    }
    text = json.dumps(parts, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()[:8]


async def evaluate(
    client: LLMClient,
    settings: Config,
    business: Business,
    prepared: Prepared,
    dataset: People,
    say: Callable[[str], None] = lambda text: None,
) -> Evaluation:
    card, pitch = business.card, prepared.pitch
    setup = setup_of(settings, business, prepared)
    written: list[tuple[System, int, int, Line]] = []
    unusable = 0

    def keep(system: System, run_no: int, lines: list[Line]) -> None:
        written.extend((system, run_no, rank, line) for rank, line in enumerate(lines, 1))

    for run_no in range(1, RUNS + 1):
        crowd = gather(card, prepared.filters, dataset, PEOPLE, run_no)
        for note in crowd.notes:
            say(f"Note: {note}")
        for system, voices in (
            ("swarm", crowd.voices),
            ("no_personas", voices_without_personas(card, PEOPLE)),
        ):
            say(f"Run {run_no} of {RUNS}: {SYSTEMS[system]}")
            answers, grouping = await ask_and_sort(client, card, pitch, voices, run_no=run_no)
            unusable += sum(answer.reaction is None for answer in answers)
            keep(system, run_no, top_ten(grouping))
        say(f"Run {run_no} of {RUNS}: {SYSTEMS['just_ask']}")
        keep("just_ask", run_no, await just_ask(client, card, pitch, run_no=run_no))

    # Shuffled before anyone rewrites or judges a line, so its place says nothing about its author.
    random.Random(setup).shuffle(written)
    say("Judging the guesses, without saying who wrote them.")
    plain = await in_plain_words(client, [line.text for *_, line in written])
    decisions = await judge(client, pitch, business.real, plain)
    return Evaluation(
        business=business.name,
        used_for=business.used_for,
        made_at=datetime.now().astimezone(),
        setup=setup,
        real=business.real,
        guesses=tuple(
            Guess(
                system=system,
                run_no=run_no,
                rank=rank,
                as_written=line.text,
                plain=words,
                closest=decision.closest,
                change=decision.change,
                same=decision.same,
            )
            for (system, run_no, rank, line), words, decision in zip(
                written, plain, decisions, strict=True
            )
        ),
        unusable=unusable,
        rupees_with_gst=float(
            add_gst(client.meter.prices, client.meter.spent + client.meter.reused)
        ),
        public_sources=business.public_sources,
    )


def planned_baselines(
    settings: Config, card: IdeaCard, pitch: Pitch | None, count: int
) -> list[PlannedCalls]:
    return [
        a_call(settings, "synthesis", len(JUST_ASK) + 400, 900),
        *calls_to_ask(settings, card, pitch, len(NOBODY) + 60, count),
    ]


def planned_evaluation(
    settings: Config, business: Business, prepared: Prepared | None
) -> list[PlannedCalls]:
    card, guesses = business.card, RUNS * len(SYSTEMS) * TOP
    pitch = prepared.pitch if prepared else None
    rewriting = len(PLAIN) + LINES_AT_ONCE * GUESS_CHARS
    verdict = 45 + max(map(len, business.real)) // 3  # tokens, with the objection written out
    judging = len(JUDGE) + 300 + sum(map(len, business.real)) + GUESSES_AT_ONCE * GUESS_CHARS
    calls = [
        *calls_to_ask(settings, card, pitch, USUAL_PERSON_CHARS, PEOPLE),
        *planned_baselines(settings, card, pitch, PEOPLE),
    ] * RUNS + [
        a_call(settings, "judge", rewriting, LINES_AT_ONCE * 30, -(-guesses // LINES_AT_ONCE)),
        a_call(
            settings, "judge", judging, GUESSES_AT_ONCE * verdict, -(-guesses // GUESSES_AT_ONCE)
        ),
    ]
    return calls if prepared else [*calls, *calls_to_prepare(settings)]


def evaluation_file(business: Business, setup: str) -> Path:
    return business.results / f"evaluation-{setup}.json"


def sheet_file(results: Path, setup: str) -> Path:
    return results / f"to-check-{setup}.csv"


def save_evaluation(business: Business, evaluation: Evaluation) -> None:
    path = evaluation_file(business, evaluation.setup)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(evaluation.model_dump_json(indent=2), encoding="utf-8")


def load_evaluation(path: Path) -> Evaluation:
    try:
        return Evaluation.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError:
        raise BaithakError(f"{path} cannot be read. Did another version write it?") from None


def every_business() -> list[tuple[list[Evaluation], Marks]]:
    """All evaluations of each business in eval/, with the marks for the newest one."""
    found = []
    for results in sorted((config.ROOT / "eval").glob("*/results")):
        done = [load_evaluation(path) for path in results.glob("evaluation-*.json")]
        if done:
            newest = max(done, key=lambda one: one.made_at)
            found.append((done, read_sheet(sheet_file(results, newest.setup), newest)))
    return found
