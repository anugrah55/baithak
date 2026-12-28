"""Turns what a founder typed into the form into a card, or into questions next to each field."""

from collections.abc import Mapping
from typing import Any

from baithak.card import IdeaCard, questions_about
from baithak.personas.clean import load_blocked_words

# The most letters a field takes. The estimate counts on short fields, and models do better too.
LONGEST = {
    "name": 80,
    "what_it_is": 600,
    "price": 120,
    "target": 300,
    "city": 80,
    "channel": 300,
    "want_to_learn": 1000,
}
OPTIONAL = {"want_to_learn"}

# States and union territories.
STATES = (
    "Andaman and Nicobar Islands",
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chandigarh",
    "Chhattisgarh",
    "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jammu and Kashmir",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Ladakh",
    "Lakshadweep",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Puducherry",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
)
CHOICES = {
    "state": {state: state for state in STATES},
    "zone": {"urban": "City or town", "rural": "Village"},
    "language": {"hinglish": "Hinglish", "hindi": "Hindi", "english": "English"},
}

EMPTY = "Please fill this in."
NOT_CHOSEN = "Please choose one."


def read_card(typed: Mapping[str, Any]) -> tuple[IdeaCard | None, dict[str, str]]:
    """The card, or what to ask about each field. Nothing is sent anywhere to find that out."""
    given = {name: one_line(typed.get(name)) for name in LONGEST if name != "want_to_learn"}
    learn = str(typed.get("want_to_learn") or "")
    problems = too_long({**given, "want_to_learn": learn}, LONGEST)
    problems |= {name: EMPTY for name, text in given.items() if not text}
    chosen = {name: str(typed.get(name) or "") for name in CHOICES}
    problems |= {name: NOT_CHOSEN for name, one in chosen.items() if one not in CHOICES[name]}
    if problems:
        return None, problems
    card = IdeaCard.model_validate(
        {
            "name": given["name"],
            "what_it_is": given["what_it_is"],
            "price": given["price"],
            "target": given["target"],
            "location": {
                "city": given["city"],
                "state": chosen["state"],
                "zone": chosen["zone"],
            },
            "channel": given["channel"],
            "language": chosen["language"],
            "want_to_learn": lines_of(learn),
        }
    )
    asked = {
        question.field: question.ask for question in questions_about(card, load_blocked_words())
    }
    return (None, asked) if asked else (card, {})


def as_typed(card: IdeaCard) -> dict[str, str]:
    """A saved card, the way the form holds it."""
    return {
        "name": card.name,
        "what_it_is": card.what_it_is,
        "price": card.price,
        "target": card.target,
        "city": card.location.city,
        "state": card.location.state,
        "zone": card.location.zone,
        "channel": card.channel,
        "language": card.language,
        "want_to_learn": "\n".join(card.want_to_learn),
    }


def too_long(given: Mapping[str, str], longest: Mapping[str, int]) -> dict[str, str]:
    return {
        name: f"Please keep this under {longest[name]} letters. It has {len(text)}."
        for name, text in given.items()
        if len(text) > longest[name]
    }


def one_line(text: Any) -> str:
    """A line break inside a field could look like a second field to the model."""
    return " ".join(str(text or "").split())


def lines_of(text: Any) -> list[str]:
    return [line for raw in str(text or "").splitlines() if (line := one_line(raw))]
