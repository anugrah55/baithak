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
SPOT_CHECK = 5  # the owner checks one row in five


class Guess(Strict):
    """One line of one top ten, and what the judge made of it."""

    system: System
    run_no: int
    rank: int
    as_written: str
    plain: str  # rewritten in one style, so the judge cannot tell who wrote it
    closest: int  # number of the closest real objection
    change: str  # what the judge said would settle that objection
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
    public_sources: tuple[str, ...] = ()  # none if the real objections come from interviews

    @property
    def is_fake(self) -> bool:
        return self.business.startswith("FAKE_")

    @property
    def rows_for_the_owner(self) -> int:
        return -(-len(self.guesses) // SPOT_CHECK)

    @property
    def rows_to_check(self) -> int:
        """The gate can hang on a few matches, so the judge decides nothing on a kept-back
        business."""
        return len(self.guesses) if self.used_for == "final" else self.rows_for_the_owner


class Mark(Strict):
    """What a person or Claude wrote about one row. matches is 0 when it is like no real
    objection."""

    matches: int | None = None
    worth_asking: bool | None = None
    by: str = ""  # empty for the owner


Marks = Mapping[int, Mark]


def match_of(row: int, guess: Guess, marks: Marks) -> int:
    """The real objection this guess counts for, or 0. A mark beats the judge."""
    mark = marks.get(row, Mark())
    if mark.matches is not None:
        return mark.matches
    return guess.closest if guess.same else 0


class Score(Strict):
    system: System
    found: tuple[frozenset[int], ...]  # the real objections found, for each run
    worth_asking: int  # other guesses that were marked as worth asking
    worth_asked: int  # how many other guesses have a mark for that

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
    """How far the sheet has been filled in, and how well the judge did.

    Most rows match nothing, and that is easy to agree on. So only the others say how good it is.
    """

    needed: int
    first_empty: int | None  # the first needed row that is still empty
    marked: int
    by_owner: int
    matches: int  # marked rows where the mark or the judge says it matches
    agreed: int  # how many of those they matched to the same objection


def spot_check(evaluation: Evaluation, marks: Marks) -> SpotCheck:
    done = {row: mark.matches for row, mark in marks.items() if mark.matches is not None}
    needed = evaluation.rows_to_check
    pairs = [
        (matches, match_of(row, evaluation.guesses[row - 1], {})) for row, matches in done.items()
    ]
    return SpotCheck(
        needed=needed,
        first_empty=next((row for row in range(1, needed + 1) if row not in done), None),
        marked=len(done),
        by_owner=sum(not marks[row].by for row in done),
        matches=sum(any(pair) for pair in pairs),
        agreed=sum(mark == judge for mark, judge in pairs if mark),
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
        if row := spot_check(done[-1], marks).first_empty:
            problems.append(
                f"{name}: every row of the sheet has to be filled in, because the marks decide. "
                f"Row {row} is still empty."
            )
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
        checked, share = spot_check(done[-1], marks).by_owner, done[-1].rows_for_the_owner
        if checked < share:
            lines.append(
                f"The owner has checked {checked} rows of {done[-1].business} so far. At least "
                f"{share} are needed before this counts as checked."
            )
    if any(done[-1].public_sources for done, _ in kept_back):
        lines.append(
            "The real objections come from public sources, not from interviews about these ideas."
        )
    return Gate(state="PASSED" if passed else "FAILED", reasons=tuple(lines))
