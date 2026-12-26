"""Everything a run found, in one shape. All counting happens here, from links to raw answers."""

from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Literal

from baithak.card import IdeaCard
from baithak.config import Strict
from baithak.personas.describe import Person
from baithak.personas.people import Filters
from baithak.prepare import Pitch
from baithak.report.analyse import Analysis, InterviewGuide
from baithak.simulate.group import Grouping, Said
from baithak.simulate.react import Answer
from baithak.simulate.sameness import near_duplicates, same_concerns

WARNING = (
    "Simulated. A language model wrote every answer and quote here. This is not market research, "
    "and no quote may be used as a testimonial or review."
)
CREDIT = (
    "Simulated people are based on Nemotron-Personas-India by NVIDIA "
    "(https://huggingface.co/datasets/nvidia/Nemotron-Personas-India), licensed under CC BY 4.0 "
    "(https://creativecommons.org/licenses/by/4.0/). Changes: names and hints of religion or caste "
    "were removed, and money details were added."
)


class Quote(Strict):
    simulated: Literal[True] = True
    person: int
    said_by: str
    text: str


class ThemeResult(Strict):
    letter: str
    name: str
    concern: str
    people: int
    people_in_target: int
    quotes: tuple[Quote, ...]
    said: tuple[Said, ...]


class Results(Strict):
    simulated: Literal[True] = True
    warning: str = WARNING
    card: IdeaCard
    pitch: Pitch
    filters: Filters
    run_no: int
    made_on: date
    answered_by: tuple[str, ...]  # models
    asked: int
    answered: int
    answered_in_target: int
    themes: tuple[ThemeResult, ...]
    fits_none: tuple[Quote, ...]  # objections unlike any theme
    not_sorted: tuple[Quote, ...]  # objections the model gave no usable answer about
    price_reactions: dict[str, int]
    analysis: Analysis | None
    interview: InterviewGuide
    may_repeat: bool  # the look for repeated concerns failed
    sound_alike: int
    notes: tuple[str, ...]
    rupees_with_gst: float
    reused_rupees_with_gst: float
    credit: str = CREDIT


def count_people(said: Sequence[Said], among: set[int] | None = None) -> int:
    """Different people, not mentions. Someone who says a thing twice is one person."""
    people = {one.person for one in said}
    return len(people if among is None else people & among)


def make_results(
    *,
    card: IdeaCard,
    pitch: Pitch,
    filters: Filters,
    people: Mapping[int, Person],
    answers: Sequence[Answer],
    grouping: Grouping,
    analysis: Analysis | None,
    interview: InterviewGuide,
    run_no: int,
    made_on: date,
    notes: Sequence[str],
    rupees_with_gst: float,
    reused_rupees_with_gst: float,
) -> Results:
    valid = {answer.person: answer for answer in answers if answer.reaction}
    target = {number for number, answer in valid.items() if answer.in_target}
    prices = Counter(answer.reaction.price_reaction for answer in valid.values())

    def quote(said: Said) -> Quote:
        person = people[said.person]
        where = "in the target" if person.in_target else "outside the target"
        text = valid[said.person].reaction.objections[said.position].text
        return Quote(person=said.person, said_by=f"{person.age}, {person.job}, {where}", text=text)

    themes = []
    quoted: Counter[int] = Counter()
    for theme in grouping.themes:
        picked = pick_quotes(theme.said, people, quoted)
        quoted.update(said.person for said in picked)
        themes.append(
            ThemeResult(
                letter=theme.letter,
                name=theme.name,
                concern=theme.concern,
                people=count_people(theme.said),
                people_in_target=count_people(theme.said, target),
                quotes=tuple(quote(said) for said in picked),
                said=theme.said,
            )
        )

    return Results(
        card=card,
        pitch=pitch,
        filters=filters,
        run_no=run_no,
        made_on=made_on,
        answered_by=tuple(sorted({answer.model for answer in valid.values()})),
        asked=len(answers),
        answered=len(valid),
        answered_in_target=len(target),
        themes=tuple(themes),
        fits_none=tuple(quote(said) for said in grouping.fits_none),
        not_sorted=tuple(quote(said) for said in grouping.failed),
        price_reactions=dict(prices.most_common()),
        analysis=analysis,
        interview=interview,
        may_repeat=grouping.may_repeat,
        sound_alike=len(near_duplicates(answers) | same_concerns(grouping.themes)),
        notes=tuple(notes),
        rupees_with_gst=rupees_with_gst,
        reused_rupees_with_gst=reused_rupees_with_gst,
    )


def pick_quotes(
    said: Sequence[Said], people: Mapping[int, Person], quoted: Counter[int], count: int = 2
) -> list[Said]:
    """One quote each from different people: in the target if possible, then whoever has been quoted
    least so far, then somebody with a different kind of work."""
    picked: list[Said] = []
    left = list(said)
    while left and len(picked) < count:
        jobs = {people[one.person].job_group for one in picked}

        def order(one: Said, jobs: set[str] = jobs) -> tuple[bool, int, bool, int, int]:
            person = people[one.person]
            return (
                not person.in_target,
                quoted[one.person],
                person.job_group in jobs,
                one.person,
                one.position,
            )

        best = min(left, key=order)
        picked.append(best)
        left = [one for one in left if one.person != best.person]
    return picked
