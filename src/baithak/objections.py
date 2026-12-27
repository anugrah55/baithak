"""Finds likely objections by asking the model directly, three times, and merging the lists.

On two published studies that were kept back for testing, one such question found more of the real
objections than 60 simulated people did. See DECISIONS.md.

The model only says which lines repeat each other. Linking, counting and ordering happen in code.
"""

from collections.abc import Sequence
from typing import Annotated, Any, Literal

from pydantic import Field, create_model

from baithak.card import IdeaCard
from baithak.checked import only_numbers_from
from baithak.config import Strict, Written
from baithak.errors import BaithakError
from baithak.llm.client import LLMClient
from baithak.llm.types import Message
from baithak.personas.clean import finds_religion
from baithak.prepare import Pitch
from baithak.simulate.group import ONE_CONCERN, NamedConcern, label
from baithak.simulate.react import all_or_stop

TOP = 10  # the question below says ten as well
LISTS = 3  # a third list still found something new on all three offers we tested

# Baseline A of the evaluation is this same question, so a change here needs a new evaluation.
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

MERGE = (
    """\
A model was asked several times what customers in India may object to about the same thing for \
sale. Below are its lists, one after the other, and every line has a letter. Some concerns are on \
more than one list, in other words.

How to tell concerns apart
"""
    + ONE_CONCERN
    + """\
- The same topic is not enough. If you are not sure, they are two concerns.

Go through the lines after the first list, in order. For each one:
- settled_by: the one change by the seller that would settle it, in a few words
- repeats: the letter of the line on an earlier list that this same change would settle, or none"""
)


class Line(Strict):
    """One line of a top ten."""

    name: str
    concern: str
    answers: int | None = None  # how many simulated answers raised it. A direct list has none

    @property
    def text(self) -> str:
        return f"{self.name}: {self.concern}"


async def just_ask(
    client: LLMClient, card: IdeaCard, pitch: Pitch, *, run_no: int = 1, call_no: int = 0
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
    reply = await client.ask("synthesis", messages, shape, run_no=run_no, call_no=call_no)
    if reply.value is None:
        raise BaithakError(
            f"The model gave no usable list of objections ({reply.problem}). Everything so far is "
            f"saved, so run this again."
        )
    said: Any = reply.value
    return [Line(name=line.name, concern=line.concern) for line in said.objections]


class Place(Strict):
    """Where a line stands: on which list, and how high. Both count from 1."""

    list_no: int
    rank: int


class Concern(Strict):
    """One objection, with a link to every line that says it. The first of them gave the words."""

    letter: str
    name: str
    concern: str
    lines: tuple[Place, ...]

    @property
    def lists(self) -> int:
        return len({place.list_no for place in self.lines})


async def ask_for_lists(
    client: LLMClient, card: IdeaCard, pitch: Pitch, *, run_no: int = 1
) -> list[list[Line]]:
    """The same question several times. No list sees another one."""
    return await all_or_stop(
        [just_ask(client, card, pitch, run_no=run_no, call_no=call_no) for call_no in range(LISTS)]
    )


def leave_out_religion(
    lists: Sequence[Sequence[Line]], card: IdeaCard
) -> tuple[list[list[Line]], int]:
    """The lists without lines that bring up religion or caste, and how many of those there were."""
    find = finds_religion(card.what_it_is, card.target)
    kept = [[line for line in lines if not find(line.text)] for lines in lists]
    return kept, sum(map(len, lists)) - sum(map(len, kept))


async def merge(
    client: LLMClient, lists: Sequence[Sequence[Line]], *, run_no: int = 1
) -> list[Concern] | None:
    """One list without repeats. None means that the model gave no usable answer."""
    places, lines = in_order(lists)
    letters = [label(number) for number in range(len(lines))]
    if not lines:
        return []
    # A list has no repeats of its own, so a line is only compared with the lists before it. Writing
    # down what would settle a line, just before deciding, makes the decision better.
    looks = {
        letter: (
            create_model(
                f"Look{letter}",
                __base__=Strict,
                settled_by=(Written, ...),
                repeats=(Literal[(*_before(place, places, letters), "none")], ...),
            ),
            ...,
        )
        for letter, place in zip(letters, places, strict=True)
        if place.list_no > places[0].list_no
    }
    if not looks:
        return link(lists, {})
    messages = (
        Message(role="system", content=MERGE),
        Message(role="user", content=_with_letters(places, lines, letters)),
    )
    shape = create_model("Merged", __base__=Strict, **looks)
    reply = await client.ask("synthesis", messages, shape, run_no=run_no)
    if reply.value is None:
        return None
    said = {letter: look["repeats"] for letter, look in reply.value.model_dump().items()}
    return link(
        lists,
        {
            letters.index(letter): letters.index(earlier)
            for letter, earlier in said.items()
            if earlier != "none"
        },
    )


def link(lists: Sequence[Sequence[Line]], repeats: dict[int, int]) -> list[Concern]:
    """Puts repeats together. Each number is a line, counted through all lists from 0, and each
    repeat points to an earlier line."""
    places, lines = in_order(lists)
    found: dict[int, list[Place]] = {}
    for number, place in enumerate(places):
        first = number
        while first in repeats:
            first = repeats[first]
        found.setdefault(first, []).append(place)

    def order(first: int) -> tuple[int, int, int]:
        """What the model comes back to goes first, then what it puts high on a list."""
        behind = found[first]
        return -len({p.list_no for p in behind}), min(p.rank for p in behind), first

    return [
        Concern(
            letter=label(number),
            name=lines[first].name,
            concern=lines[first].concern,
            lines=tuple(found[first]),
        )
        for number, first in enumerate(sorted(found, key=order))
    ]


def in_order(lists: Sequence[Sequence[Line]]) -> tuple[list[Place], list[Line]]:
    """Every line of every list, one list after the other."""
    both = [
        (Place(list_no=list_no, rank=rank), line)
        for list_no, lines in enumerate(lists, 1)
        for rank, line in enumerate(lines, 1)
    ]
    return [place for place, _ in both], [line for _, line in both]


def _before(place: Place, places: Sequence[Place], letters: Sequence[str]) -> list[str]:
    return [
        letter
        for letter, other in zip(letters, places, strict=True)
        if other.list_no < place.list_no
    ]


def _with_letters(places: Sequence[Place], lines: Sequence[Line], letters: Sequence[str]) -> str:
    text = []
    for place, line, letter in zip(places, lines, letters, strict=True):
        if place.rank == 1:
            text.append(f"\nList {place.list_no}")
        text.append(f"{letter}. {line.text}")
    return "\n".join(text).strip()
