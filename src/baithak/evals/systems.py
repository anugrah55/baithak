"""The systems that are compared. Each gives the ten objections it finds most likely.

The swarm asks simulated people and sorts what they say. Baseline A asks a model once, with the
question in objections.py. Baseline B is the same pipeline as the swarm, but every voice gets the
same few words instead of a person.
"""

from collections.abc import Callable, Sequence

from baithak.card import IdeaCard
from baithak.errors import BaithakError
from baithak.llm.client import LLMClient
from baithak.objections import TOP, Line
from baithak.prepare import Pitch
from baithak.simulate.group import Grouping, group_objections
from baithak.simulate.react import Answer, Voice, ask_everyone

NOBODY = """\
An adult in {where}. They fit this description: {target}. Nothing else is known about them."""

TOO_MANY_SILENT = 0.1


class CountedLine(Line):
    """A line of a top ten that comes from many simulated answers."""

    answers: int  # how many of them raised it


def voices_without_personas(card: IdeaCard, count: int) -> list[Voice]:
    """The target group in one line, for everybody. call_no keeps their saved replies apart."""
    words = NOBODY.format(where=card.where, target=card.target.rstrip("."))
    return [
        Voice(number=number, in_target=True, described_as=words, call_no=number)
        for number in range(1, count + 1)
    ]


async def ask_and_sort(
    client: LLMClient,
    card: IdeaCard,
    pitch: Pitch,
    voices: Sequence[Voice],
    *,
    run_no: int = 1,
    on_answer: Callable[[], None] = lambda: None,
) -> tuple[list[Answer], Grouping]:
    """The part of the pipeline that the swarm and baseline B share.

    A run with many missing answers would score badly because of a fault, so it is not used.
    """
    answers = await ask_everyone(
        client, pitch.text(), voices, card.language, run_no=run_no, on_answer=on_answer
    )
    silent = [answer for answer in answers if answer.reaction is None]
    if len(silent) > TOO_MANY_SILENT * len(answers):
        raise BaithakError(
            f"{len(silent)} of {len(answers)} simulated answers were unusable (for example: "
            f"{silent[0].problem}). The good ones are saved, so run this again."
        )
    grouping = await group_objections(client, answers, run_no=run_no)
    if grouping.failed or grouping.may_repeat:
        what = "sorting some objections" if grouping.failed else "looking for repeated concerns"
        raise BaithakError(
            f"The model gave no usable answer when {what}, so this list would be unfair to "
            f"compare. Everything else is saved, so run this again."
        )
    return answers, grouping


def top_ten(grouping: Grouping) -> list[CountedLine]:
    return [
        CountedLine(
            name=theme.name,
            concern=theme.concern,
            answers=len({said.person for said in theme.said}),
        )
        for theme in grouping.themes[:TOP]
    ]
