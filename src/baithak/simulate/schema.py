"""What one simulated person says about a pitch.

The order of the fields matters: a person describes today before judging the pitch.
"""

import re
from typing import Literal

from pydantic import field_validator

from baithak.checked import Sentence
from baithak.config import Strict

Category = Literal["price", "trust", "need", "habit", "access", "family", "quality", "other"]


LABEL_AT_THE_END = re.compile(
    r"(?<=[.,;])\s*(?:price|trust|need|habit|access|family|quality|other)\.?$", re.IGNORECASE
)


class Objection(Strict):
    """The text comes first. With the category first, a model picks a label and then writes
    something to fit it, and everybody ends up with one line about trust, habit and price."""

    text: Sentence
    category: Category

    @field_validator("text")
    @classmethod
    def _without_label(cls, text: str) -> str:
        """The model sometimes writes the category at the end of the sentence as well."""
        return LABEL_AT_THE_END.sub("", text).rstrip(" ,;")


class Reaction(Strict):
    """The first two answers must have something in them. Sarvam sometimes returns a valid form with
    nothing written in it, and that would otherwise count as a person who said no."""

    today_i: Sentence
    first_reaction: Sentence
    would_consider: Literal["yes", "maybe", "no"]
    objections: list[Objection]
    price_reaction: Literal["too_high", "fair", "so_low_i_doubt_quality", "cannot_say"]
    questions_before_buying: list[str]
    who_else_decides: str
    what_would_change_my_mind: str
