"""Rules for text a model writes. A reply that breaks one is refused, and the client asks again."""

import re
from collections.abc import Callable
from typing import Annotated, Any

from pydantic import AfterValidator

from baithak.config import Written

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
COUNTING = re.compile(r"%|\bper ?cent\b|\bpercentage\b|\bout of\b|\bmajority\b|\bhalf of\b", re.I)


def numbers_in(text: str) -> set[str]:
    return {number.replace(",", "").rstrip(".") for number in NUMBER.findall(text)}


def only_numbers_from(*sources: str) -> Any:
    """Text whose every number also appears in the sources, so the model cannot make one up."""
    allowed = set().union(*(numbers_in(source) for source in sources))
    return Annotated[Written, AfterValidator(_refuse(lambda text: numbers_in(text) - allowed))]


def words_without_counts(*sources: str) -> Any:
    """As above, and nothing that counts people either. Counting is done in code."""
    allowed = set().union(*(numbers_in(source) for source in sources))
    return Annotated[
        Written,
        AfterValidator(
            _refuse(lambda text: (numbers_in(text) - allowed) | set(COUNTING.findall(text)))
        ),
    ]


def _refuse(find: Callable[[str], set[str]]) -> Callable[[str], str]:
    def check(text: str) -> str:
        if found := find(text):
            raise ValueError(f"not allowed here: {', '.join(sorted(found))}")
        return text

    return check
