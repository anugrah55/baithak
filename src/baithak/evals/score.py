"""Scores and the M1 gate. Nothing here calls a model, and every rule was fixed before any results.

A guess matches at most one real objection, and each real objection counts once per run. So a second
guess about the same objection is a miss.
"""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Literal

from baithak.config import Strict

System = Literal["swarm", "just_ask", "no_personas"]
SYSTEMS: dict[System, str] = {
    "swarm": "Swarm",
    "just_ask": "Baseline A, just ask",
    "no_personas": "Baseline B, no personas",
}
TOP = 10
RUNS = 3
SPOT_CHECK = 5  # one row in five
ENOUGH_AGREEMENT = 0.8


class Guess(Strict):
    """One line of one top ten, and what the judge made of it."""

    system: System
    run_no: int
    rank: int
    as_written: str
    plain: str  # rewritten in one style, so the judge cannot tell who wrote it
    closest: int  # number of the closest real objection
    difference: str
    same: bool


class Evaluation(Strict):
    """One finished comparison. Rows are shuffled, so a row number does not give away the system."""

    business: str
    used_for: Literal["tuning", "final"]
    made_at: datetime
    setup: str
    real: tuple[str, ...]
    guesses: tuple[Guess, ...]
    unusable: int  # simulated answers that could not be used
    rupees_with_gst: float

    @property
    def is_fake(self) -> bool:
        return self.business.startswith("FAKE_")

    @property
    def rows_to_check(self) -> int:
        return -(-len(self.guesses) // SPOT_CHECK)


class Mark(Strict):
    """What the owner wrote about one row. matches is 0 when it is like no real objection."""

    matches: int | None = None
    worth_asking: bool | None = None


Marks = Mapping[int, Mark]


def match_of(row: int, guess: Guess, marks: Marks) -> int:
    """The real objection this guess counts for, or 0. The owner's word beats the judge's."""
    mark = marks.get(row, Mark())
    if mark.matches is not None:
        return mark.matches
    return guess.closest if guess.same else 0


class Score(Strict):
    system: System
    found: tuple[frozenset[int], ...]  # the real objections found, for each run
    worth_asking: int  # other guesses the owner would still ask about
    worth_asked: int  # how many other guesses the owner has marked

    @property
    def hits(self) -> tuple[int, ...]:
        return tuple(len(one) for one in self.found)


def scores(evaluation: Evaluation, marks: Marks) -> list[Score]:
    result = []
    for system in SYSTEMS:
        found = [set() for _ in range(RUNS)]
        opinions = []
        for row, guess in enumerate(evaluation.guesses, 1):
            if guess.system != system:
                continue
            if match := match_of(row, guess, marks):
                found[guess.run_no - 1].add(match)
            elif (opinion := marks.get(row, Mark()).worth_asking) is not None:
                opinions.append(opinion)
        result.append(
            Score(
                system=system,
                found=tuple(frozenset(one) for one in found),
                worth_asking=sum(opinions),
                worth_asked=len(opinions),
            )
        )
    return result


class SpotCheck(Strict):
    """How far the owner has got with checking the judge."""

    needed: int
    first_empty: int | None  # the first needed row that is still empty
    marked: int
    agreed: int
    all_marked: bool

    @property
    def problem(self) -> str | None:
        if self.first_empty:
            return f"rows 1 to {self.needed} of the sheet are not all filled in yet"
        if self.agreed < ENOUGH_AGREEMENT * self.marked and not self.all_marked:
            return (
                f"you and the judge agreed on only {self.agreed} of {self.marked} rows, so it "
                f"cannot be trusted here. Fill in every row, and your marks will decide"
            )
        return None


def spot_check(evaluation: Evaluation, marks: Marks) -> SpotCheck:
    done = {row: mark.matches for row, mark in marks.items() if mark.matches is not None}
    needed = evaluation.rows_to_check
    return SpotCheck(
        needed=needed,
        first_empty=next((row for row in range(1, needed + 1) if row not in done), None),
        marked=len(done),
        agreed=sum(
            matches == match_of(row, evaluation.guesses[row - 1], {})
            for row, matches in done.items()
        ),
        all_marked=len(done) == len(evaluation.guesses),
    )


class Gate(Strict):
    state: Literal["PASSED", "FAILED", "NOT EVALUATED"]
    reasons: tuple[str, ...]


def gate(businesses: Sequence[tuple[Sequence[Evaluation], Marks]]) -> Gate:
    """The verdict over every business. Each comes with all its evaluations and the marks for the
    newest one.

    The swarm has to find more real objections than both baselines, on average, for every business
    that was kept back from tuning.
    """
    real = [
        (sorted(done, key=lambda one: one.made_at), marks)
        for done, marks in businesses
        if done and not done[0].is_fake
    ]
    kept_back = [(done, marks) for done, marks in real if done[-1].used_for == "final"]
    problems = []
    if not kept_back or len(kept_back) == len(real):
        problems.append(
            "The gate needs at least two real businesses: one to tune on (used_for: tuning) and "
            "one kept back (used_for: final). FAKE_ data never counts."
        )
    for done, marks in kept_back:
        name = done[-1].business
        if len(done) > 1:
            problems.append(
                f"{name} was scored {len(done)} times with different prompts, settings or "
                f"objections. A business counts as kept back only if it was scored once."
            )
        if problem := spot_check(done[-1], marks).problem:
            problems.append(f"{name}: {problem}.")
    if problems:
        return Gate(state="NOT EVALUATED", reasons=tuple(problems))
    lines, passed = [], True
    for done, marks in kept_back:
        swarm, *baselines = [sum(score.hits) for score in scores(done[-1], marks)]
        passed = passed and all(swarm > other for other in baselines)
        lines.append(
            f"{done[-1].business}: over {RUNS} runs the swarm found {swarm}, baseline A "
            f"{baselines[0]} and baseline B {baselines[1]}."
        )
    return Gate(state="PASSED" if passed else "FAILED", reasons=tuple(lines))
