"""Finds likely objections by asking the model directly.

On two published studies that were kept back for testing, one such question found more of the real
objections than 60 simulated people did. See DECISIONS.md.
"""

from typing import Annotated, Any

from pydantic import Field, create_model

from baithak.card import IdeaCard
from baithak.checked import only_numbers_from
from baithak.config import Strict, Written
from baithak.errors import BaithakError
from baithak.llm.client import LLMClient
from baithak.llm.types import Message
from baithak.prepare import Pitch
from baithak.simulate.group import ONE_CONCERN, NamedConcern

TOP = 10  # the question below says ten as well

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
