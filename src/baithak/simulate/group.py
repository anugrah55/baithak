"""Sorts objections into themes. One call names the concerns, a second one drops repeats, and then
small batches of objections are placed under what is left. A last call joins the concerns that one
change by the seller would settle.

The model never counts. Every theme keeps links to the answers behind it, and code counts those.
"""

import string
from collections.abc import Sequence
from typing import Annotated, Any, Literal

from pydantic import Field, create_model

from baithak.checked import only_numbers_from
from baithak.config import Strict, Written
from baithak.errors import BaithakError
from baithak.llm.client import LLMClient
from baithak.llm.types import Message
from baithak.simulate.react import Answer, all_or_stop

MOST_THEMES = 20
MOST_EXTRA_THEMES = 6
LONGEST_LIST = 40  # a longer one is cut here. What fits none of these gets a second look anyway
BATCH = 25

# The evaluation uses this too, so every system and the judge tell concerns apart in the same way.
ONE_CONCERN = """\
- If the same change by the seller would settle two lines, they are one concern. If they need \
different changes, they are two. "These shoes hurt my feet" and "these shoes wear out fast" are \
both about the shoes, but they are two concerns.
"""

NAMING = (
    """\
Different people in India were told about the same thing for sale. Below is what puts them off, \
one line each. List the separate concerns behind these lines.

How to tell concerns apart
- Look only at what is wrong with the offer in their eyes. Ignore who says it and their personal \
reasons. "These shoes cost too much for my salary" and "these shoes cost more than my last pair" \
are one concern: they cost too much.
"""
    + ONE_CONCERN
    + """\
- So a concern is one specific reason, not a topic. No two concerns on your list may mean the same.
- Cover every line, the rare ones too. Name up to {most} concerns if the lines need that many.
- Use only what the lines say. Add no concern of your own.

Write in plain English, and leave out who these people are, how they live and how many they are. \
For each concern:
- name: what is wrong with the offer, in two to six words
- concern: one sentence saying exactly what worries people about it"""
)

REPEATS = """\
Different people in India were told about the same thing for sale. Below are the concerns they \
raised, each with a letter. The list was made in a hurry and some concerns are on it twice.

Go through the list in order. For each concern:
- settled_by: the one change by the seller that would settle it, in a few words
- repeats: if that same change would also settle an earlier concern, the letter of that earlier \
concern. If it needs a change of its own, none, even when the topic is the same.

The concerns
{concerns}"""

SORTING = """\
Different people in India were told about the same thing for sale. Below are the concerns they \
raised, each with a letter, and then a numbered list of what they said.

For each number, give the letter of the concern that says what is wrong with the offer in that \
person's eyes. Ignore who says it and their personal reasons. The same topic is not enough: if no \
concern on the list fits, answer none. Do not force it.

The concerns
{concerns}"""

# Asked concern by concern, the model gave several the same fix and still called them different. So
# this starts from the fixes.
JOINING = """\
Different people in India were told about the same thing for sale. Below are the concerns they \
raised, each with a letter. Some of them are the same concern in other words.

List the changes the seller could make. For each one:
- change: one specific thing the seller would do, in a few words. "Make it better" or "build \
trust" is not specific enough.
- settles: the letters of all concerns that this one change would settle.

How to put concerns together
- Every letter belongs to exactly one change. Many changes settle only one concern.
- Two concerns go together only if the very same change would settle both. The same topic is not \
enough: "these shoes hurt my feet" and "these shoes wear out fast" are both about the shoes, but \
they need different changes.

The concerns
{concerns}"""


class Said(Strict):
    """A link to one objection: which person, and which of their objections."""

    person: int
    position: int


class Theme(Strict):
    letter: str
    name: str
    concern: str
    said: tuple[Said, ...]


class Grouping(Strict):
    themes: tuple[Theme, ...]  # most people first
    fits_none: tuple[Said, ...]  # objections unlike any theme
    failed: tuple[Said, ...] = ()  # the model gave no usable answer about these
    may_repeat: bool = False  # a look for repeats failed, so a concern may be listed twice


class NamedConcern(Strict):
    """The name comes first. With the sentence first, a model rewrites the lines one by one instead
    of finding what they have in common."""

    name: Written
    concern: Written


