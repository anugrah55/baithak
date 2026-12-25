"""The idea card a founder writes, and the questions we ask when a field is too vague to use."""

import re
from pathlib import Path
from typing import Literal

from pydantic import ConfigDict

from baithak.config import Strict, Written, read_yaml_file
from baithak.errors import VagueCard
from baithak.personas.clean import BlockedWords, load_blocked_words
from baithak.simulate.prompts import Language

HYPE_IN_PRICE = re.compile(r"\b(?:only|just|sirf|flat|mere)\b|!", re.IGNORECASE)
CURRENCY = {"rs", "inr", "rupee", "rupees", "rupaye", "re"}
VAGUE = """
    everyone everybody anyone anybody all any every person persons people public general customer
    customers user users consumer consumers indian indians india bharat sab sabhi log logon who want
    wants need needs like likes it this that the a an and or of in from with ke liye
"""
SAYS_NOTHING = frozenset(VAGUE.split())


class Place(Strict):
    city: Written
    state: Written
    zone: Literal["urban", "rural"]
    district: Written | None = None  # only for a city that the people dataset does not know


class IdeaCard(Strict):
    # A founder may write a bare 2600 as the price. It should lead to a question, not a type error.
    model_config = ConfigDict(coerce_numbers_to_str=True)

    name: Written
    what_it_is: Written
    price: Written
    target: Written
    location: Place
    channel: Written
    language: Language
    today_they: str = ""
    want_to_learn: tuple[str, ...] = ()

    @property
    def where(self) -> str:
        return f"{self.location.city}, {self.location.state}"

    @property
    def plain_price(self) -> str:
        return re.sub(r"\s+", " ", HYPE_IN_PRICE.sub("", self.price)).strip()


def load_card(path: Path) -> IdeaCard:
    card = read_yaml_file(IdeaCard, path)
    if questions := questions_about(card, load_blocked_words()):
        raise VagueCard(
            f"{path.name} needs a clearer answer first:\n"
            + "\n".join(f"  - {question}" for question in questions)
        )
    return card


def questions_about(card: IdeaCard, blocked: BlockedWords) -> list[str]:
    questions = []
    if len(_words(card.what_it_is)) < 3:
        questions.append(
            f'what_it_is says "{card.what_it_is}". What exactly does a customer get, and how often?'
        )
    price = [word for word in _words(card.plain_price) if word not in CURRENCY]
    if not re.search(r"\d", card.price) and "free" not in price:
        questions.append(f'price says "{card.price}". How many rupees, and for what?')
    elif not price:
        questions.append(
            f'price says "{card.price}". Is that per month, per piece, one time, or something else?'
        )
    place = _words(card.where)
    if not [word for word in _words(card.target) if word not in SAYS_NOTHING | set(place)]:
        questions.append(
            f'target says "{card.target}". Who needs this most? Name their work, age or situation, '
            f"for example: office-goers living away from family."
        )
    if blocked.pattern("worship", "places", "people", "beliefs", "gods", "caste").search(
        card.target
    ):
        questions.append(
            f'target says "{card.target}". Baithak never picks or describes people by religion or '
            f"caste. Which need or situation do you mean instead?"
        )
    if len(_words(card.channel)) < 2:
        questions.append(
            f'channel says "{card.channel}". How do people order, and how do they pay?'
        )
    return questions


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", text.lower())
