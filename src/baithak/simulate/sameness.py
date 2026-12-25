"""Measures how many simulated people sound like someone else.

A model rarely repeats itself word for word. It gives the same reasons in other words, so we also
compare which concerns each person raised.
"""

from collections import defaultdict
from collections.abc import Sequence
from itertools import combinations

from baithak.simulate.group import Theme
from baithak.simulate.react import Answer

NEARLY_THE_SAME = 0.5  # share of three-word runs that two answers have in common
TOO_MANY = 0.2


def same_concerns(themes: Sequence[Theme]) -> set[int]:
    """People who raised exactly the same two or more concerns as another person."""
    raised: dict[int, set[str]] = defaultdict(set)
    for theme in themes:
        for said in theme.said:
            raised[said.person].add(theme.letter)
    together: dict[frozenset[str], set[int]] = defaultdict(set)
    for person, letters in raised.items():
        if len(letters) > 1:
            together[frozenset(letters)].add(person)
    return {person for people in together.values() if len(people) > 1 for person in people}


def near_duplicates(answers: Sequence[Answer]) -> set[int]:
    """People who used nearly the same words as another person."""
    runs = {
        answer.person: _three_word_runs(_all_text(answer)) for answer in answers if answer.reaction
    }
    copies: set[int] = set()
    for one, other in combinations(runs, 2):
        together = runs[one] | runs[other]
        if together and len(runs[one] & runs[other]) / len(together) >= NEARLY_THE_SAME:
            copies |= {one, other}
    return copies


def _all_text(answer: Answer) -> str:
    said = answer.reaction
    return " ".join([said.first_reaction, *(objection.text for objection in said.objections)])


def _three_word_runs(text: str) -> set[tuple[str, ...]]:
    words = "".join(c if c.isalnum() or c.isspace() else " " for c in text.lower()).split()
    return set(zip(words, words[1:], words[2:], strict=False))