class Objected(Strict):
    where: Said
    text: str


def objections_in(answers: Sequence[Answer]) -> list[Objected]:
    return [
        Objected(where=Said(person=answer.person, position=position), text=objection.text)
        for answer in answers
        if answer.reaction
        for position, objection in enumerate(answer.reaction.objections)
    ]


async def group_objections(
    client: LLMClient, answers: Sequence[Answer], *, run_no: int = 1
) -> Grouping:
    left = objections_in(answers)
    found: list[tuple[NamedConcern, list[Said]]] = []
    failed: list[Said] = []
    may_repeat = False
    # The second round gives rare concerns that the first list missed a chance of their own.
    for most in (MOST_THEMES, MOST_EXTRA_THEMES):
        if len(left) < (1 if not found else 2):
            break
        known = [concern for concern, _ in found]
        named = await _name_concerns(client, left, known, most, run_no)
        once = await _drop_repeats(client, named, run_no)
        may_repeat = may_repeat or once is None
        concerns = named if once is None else once
        placed, unread = await _sort_into(client, left, concerns, run_no)
        failed += unread
        found += [
            (concern, [item.where for item in left if placed.get(item.where) == number])
            for number, concern in enumerate(concerns)
        ]
        left = [item for item in left if item.where not in placed and item.where not in unread]
    target = {answer.person for answer in answers if answer.in_target}
    ranked = rank(found, target)
    joined = await _join(client, ranked, run_no)
    if joined is None:
        may_repeat = True
    else:
        ranked = rank(joined, target)
    return Grouping(
        themes=tuple(
            Theme(letter=label(place), name=one.name, concern=one.concern, said=tuple(said))
            for place, (one, said) in enumerate(ranked)
        ),
        fits_none=tuple(item.where for item in left),
        failed=tuple(failed),
        may_repeat=may_repeat,
    )


def label(place: int) -> str:
    """A to Z, then AA, AB and so on, so a long list of themes loses none."""
    first, last = divmod(place, 26)
    return (string.ascii_uppercase[first - 1] if first else "") + string.ascii_uppercase[last]


def rank(
    found: Sequence[tuple[NamedConcern, list[Said]]], target: set[int]
) -> list[tuple[NamedConcern, list[Said]]]:
    """Most different people first. In a tie, most people in the target. Empty themes go."""

    def order(theme: tuple[NamedConcern, list[Said]]) -> tuple[int, int]:
        people = {one.person for one in theme[1]}
        return -len(people), -len(people & target)

    return sorted((theme for theme in found if theme[1]), key=order)


async def _name_concerns(
    client: LLMClient,
    items: Sequence[Objected],
    known: Sequence[NamedConcern],
    most: int,
    run_no: int,
) -> list[NamedConcern]:
    said = "\n".join(f"- {item.text}" for item in items)
    covered = "\n".join(f"- {one.name}: {one.concern}" for one in known)
    text = only_numbers_from(said)
    shape = create_model("Concern", __base__=NamedConcern, name=(text, ...), concern=(text, ...))
    concerns = create_model(
        "Concerns",
        __base__=Strict,
        concerns=(Annotated[list[shape], Field(min_length=1)], ...),
    )
    messages = (
        Message(role="system", content=NAMING.format(most=most)),
        Message(
            role="user",
            content=(f"Already on the list, so leave these out\n{covered}\n\n" if known else "")
            + f"What puts them off\n{said}",
        ),
    )
    reply = await client.ask("synthesis", messages, concerns, run_no=run_no)
    if reply.value is None:
        raise BaithakError(
            f"The model could not sort the objections into themes ({reply.problem}). The answers "
            f"are saved, so running this again costs almost nothing."
        )
    named: Any = reply.value
    listed = named.concerns[:LONGEST_LIST]
    return [NamedConcern.model_validate(one.model_dump()) for one in listed]


