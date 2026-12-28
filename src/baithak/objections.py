"""Finds likely objections by asking the model directly, three times.

On two published studies that were kept back for testing, one such question found more of the real
objections than 60 simulated people did. See DECISIONS.md.

The lists repeat each other. The model could not tell reliably which lines mean the same, and once
it put "too expensive" under hygiene. So every line stays, and code only decides their order.
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from math import log, sqrt
from typing import Annotated, Any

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

# Two lines stand together if they share this much, from 0 to 1. On the offer we tune on, this was
# the lowest value that kept different worries apart.
ALIKE = 0.25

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


class Line(Strict):
    """One objection on one list."""

    name: str
    concern: str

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


class Concern(Line):
    """One line of one list, ready for the report. The two numbers count from 1."""

    letter: str
    list_no: int
    rank: int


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


def put_in_order(lists: Sequence[Sequence[Line]]) -> list[Concern]:
    """Every line of every list. What a list puts high comes first, and lines that share words stand
    together. Only the order depends on the words, so a mistake here hides nothing."""
    placed = [
        (list_no, rank, line)
        for list_no, lines in enumerate(lists, 1)
        for rank, line in enumerate(lines, 1)
    ]
    groups = _alike([line.text for _, _, line in placed])
    groups.sort(key=lambda group: min(placed[number][1] for number in group))
    in_order = [placed[number] for group in groups for number in group]
    return [
        Concern(
            letter=label(place), name=line.name, concern=line.concern, list_no=list_no, rank=rank
        )
        for place, (list_no, rank, line) in enumerate(in_order)
    ]


def _alike(texts: Sequence[str]) -> list[list[int]]:
    """Each text joins the group whose first text shares most with it, or starts a new one."""
    words = _weighted_words(texts)
    groups: list[list[int]] = []
    for number, each in enumerate(words):
        shared = [_shared(words[group[0]], each) for group in groups]
        if shared and max(shared) >= ALIKE:
            groups[shared.index(max(shared))].append(number)
        else:
            groups.append([number])
    return groups


def _weighted_words(texts: Sequence[str]) -> list[Mapping[str, float]]:
    """The first letters of every word, so "hygiene" and "hygienic" are the same. A word that only
    a few texts have weighs most, so the words of the offer itself hardly count."""
    found = [Counter(word[:5] for word in re.findall(r"[a-z]{3,}", text.lower())) for text in texts]
    texts_with = Counter(word for words in found for word in words)
    weighted = []
    for words in found:
        weights = {
            word: times * log(len(texts) / texts_with[word]) for word, times in words.items()
        }
        length = sqrt(sum(weight**2 for weight in weights.values())) or 1
        weighted.append({word: weight / length for word, weight in weights.items()})
    return weighted


def _shared(one: Mapping[str, float], other: Mapping[str, float]) -> float:
    return sum(weight * other.get(word, 0) for word, weight in one.items())
