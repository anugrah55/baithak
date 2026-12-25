import shutil
import socket
from pathlib import Path

import pytest

from baithak import config

TEST_SETTINGS = Path(__file__).resolve().parent / "config"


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
    """A throwaway project folder, so no test can read the real .env or write to runs/."""
    shutil.copytree(TEST_SETTINGS, tmp_path / "config")
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    return tmp_path


@pytest.fixture
def settings(project):
    return config.load_config()