async def _drop_repeats(
    client: LLMClient, concerns: Sequence[NamedConcern], run_no: int
) -> list[NamedConcern] | None:
    """A list made in one go often names a concern twice. The first mention stays.

    None means that the model gave no usable answer."""
    if len(concerns) < 2:
        return list(concerns)
    letters = [label(place) for place in range(len(concerns))]
    # Writing down what would settle a concern, just before deciding, makes the decision better.
    shape = create_model(
        "Repeats",
        __base__=Strict,
        **{
            letter: (
                create_model(
                    f"Look{letter}",
                    __base__=Strict,
                    settled_by=(Written, ...),
                    repeats=(Literal[(*letters[:place], "none")], ...),
                ),
                ...,
            )
            for place, letter in enumerate(letters)
        },
    )
    system = Message(role="system", content=REPEATS.format(concerns=_lettered(concerns)))
    ask = Message(role="user", content="Which concerns repeat an earlier one?")
    reply = await client.ask("synthesis", (system, ask), shape, run_no=run_no)
    if reply.value is None:
        return None
    looks = reply.value.model_dump()
    return [
        concern
        for letter, concern in zip(letters, concerns, strict=True)
        if looks[letter]["repeats"] == "none"
    ]


async def _join(
    client: LLMClient, ranked: Sequence[tuple[NamedConcern, list[Said]]], run_no: int
) -> list[tuple[NamedConcern, list[Said]]] | None:
    """One concern for each change that the seller would have to make. The biggest gives its name.

    None means that the model gave no usable answer."""
    if len(ranked) < 2:
        return list(ranked)
    left = {label(place): theme for place, theme in enumerate(ranked)}
    letters = Annotated[list[Literal[tuple(left)]], Field(min_length=1, max_length=len(left))]
    change = create_model("Change", __base__=Strict, change=(Written, ...), settles=(letters, ...))
    changes = Annotated[list[change], Field(min_length=1, max_length=len(left))]
    shape = create_model("Changes", __base__=Strict, changes=(changes, ...))
    concerns = _lettered([concern for concern, _ in ranked])
    messages = (
        Message(role="system", content=JOINING.format(concerns=concerns)),
        Message(role="user", content="Which changes would settle these concerns?"),
    )
    reply = await client.ask("synthesis", messages, shape, run_no=run_no)
    if reply.value is None:
        return None
    said: Any = reply.value
    joined = []
    for one in said.changes:
        # A letter that comes twice counts where it came first.
        same = [left.pop(letter) for letter in list(left) if letter in one.settles]
        if same:
            joined.append((same[0][0], [where for _, places in same for where in places]))
    return [*joined, *left.values()]  # a letter that the model forgot stays on its own


def _lettered(concerns: Sequence[NamedConcern]) -> str:
    return "\n".join(
        f"{label(place)}. {concern.name}: {concern.concern}"
        for place, concern in enumerate(concerns)
    )


async def _sort_into(
    client: LLMClient, items: Sequence[Objected], concerns: Sequence[NamedConcern], run_no: int
) -> tuple[dict[Said, int], list[Said]]:
    """Which concern each objection belongs to, and those the model gave no usable answer for.

    An objection in neither fits no concern on the list.
    """
    letters = [label(place) for place in range(len(concerns))]
    system = Message(role="system", content=SORTING.format(concerns=_lettered(concerns)))
    choice = Literal[(*letters, "none")]

    async def sort_batch(batch: Sequence[Objected]) -> tuple[dict[Said, int], list[Said]]:
        # One required field for each objection, so none can be skipped or counted twice.
        shape = create_model(
            "Sorted",
            __base__=Strict,
            **{f"n{number}": (choice, ...) for number in range(1, len(batch) + 1)},
        )
        lines = "\n".join(f"{number}. {item.text}" for number, item in enumerate(batch, 1))
        messages = (system, Message(role="user", content=f"What they said\n{lines}"))
        reply = await client.ask("synthesis", messages, shape, run_no=run_no)
        if reply.value is None:
            return {}, [item.where for item in batch]
        letter_of = reply.value.model_dump()
        placed = {
            item.where: letters.index(letter_of[f"n{number}"])
            for number, item in enumerate(batch, 1)
            if letter_of[f"n{number}"] != "none"
        }
        return placed, []

    batches = [items[start : start + BATCH] for start in range(0, len(items), BATCH)]
    results = await all_or_stop([sort_batch(batch) for batch in batches])
    placed = {where: number for result, _ in results for where, number in result.items()}
    return placed, [where for _, failed in results for where in failed]
