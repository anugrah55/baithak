"""Decides which guesses are the same concern as a real objection.

The judge gets the guesses of all systems mixed together and rewritten in one style, so it cannot
tell who wrote what.
"""

from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, create_model

from baithak.checked import only_numbers_from
from baithak.config import Strict, Written
from baithak.errors import BaithakError
from baithak.llm.client import LLMClient
from baithak.llm.types import Message
from baithak.prepare import Pitch
from baithak.simulate.react import all_or_stop

LINES_AT_ONCE = 15
GUESSES_AT_ONCE = 10

PLAIN = """\
Below are numbered lines about what puts customers off something. Different people wrote them. \
Rewrite each one as one plain English sentence, so that all of them read as if one person wrote \
them.
- Start each sentence with "Customers".
- Keep the meaning and the specific reason exactly as they are. Add nothing, and make nothing more \
general or more detailed.
- Use at most 25 words."""

JUDGE = """\
A founder in India talked to real customers about something for sale and wrote down their \
objections. Other people, who did not see that list, guessed what customers might object to. For \
each guess, decide whether it is the same concern as one of the real objections.

What was for sale
{pitch}

The real objections
{real}

How to decide
- Two lines are the same concern if the same change by the seller would settle both, and \
different concerns if they need different changes.
- The same topic is not enough. "These shoes hurt my feet" and "these shoes wear out fast" are \
both about the shoes, but they are two concerns.
- Different words, another language or more detail do not matter. "These shoes cost too much for \
my salary" and "I can get shoes for less" are one concern: they cost too much.
- Real customers explain a concern with details from their own life. Those details do not make it \
a different concern. "I work until eight, and your shop is shut by then" and "the shop closes too \
early" are one concern: the opening hours.
- If you are torn, they are not the same.

For each numbered guess, in this order:
- closest: the real objection that comes closest
- change: what the seller would have to change to settle that real objection, in a few words
- same_concern: true if that one change would settle the guess as well, otherwise false"""


class Decision(Strict):
    closest: int
    change: str  # what would settle the closest real objection
    same: bool


async def in_plain_words(client: LLMClient, lines: Sequence[str]) -> list[str]:
    async def rewrite(batch: Sequence[str]) -> list[str]:
        text = _numbered(batch)
        shape = _one_field_each("PlainLines", len(batch), only_numbers_from(text))
        messages = (Message(role="system", content=PLAIN), Message(role="user", content=text))
        return list((await _must_answer(client, messages, shape)).values())

    return await _in_batches(rewrite, lines, LINES_AT_ONCE)


async def judge(
    client: LLMClient, pitch: Pitch, real: Sequence[str], guesses: Sequence[str]
) -> list[Decision]:
    # The judge writes the objection out. With a bare number it sometimes named the wrong one.
    listed = [f"{number}. {text}" for number, text in enumerate(real, 1)]
    rules = JUDGE.format(pitch=pitch.text(), real="\n".join(listed))
    system = Message(role="system", content=rules)
    one = create_model(
        "Judgement",
        __base__=Strict,
        closest=(Literal[tuple(listed)], ...),
        change=(Written, ...),
        same_concern=(bool, ...),
    )

    async def decide(batch: Sequence[str]) -> list[Decision]:
        ask = Message(role="user", content=f"The guesses\n{_numbered(batch)}")
        shape = _one_field_each("Judged", len(batch), one)
        said = await _must_answer(client, (system, ask), shape)
        return [
            Decision(
                closest=listed.index(each["closest"]) + 1,
                change=each["change"],
                same=each["same_concern"],
            )
            for each in said.values()
        ]

    return await _in_batches(decide, guesses, GUESSES_AT_ONCE)


async def _must_answer(
    client: LLMClient, messages: Sequence[Message], shape: type[BaseModel]
) -> dict[str, Any]:
    """A missing batch would skew the scores, so the evaluation stops instead."""
    reply = await client.ask("judge", messages, shape)
    if reply.value is None:
        raise BaithakError(
            f"The judge gave no usable answer ({reply.problem}). Everything so far is saved, so "
            f"run this again."
        )
    return reply.value.model_dump()


async def _in_batches(work: Any, items: Sequence[str], size: int) -> list[Any]:
    batches = [items[start : start + size] for start in range(0, len(items), size)]
    done = await all_or_stop([work(batch) for batch in batches])
    return [result for batch in done for result in batch]


def _one_field_each(name: str, count: int, kind: Any) -> type[BaseModel]:
    """One required field for each line, so none can be skipped."""
    fields = {f"n{number}": (kind, ...) for number in range(1, count + 1)}
    return create_model(name, __base__=Strict, **fields)


def _numbered(lines: Sequence[str]) -> str:
    return "\n".join(f"{number}. {line}" for number, line in enumerate(lines, 1))
