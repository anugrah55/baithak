import shutil
import socket
from pathlib import Path

import pytest

from baithak import config
from tests.crowd import make_people

TESTS = Path(__file__).resolve().parent


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any attempt to open a connection fails the test."""

    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture(autouse=True)
def project(tmp_path, monkeypatch) -> Path:
    """A throwaway project folder, so no test can read the real .env or write to runs/.

    Word lists and tables are the shipped ones. Models and prices are the tests' own, so changing a
    price cannot break a test.
    """
    shutil.copytree(TESTS.parent / "config", tmp_path / "config")
    shutil.copytree(TESTS / "config", tmp_path / "config", dirs_exist_ok=True)
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    return tmp_path


@pytest.fixture
def settings(project):
    return config.load_config()


@pytest.fixture(scope="session")
def made_up_people(tmp_path_factory) -> Path:
    folder = tmp_path_factory.mktemp("people")
    make_people(folder / "labels.parquet", folder / "text-hinglish.parquet")
    return folder


@pytest.fixture
def people_on_disk(project, made_up_people) -> Path:
    """A small made-up people dataset, as `baithak people` would leave it."""
    return Path(shutil.copytree(made_up_people, project / "data" / "people"))
