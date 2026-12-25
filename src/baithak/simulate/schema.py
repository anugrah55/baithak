"""What one simulated person says about a pitch.

The order of the fields matters: a person describes today before judging the pitch.
"""

from typing import Annotated, Literal

from pydantic import StringConstraints

from baithak.config import Strict

Category = Literal["price", "trust", "need", "habit", "access", "family", "quality", "other"]


# Sarvam sometimes returns a valid form with nothing written in it. Without this, a blank form would
# count as a person who said no.
Written = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Objection(Strict):
    category: Category
    text: Written


class Reaction(Strict):
    today_i: Written
    first_reaction: Written
    would_consider: Literal["yes", "maybe", "no"]
    objections: list[Objection]
    price_reaction: Literal["too_high", "fair", "so_low_i_doubt_quality", "cannot_say"]
    questions_before_buying: list[str]
    who_else_decides: str
    what_would_change_my_mind: str
