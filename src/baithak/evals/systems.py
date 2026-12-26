"""The systems that are compared. Each gives the ten objections it finds most likely.

The swarm is the pipeline of `baithak run`. Baseline A asks a model once. Baseline B is the same
pipeline as the swarm, but every voice gets the same few words instead of a person.
"""

from collections.abc import Callable, Sequence
from typing import Annotated, Any

from pydantic import Field, create_model

from baithak.card import IdeaCard
from baithak.checked import only_numbers_from
from baithak.config import Strict, Written
from baithak.errors import BaithakError
from baithak.evals.score import TOP
from baithak.llm.client import LLMClient
from baithak.llm.types import Message
from baithak.prepare import Pitch
from baithak.simulate.group import ONE_CONCERN, Grouping, NamedConcern, group_objections
from baithak.simulate.react import Answer, Voice, ask_everyone

JUST_ASK = (
    """\
You know how people in India live, work, earn and spend. Below is something for sale and who it is \
for. List the ten objections these customers are most likely to raise, the most likely first.

How to tell objections apart
- An objection is one specific reason not to buy, not a topic. No two on your list may mean the \
same.
"""
    + ONE_CONCERN
    + """\
- Use only what you are told about the offer. The customers know nothing else about it either, and \
may doubt or miss what is left out. Add no prices, competitors or market figures of your own.

Fill in
- notes: think before you answer. How do these customers handle this need today? What does the \
price mean to them? Who else has a say? What would stop, annoy or worry them if this were part of \
their life for a whole month?
- objections: exactly ten, in plain English. For each one:
  - name: what is wrong with the offer, in two to six words
  - concern: one sentence saying exactly what worries people about it"""
)

NOBODY = """\
An adult in {where}. They fit this description: {target}. Nothing else is known about them."""

TOO_MANY_SILENT = 0.1


class Line(Strict):
    """One line of a top ten."""

    name: str
    concern: str
    answers: int | None = None  # how many simulated answers raised it. Baseline A has no answers

    @property
    def text(self) -> str:
        return f"{self.name}: {self.concern}"


async def just_ask(
    client: LLMClient, card: IdeaCard, pitch: Pitch, *, run_no: int = 1
) -> list[Line]:
    text = only_numbers_from(pitch.text(), card.target)
    one = create_model("Objection", __base__=NamedConcern, name=(text, ...), concern=(text, ...))
    shape = create_model(
        "JustAsk",
        __base__=Strict,
        notes=(Written, ...),
        objections=(Annotated[list[one], Field(min_length=TOP, max_length=TOP)], ...),
    )
    messages = (
        Message(role="system", content=JUST_ASK),
        Message(role="user", content=f"{pitch.text()}\nWho it is for: {card.target}"),
    )
    reply = await client.ask("synthesis", messages, shape, run_no=run_no)
    if reply.value is None:
        raise BaithakError(
            f"Baseline A gave no usable list ({reply.problem}). Everything so far is saved, so "
            f"run this again."
        )
    said: Any = reply.value
    return [Line(name=line.name, concern=line.concern) for line in said.objections]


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


def top_ten(grouping: Grouping) -> list[Line]:
    return [
        Line(
            name=theme.name,
            concern=theme.concern,
            answers=len({said.person for said in theme.said}),
        )
        for theme in grouping.themes[:TOP]
    ]
