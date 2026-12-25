import socket
from decimal import Decimal
from pathlib import Path

import pytest

from baithak.check import STEPS
from baithak.config import load_config, load_key
from baithak.errors import ConfigError, MissingKey
from tests.helpers import CHAT


def edit(path, old, new):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def test_the_real_settings_are_complete():
    """Loading them checks prices, dates and limits. No values here, since those may change."""
    real = load_config(Path(__file__).resolve().parents[1])
    assert {step.job for step in STEPS} <= set(real.models.jobs)


def test_prices_are_exact_decimals(settings):
    price = settings.prices.models[CHAT]
    assert (price.input, price.cached_input, price.output) == (
        Decimal("10"),
        Decimal("0.25"),
        Decimal("25"),
    )


@pytest.mark.parametrize(
    ("file", "old", "new", "complaint"),
    [
        ("models.yaml", "temperature: 0.3", "temprature: 0.3", "temprature"),
        ("models.yaml", "max_tokens: 4096", "max_tokens: 9000", "more than the plan's 4096"),
        (
            "models.yaml",
            "model: test-chat",
            "model: unknown",
            "prices.yaml has no such model",
        ),
        ("prices.yaml", "input: 10", "input: -10", "greater than or equal to 0"),
        ("prices.yaml", "models:", "models: [", "not valid YAML"),
    ],
)
def test_a_mistake_in_the_settings_is_reported(project, file, old, new, complaint):
    edit(project / "config" / file, old, new)
    with pytest.raises(ConfigError, match=complaint):
        load_config()


def test_a_missing_settings_file_is_reported(project):
    (project / "config" / "prices.yaml").unlink()
    with pytest.raises(ConfigError, match="is missing"):
        load_config()


def test_the_key_comes_from_the_env_file(project):
    (project / ".env").write_text('SARVAM_API_KEY="from-the-file"\n')
    assert load_key("SARVAM_API_KEY").get_secret_value() == "from-the-file"


def test_the_env_file_wins_over_the_shell(project, monkeypatch):
    monkeypatch.setenv("SARVAM_API_KEY", "from-the-shell")
    (project / ".env").write_text("SARVAM_API_KEY=from-the-file\n")
    assert load_key("SARVAM_API_KEY").get_secret_value() == "from-the-file"


@pytest.mark.parametrize(
    "contents",
    [None, "", "SARVAM_API_KEY=\n", "SARVAM_API_KEY\n", "SARVAM_API_KEY=${SARVAM_API_KEY}\n"],
)
def test_a_key_in_the_shell_is_never_used(project, monkeypatch, contents):
    monkeypatch.setenv("SARVAM_API_KEY", "from-the-shell")
    if contents is not None:
        (project / ".env").write_text(contents)
    with pytest.raises(MissingKey) as error:
        load_key("SARVAM_API_KEY")
    assert "from-the-shell" not in str(error.value)


def test_a_key_does_not_show_up_when_printed(project):
    (project / ".env").write_text("SARVAM_API_KEY=very-secret\n")
    key = load_key("SARVAM_API_KEY")
    assert "very-secret" not in f"{key} {key!r}"


def test_the_network_really_is_blocked():
    with pytest.raises(AssertionError, match="network"):
        socket.create_connection(("api.sarvam.ai", 443), timeout=1)
