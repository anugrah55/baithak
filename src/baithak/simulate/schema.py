"""What one simulated person says about a pitch.

The order of the fields matters: a person describes today before judging the pitch.
"""

from typing import Literal

from baithak.config import Strict

Category = Literal["price", "trust", "need", "habit", "access", "family", "quality", "other"]


class Objection(Strict):
    category: Category
    text: str


class Reaction(Strict):
    today_i: str
    first_reaction: str
    would_consider: Literal["yes", "maybe", "no"]
    objections: list[Objection]
    price_reaction: Literal["too_high", "fair", "so_low_i_doubt_quality", "cannot_say"]
    questions_before_buying: list[str]
    who_else_decides: str
    what_would_change_my_mind: str
