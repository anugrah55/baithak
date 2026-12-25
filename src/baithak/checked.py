"""Rules for text a model writes. A reply that breaks one is refused, and the client asks again."""

import re
from collections.abc import Callable
from typing import Annotated, Any

from pydantic import AfterValidator

from baithak.config import Written

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
NUMBER_WORDS = "one|two|three|four|five|six|seven|eight|nine|ten|every"
COUNTING = re.compile(
    rf"%|\bper ?cent\b|\bpercentage\b|\bmajority\b|\bhalf (?:of )?(?:the|them|these)\b|"
    rf"\b(?:{NUMBER_WORDS}) (?:out of|in) (?:every )?(?:{NUMBER_WORDS})\b",
    re.IGNORECASE,
)


def _refuse(find: Callable[[str], set[str]], why: str) -> AfterValidator:
    def check(text: str) -> str:
        if found := find(text):
            raise ValueError(f"{why}: {', '.join(sorted(found))}")
        return text

    return AfterValidator(check)


def _has_words(text: str) -> str:
    """A model that is stuck sometimes fills a field with "..." only."""
    if sum(character.isalpha() for character in text) < 2:
        raise ValueError("write real words here")
    return text


Sentence = Annotated[Written, AfterValidator(_has_words)]

# No shares and no "six out of ten". Counting people is done in code.
NoCounts = Annotated[
    Sentence, _refuse(lambda text: set(COUNTING.findall(text)), "do not count or give shares")
]


def numbers_in(text: str) -> set[str]:
    return {number.replace(",", "").rstrip(".") for number in NUMBER.findall(text)}


def hide_numbers(text: str, *allowed: str) -> str:
    """Replaces every number that is not in the allowed texts, so a model cannot repeat it."""
    known = set().union(*(numbers_in(source) for source in allowed))
    return NUMBER.sub(lambda found: found[0] if numbers_in(found[0]) <= known else "...", text)


def only_numbers_from(*sources: str) -> Any:
    """Text whose every number also appears in the sources, so the model cannot make one up."""
    allowed = set().union(*(numbers_in(source) for source in sources))
    return Annotated[
        Sentence,
        _refuse(lambda text: numbers_in(text) - allowed, "leave out numbers you were not given"),
    ]


def words_without_counts(*sources: str) -> Any:
    """Both rules at once."""
    return Annotated[only_numbers_from(*sources), *NoCounts.__metadata__[-1:]]
