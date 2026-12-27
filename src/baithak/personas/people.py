"""Reads the simulated people from disk and picks who to ask."""

import random
import re
import zlib
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from pydantic import Field, field_validator, model_validator

from baithak.config import Strict
from baithak.errors import ConfigError, PeopleMissing
from baithak.personas import source
from baithak.personas.jobs import JobGroups
from baithak.personas.money import Zone
from baithak.simulate.prompts import Language

ONE_OUTSIDE_IN = 5  # every fifth person is outside the target, to bring in rejections
RUNS_APART = 3  # the evaluation makes three fresh runs
SHORTLIST = 2_000


class Filters(Strict):
    """Who counts as being in the target. Every field but the last two is a column of the data."""

    state: str
    districts: tuple[str, ...] = ()  # none means the whole state
    zone: Zone
    age_from: int = Field(default=18, ge=18, le=100)
    age_to: int = Field(default=100, ge=18, le=120)
    sex: str = Field(default="any", pattern="^(any|female|male)$")
    jobs: tuple[str, ...] = ()  # none means any
    marital_status: tuple[str, ...] = ()  # none means any
    education_at_least: str = "any"
    # The data cannot show these two, so they are told to the people in the target as facts.
    lives_without_family: bool = False
    assumed: str = ""

    @field_validator("assumed")
    @classmethod
    def _only_the_ending(cls, text: str) -> str:
        """It completes "This person ...", and models like to write that start again."""
        return re.sub(r"^\s*this person\b[\s.…]*", "", text, flags=re.IGNORECASE).rstrip(" .")

    @model_validator(mode="after")
    def _ages_in_order(self) -> "Filters":
        if self.age_from > self.age_to:
            raise ValueError("age_from is above age_to")
        return self


@dataclass(frozen=True)
class Candidate:
    """One row of the dataset, without its texts."""

    id: str
    sex: str
    age: int
    marital_status: str
    education: str
    job: str
    job_group: str
    zone: Zone
    state: str
    district: str
    speaks_hindi: bool


@dataclass(frozen=True)
class Asked:
    who: Candidate
    in_target: bool


class People:
    """The dataset on disk."""

    def __init__(self, language: Language, jobs: JobGroups) -> None:
        if missing := source.missing_mb(language):
            raise PeopleMissing(
                f"The simulated people are not on this computer yet. "
                f"Run `uv run baithak people {source.EDITION_FOR[language]}` first. "
                f"It downloads about {missing} MB from Hugging Face, once."
            )
        self._labels = source.labels_file()
        self._texts = source.text_file(language)
        self._jobs = jobs

    def places(self) -> dict[str, list[str]]:
        with source.connect() as db:
            rows = db.execute(
                f"SELECT state, list(DISTINCT district ORDER BY district) FROM '{self._labels}' "
                f"GROUP BY state"
            ).fetchall()
        return dict(rows)

    def living_in(self, state: str, zone: Zone, districts: Sequence[str] = ()) -> list[Candidate]:
        """Adults whose job fits their schooling, in a fixed order."""
        with source.connect() as db:
            rows = db.execute(
                f"SELECT uuid, sex, age, marital_status, education_level, occupation, zone, state, "
                f"district, first_language = 'Hindi' FROM '{self._labels}' "
                f"WHERE state = $state AND lower(zone) = $zone AND age >= 18 "
                f"AND (len($districts) = 0 OR list_contains($districts, district)) ORDER BY uuid",
                {"state": state, "zone": zone, "districts": list(districts)},
            ).fetchall()
        return [
            Candidate(
                id=str(uuid),
                sex=sex.lower(),
                age=age,
                marital_status=marital.lower().replace(" ", "_"),
                education=education,
                job=job,
                job_group=self._jobs.group_of(job),
                zone=zone_name.lower(),
                state=state_name,
                district=district,
                speaks_hindi=hindi,
            )
            for (
                uuid,
                sex,
                age,
                marital,
                education,
                job,
                zone_name,
                state_name,
                district,
                hindi,
            ) in rows
            if self._jobs.schooled_enough(job, education)
        ]

    def texts(self, ids: Sequence[str]) -> dict[str, tuple[str | None, str | None]]:
        with source.connect() as db:
            rows = db.execute(
                f"SELECT uuid, persona, professional_persona FROM '{self._texts}' "
                f"WHERE list_contains($ids, uuid)",
                {"ids": list(ids)},
            ).fetchall()
        return {str(uuid): (about, work) for uuid, about, work in rows}


def check_filters(filters: Filters, jobs: JobGroups) -> None:
    """A founder can edit the filters by hand, so say plainly which names exist."""
    if unknown := set(filters.jobs) - set(jobs.by_key):
        raise ConfigError(
            f"The filters name jobs that do not exist: {', '.join(sorted(unknown))}. "
            f"Choose from: {', '.join(jobs.by_key)}."
        )
    if filters.education_at_least not in ("any", *jobs.education_order):
        raise ConfigError(
            f'The filters have an unknown education_at_least: "{filters.education_at_least}". '
            f"Choose any or one of: {', '.join(jobs.education_order)}."
        )


