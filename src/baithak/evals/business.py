"""What an evaluation needs: an idea card, and what real people objected to.

The objections come from interviews or from public sources, such as a published study. Raw interview
notes may lie in the same folder. Baithak never opens them.
"""

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, model_validator

from baithak import config
from baithak.card import IdeaCard, load_card
from baithak.config import Strict, Written, read_yaml_file
from baithak.errors import BaithakError

CARD = "idea.yaml"
OBJECTIONS = "real_objections.yaml"
PUBLIC = "public_"  # git keeps folders in eval/ that start with this, and ignores all others

CONTACT = re.compile(r"[\w.+-]*@[\w.-]+")  # emails, UPI ids and handles
# Ten digits or more, unless a currency sign shows that it is a price range.
PHONE = re.compile(r"((?:₹|\brs\.?|\binr)\s*)?\+?\d(?:[\s().-]{0,2}\d){9,14}(?!\d)", re.IGNORECASE)


class RealObjections(Strict):
    """This file is written before anyone sees what Baithak says about the idea."""

    consent: bool | None = None  # for interviews: did people agree to this use?
    public_sources: tuple[Annotated[str, Field(pattern=r"^https://\S+$")], ...] = ()
    used_for: Literal["tuning", "final"]
    names_to_remove: tuple[Written, ...] = ()
    objections: Annotated[tuple[Written, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _says_where_they_come_from(self) -> "RealObjections":
        if (self.consent is None) == (not self.public_sources):
            raise ValueError(
                "give either consent, if these come from interviews, or public_sources, with a "
                "link to each page they come from"
            )
        return self


class Business(Strict):
    folder: Path
    card: IdeaCard
    used_for: Literal["tuning", "final"]
    real: tuple[str, ...]  # personal details are already out
    public_sources: tuple[str, ...] = ()  # none if these come from interviews

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def results(self) -> Path:
        """Everything Baithak writes goes here, so deleting the business deletes all of it."""
        return self.folder / "results"


def business_folder(path: Path) -> Path:
    """Only folders directly inside eval/ are allowed, because git ignores the private ones."""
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
    if said.consent is False:
        raise BaithakError(
            f"{OBJECTIONS} says consent: no. Baithak uses what people said only if they agreed to "
            f"it, and to an AI service reading it without their names."
        )
    if said.public_sources and not folder.name.startswith(PUBLIC):
        raise BaithakError(
            f"These objections come from public sources, so rename the folder to "
            f"{PUBLIC}{folder.name}. Git keeps such folders and ignores all others in eval/."
        )
    if folder.name.startswith(PUBLIC) and not said.public_sources:
        raise BaithakError(
            f"{folder.name} would end up in git, because its name starts with {PUBLIC}. Interview "
            f"material has to stay out of git, so give the folder another name."
        )
    return Business(
        folder=folder,
        card=load_card(folder / CARD),
        used_for=said.used_for,
        real=tuple(
            without_personal_details(text, said.names_to_remove) for text in said.objections
        ),
        public_sources=said.public_sources,
    )


def without_personal_details(text: str, names: Sequence[str]) -> str:
    text = CONTACT.sub("[contact]", text)
    text = PHONE.sub(lambda found: found[0] if found[1] else "[phone]", text)
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "[name]", text, flags=re.IGNORECASE)
    return " ".join(text.split())
