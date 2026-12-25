"""Downloads NVIDIA's Nemotron-Personas-India once and keeps the few columns we use on disk.

Dataset: https://huggingface.co/datasets/nvidia/Nemotron-Personas-India (synthetic, CC BY 4.0)
"""

from pathlib import Path

import duckdb

from baithak import config
from baithak.errors import PeopleMissing
from baithak.simulate.prompts import Language

DATASET = "nvidia/Nemotron-Personas-India"
REVISION = (
    "adefeefcc0fc3f85726d20bed0e4ed8d66372a54"  # pinned, so the same seed picks the same people
)

SPLITS: dict[Language, str] = {"hinglish": "hi_Latn_IN", "hindi": "hi_Deva_IN", "english": "en_IN"}
DOWNLOAD_MB: dict[Language, int] = {"hinglish": 360, "hindi": 560, "english": 310}
LABELS_MB = 45

# Labels are always read in English, so one set of filters works for every language.
# cultural_background and linguistic_background are left out: the first states religion outright.
LABELS = (
    "sex",
    "age",
    "marital_status",
    "education_level",
    "occupation",
    "first_language",
    "second_language",
    "third_language",
    "zone",
    "state",
    "district",
)
TEXTS = ("persona", "professional_persona")


def folder() -> Path:
    return config.ROOT / "data" / "people"


def labels_file() -> Path:
    return folder() / "labels.parquet"


def text_file(language: Language) -> Path:
    return folder() / f"text-{language}.parquet"


def missing_mb(language: Language) -> int:
    """How much still has to be downloaded for this language."""
    labels = 0 if labels_file().exists() else LABELS_MB
    return labels + (0 if text_file(language).exists() else DOWNLOAD_MB[language])


def download(language: Language) -> None:
    folder().mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as db:
        if not labels_file().exists():
            _fetch(db, SPLITS["english"], LABELS, labels_file())
        if not text_file(language).exists():
            _fetch(db, SPLITS[language], TEXTS, text_file(language))
        _check(db, language)


def _fetch(
    db: duckdb.DuckDBPyConnection, split: str, columns: tuple[str, ...], target: Path
) -> None:
    source = f"hf://datasets/{DATASET}@{REVISION}/data/{split}-*.parquet"
    # Written under another name first, so a broken download is never mistaken for a finished one.
    part = target.with_suffix(".part")
    db.execute(
        f"COPY (SELECT uuid, {', '.join(columns)} FROM '{source}' ORDER BY uuid) "
        f"TO '{part}' (FORMAT parquet, COMPRESSION zstd)"
    )
    part.replace(target)


def _check(db: duckdb.DuckDBPyConnection, language: Language) -> None:
    """The labels come from the English edition, so every person must exist in both files."""
    people, matched = db.execute(
        f"SELECT count(*), count(t.uuid) FROM '{labels_file()}' l "
        f"LEFT JOIN '{text_file(language)}' t USING (uuid)"
    ).fetchone()
    if people == 0 or people != matched:
        raise PeopleMissing(
            f"The two parts of the download do not match ({matched:,} of {people:,} people). "
            f"Delete {folder()} and download again."
        )