def in_target(who: Candidate, filters: Filters, jobs: JobGroups) -> bool:
    order = jobs.education_order
    return (
        filters.age_from <= who.age <= filters.age_to
        and filters.sex in ("any", who.sex)
        and (not filters.jobs or who.job_group in filters.jobs)
        and (not filters.marital_status or who.marital_status in filters.marital_status)
        and (
            filters.education_at_least == "any"
            or order.index(who.education) >= order.index(filters.education_at_least)
        )
    )


def choose(
    filters: Filters, people: People, jobs: JobGroups, count: int, run_no: int
) -> tuple[list[Asked], list[str]]:
    """Pick who to ask, and explain anything the founder should know about the choice.

    People are picked one by one, so a run with 6 people asks the first 6 of a run with 60.
    """
    outside_count = count // ONE_OUTSIDE_IN
    here = people.living_in(filters.state, filters.zone, filters.districts)
    pools = [_split(here, filters, jobs)]
    if filters.districts and (
        len(pools[0][0]) < count - outside_count or len(pools[0][1]) < outside_count
    ):
        everywhere = people.living_in(filters.state, filters.zone)
        elsewhere = [who for who in everywhere if who.district not in filters.districts]
        pools.append(_split(elsewhere, filters, jobs))
    chosen_out = _pick([outside for _, outside in pools], outside_count, run_no, "outside")
    inside_count = count - len(chosen_out)
    chosen_in = _pick([inside for inside, _ in pools], inside_count, run_no, "inside")
    if len(chosen_in) < inside_count:
        raise PeopleMissing(
            f"Only {len(chosen_in)} people in the data fit the target, and {inside_count} are "
            f"needed. Loosen the filters, or ask fewer people with --n."
        )
    notes = []
    from_elsewhere = [
        who
        for who in chosen_in + chosen_out
        if filters.districts and who.district not in filters.districts
    ]
    if from_elsewhere:
        notes.append(
            f"{len(from_elsewhere)} of these {count} people come from other {filters.zone} parts "
            f"of {filters.state}, because the data has too few who fit in "
            f"{' and '.join(filters.districts)}. They are treated as if they lived there."
        )
    if len(chosen_out) < outside_count:
        notes.append("Hardly anyone falls outside these filters, so the target may be too broad.")
    return _mix(chosen_in, chosen_out), notes


def _split(
    everybody: list[Candidate], filters: Filters, jobs: JobGroups
) -> tuple[list[Candidate], list[Candidate]]:
    inside = [who for who in everybody if in_target(who, filters, jobs)]
    outside = [who for who in everybody if not in_target(who, filters, jobs)]
    return inside, outside


def _pick(pools: list[list[Candidate]], count: int, run_no: int, side: str) -> list[Candidate]:
    """Use up each pool before the next one, always taking the person whose traits came up least.

    A third of every pool is kept for each run number. So runs 1, 2 and 3 ask different people,
    unless there are too few of them.
    """
    rng = random.Random(f"run {run_no}, {side} the target")
    seen = [Counter[str]() for _ in SPREAD_OVER]
    chosen: list[Candidate] = []
    for pool in pools:
        kept = [
            who for who in pool if zlib.crc32(who.id.encode()) % RUNS_APART == run_no % RUNS_APART
        ]
        others = [
            who for who in pool if zlib.crc32(who.id.encode()) % RUNS_APART != run_no % RUNS_APART
        ]
        for part in (kept, others):
            rng.shuffle(part)
            left = [(who, [trait(who) for trait in SPREAD_OVER]) for who in part[:SHORTLIST]]
            while left and len(chosen) < count:
                best = min(
                    left, key=lambda item: sum(c[t] for c, t in zip(seen, item[1], strict=True))
                )
                left.remove(best)
                chosen.append(best[0])
                for counter, trait in zip(seen, best[1], strict=True):
                    counter[trait] += 1
    return chosen


def _mix(inside: list[Candidate], outside: list[Candidate]) -> list[Asked]:
    """Every fifth person is an outsider, so any first part of the list has about the same mix."""
    mixed: list[Asked] = []
    insiders, outsiders = iter(inside), iter(outside)
    while len(mixed) < len(inside) + len(outside):
        turn_of_outsider = len(mixed) % ONE_OUTSIDE_IN == ONE_OUTSIDE_IN - 1
        first, second = (outsiders, insiders) if turn_of_outsider else (insiders, outsiders)
        who = next(first, None)
        mixed.append(
            Asked(who, not turn_of_outsider)
            if who is not None
            else Asked(next(second), turn_of_outsider)
        )
    return mixed


SPREAD_OVER: tuple[Callable[[Candidate], str], ...] = (
    lambda who: who.district,
    lambda who: who.zone,
    lambda who: age_band(who.age),
    lambda who: who.sex,
    lambda who: who.job_group,
)


def age_band(age: int) -> str:
    for low, high in ((18, 24), (25, 34), (35, 44), (45, 59)):
        if age <= high:
            return f"{low} to {high}"
    return "60 and over"
