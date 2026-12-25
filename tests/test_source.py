import duckdb
import pytest

from baithak.errors import PeopleMissing
from baithak.personas import source

SOURCES = (*source.LABELS, *source.TEXTS, "cultural_background", "linguistic_background")


@pytest.fixture
def hugging_face(project, monkeypatch):
    """Two editions of a tiny dataset in a local folder, in place of the real download."""
    folder = project / "remote"
    folder.mkdir()
    monkeypatch.setattr(source, "REMOTE", str(folder))

    def publish(split, ids):
        columns = ", ".join(
            f"{'20' if name == 'age' else repr(f'FAKE {name}')} AS {name}" for name in SOURCES
        )
        rows = " UNION ALL ".join(f"SELECT '{one}' AS uuid, {columns}" for one in ids)
        with duckdb.connect() as db:
            db.execute(f"COPY ({rows}) TO '{folder}/{split}-00000.parquet' (FORMAT parquet)")

    publish("en_IN", ["b", "a"])
    publish("hi_Latn_IN", ["a", "b"])
    return publish


def columns_of(path):
    with duckdb.connect() as db:
        return [row[0] for row in db.execute(f"DESCRIBE SELECT * FROM '{path}'").fetchall()]


def test_only_the_columns_we_use_are_kept(hugging_face):
    source.download("hinglish")
    assert columns_of(source.labels_file()) == ["uuid", *source.LABELS]
    assert columns_of(source.text_file("hinglish")) == ["uuid", "persona", "professional_persona"]
    assert source.missing_mb("hinglish") == 0


def test_a_second_language_does_not_fetch_the_labels_again(hugging_face):
    source.download("hinglish")
    before = source.labels_file().stat().st_mtime_ns
    source.download("english")
    assert source.labels_file().stat().st_mtime_ns == before


def test_parts_that_do_not_match_are_refused(hugging_face):
    hugging_face("hi_Latn_IN", ["a", "c"])
    with pytest.raises(PeopleMissing, match="1 of 2 people"):
        source.download("hinglish")


def test_a_broken_download_is_not_mistaken_for_a_finished_one(hugging_face, project):
    (project / "remote" / "hi_Latn_IN-00000.parquet").write_text("half a file")
    with pytest.raises(duckdb.Error):
        source.download("hinglish")
    assert source.missing_mb("hinglish") == source.DOWNLOAD_MB["hinglish"]
