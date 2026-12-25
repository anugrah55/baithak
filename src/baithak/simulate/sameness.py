"""Measures how many simulated people said nearly the same thing as someone else."""

from collections.abc import Sequence
from itertools import combinations

from baithak.simulate.react import Answer

NEARLY_THE_SAME = 0.5  # share of three-word runs that two answers have in common
TOO_MANY = 0.2


def near_duplicates(answers: Sequence[Answer]) -> set[int]:
    """People whose answer is nearly the same as another person's."""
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
