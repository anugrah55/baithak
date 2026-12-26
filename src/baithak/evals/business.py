"""What the owner brings to an evaluation: an idea card, and what real people objected to.

Raw interview notes may lie in the same folder. Baithak never opens them.
"""

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from baithak import config
from baithak.card import IdeaCard, load_card
from baithak.config import Strict, Written, read_yaml_file
from baithak.errors import BaithakError

CARD = "idea.yaml"
OBJECTIONS = "real_objections.yaml"

CONTACT = re.compile(r"[\w.+-]*@[\w.-]+")  # emails, UPI ids and handles
# Ten digits or more, unless a currency sign shows that it is a price range.
PHONE = re.compile(r"((?:₹|\brs\.?|\binr)\s*)?\+?\d(?:[\s().-]{0,2}\d){9,14}(?!\d)", re.IGNORECASE)


class RealObjections(Strict):
    """The owner writes this file before seeing anything Baithak says about the idea."""

    consent: bool
    used_for: Literal["tuning", "final"]
    names_to_remove: tuple[Written, ...] = ()
    objections: Annotated[tuple[Written, ...], Field(min_length=1)]


class Business(Strict):
    folder: Path
    card: IdeaCard
    used_for: Literal["tuning", "final"]
    real: tuple[str, ...]  # personal details are already out

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def results(self) -> Path:
        """Everything Baithak writes goes here, so deleting the business deletes all of it."""
        return self.folder / "results"


def business_folder(path: Path) -> Path:
    """Only folders directly inside eval/ are allowed, because git ignores what is in there."""
    folder = path.resolve()
    if folder.parent != (config.ROOT / "eval").resolve():
        raise BaithakError(
            f"{path} is not a folder in {config.ROOT / 'eval'}. Interview material has to stay "
            f"in there, because git ignores it and `baithak forget` can delete it."
        )
    if not folder.is_dir():
        raise BaithakError(f"{path} does not exist.")
    return folder


def load_business(path: Path) -> Business:
    folder = business_folder(path)
    said = read_yaml_file(RealObjections, folder / OBJECTIONS)
    if not said.consent:
        raise BaithakError(
            f"{OBJECTIONS} says consent: no. Baithak uses what people said only if they agreed to "
            f"it, and to an AI service reading it without their names."
        )
    return Business(
        folder=folder,
        card=load_card(folder / CARD),
        used_for=said.used_for,
        real=tuple(
            without_personal_details(text, said.names_to_remove) for text in said.objections
        ),
    )


def without_personal_details(text: str, names: Sequence[str]) -> str:
    text = CONTACT.sub("[contact]", text)
    text = PHONE.sub(lambda found: found[0] if found[1] else "[phone]", text)
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "[name]", text, flags=re.IGNORECASE)
    return " ".join(text.split())
