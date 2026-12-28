"""The ideas a founder writes in the web app, kept as plain files.

Each idea has a folder of its own in data/ideas/, which git ignores. Everything about the idea is in
there: the card, the wording, the reports, the paid replies and the interview notes. So deleting the
folder deletes all of it.
"""

import re
import secrets
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import ValidationError

from baithak import config
from baithak.card import IdeaCard
from baithak.config import Strict, Written, read_yaml_file
from baithak.errors import BaithakError, NotThere
from baithak.prepare import Pitch, Prepared, fingerprint, load_prepared, save_prepared
from baithak.privacy import without_personal_details
from baithak.report.results import Results

CARD = "idea.yaml"
A_NAME = re.compile(r"\d{8}-\d{6}-[0-9a-f]{4}")  # also keeps ".." out of a path


class Answer(Strict):
    question: str
    said: Written


class Interview(Strict):
    """What one real person said. Names and contact details are out before this is saved."""

    id: str
    written_at: datetime  # helps to find the notes of somebody who wants them deleted
    consent: Literal[True]  # to notes on this computer, and to nothing more
    answers: tuple[Answer, ...] = ()
    put_off: tuple[Written, ...] = ()  # one line for each thing they had against the idea


@dataclass(frozen=True)
class Idea:
    folder: Path
    card: IdeaCard

    @property
    def id(self) -> str:
        return self.folder.name

    @property
    def saved_replies(self) -> Path:
        return self.folder / "saved-replies"

    @property
    def pitch(self) -> Pitch | None:
        """The offer in plain words, if it was made from the card as it is now."""
        prepared = load_prepared(self.folder / CARD, self.card)
        return prepared.pitch if prepared else None

    def save_pitch(self, pitch: Pitch) -> None:
        save_prepared(self.folder / CARD, Prepared(made_from=fingerprint(self.card), pitch=pitch))

    def new_run(self) -> Path:
        return self.folder / "runs" / f"{datetime.now():%Y%m%d-%H%M%S}"

    @property
    def runs(self) -> list[Path]:
        """Newest first."""
        return sorted((self.folder / "runs").glob("*/"), reverse=True)

    @property
    def report_folder(self) -> Path | None:
        """The newest finished run. The report file is written last, so it marks a finished one."""
        return next((run for run in self.runs if (run / "report.md").exists()), None)

    @property
    def stopped_halfway(self) -> bool:
        return bool(self.runs) and self.runs[0] != self.report_folder

    @property
    def report(self) -> Results | None:
        if self.report_folder is None:
            return None
        try:
            return Results.model_validate_json(
                (self.report_folder / "results.json").read_text("utf-8")
            )
        except (OSError, ValidationError):
            raise BaithakError(
                f"Baithak cannot read the report in {self.report_folder}. An older version may "
                f"have written it. Delete that folder, then make the report again."
            ) from None

    @property
    def has_a_current_report(self) -> bool:
        """False if the founder changed the idea or its wording after the report."""
        report = self.report
        return report is not None and (report.card, report.pitch) == (self.card, self.pitch)

    @property
    def interviews(self) -> list[Interview]:
        """Newest first."""
        files = sorted((self.folder / "interviews").glob("*.json"), reverse=True)
        return [Interview.model_validate_json(file.read_text("utf-8")) for file in files]

    def add_interview(
        self, answers: Sequence[tuple[str, str]], put_off: Sequence[str], names: Sequence[str]
    ) -> None:
        """Call this only for somebody who agreed. The names are used here and never saved."""
        heard = [(question, without_personal_details(said, names)) for question, said in answers]
        against = [without_personal_details(line, names) for line in put_off]
        interview = Interview(
            id=_new_name(),
            written_at=datetime.now().replace(microsecond=0),
            consent=True,
            answers=tuple(Answer(question=question, said=said) for question, said in heard if said),
            put_off=tuple(line for line in against if line),
        )
        file = self.folder / "interviews" / f"{interview.id}.json"
        file.parent.mkdir(exist_ok=True)
        file.write_text(interview.model_dump_json(indent=2), "utf-8")

    def delete_interview(self, name: str) -> None:
        if not A_NAME.fullmatch(name):
            raise NotThere("These notes do not exist.")
        (self.folder / "interviews" / f"{name}.json").unlink(missing_ok=True)

    def delete(self) -> None:
        shutil.rmtree(self.folder)


def all_ideas() -> list[Idea]:
    """Newest first."""
    names = sorted((path.parent.name for path in _home().glob(f"*/{CARD}")), reverse=True)
    return [find_idea(name) for name in names if A_NAME.fullmatch(name)]


def find_idea(name: str) -> Idea:
    folder = _home() / name
    if not A_NAME.fullmatch(name) or not (folder / CARD).is_file():
        raise NotThere("This idea does not exist. Maybe you deleted it.")
    return Idea(folder, read_yaml_file(IdeaCard, folder / CARD))


def new_idea(card: IdeaCard) -> Idea:
    folder = _home() / _new_name()
    folder.parent.mkdir(parents=True, exist_ok=True)
    folder.mkdir(mode=0o700)  # interview notes are nobody else's business
    return change_idea(Idea(folder, card), card)


def change_idea(idea: Idea, card: IdeaCard) -> Idea:
    saved = card.model_dump(mode="json", exclude_none=True)
    text = yaml.safe_dump(saved, sort_keys=False, allow_unicode=True, width=100)
    (idea.folder / CARD).write_text(text, "utf-8")
    return Idea(idea.folder, card)


def _home() -> Path:
    return config.ROOT / "data" / "ideas"


def _new_name() -> str:
    """The time, so names sort by age, and a few random letters, so no two are the same."""
    return f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
