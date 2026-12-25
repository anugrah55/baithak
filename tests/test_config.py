import socket
from decimal import Decimal

import pytest

from baithak.config import load_config, load_key
from baithak.errors import ConfigError, MissingKey


def edit(path, old, new):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def test_the_shipped_settings_load(settings):
    assert settings.models.base_url.endswith("/v2")
    assert settings.models.limits.requests_per_minute == 50
    assert settings.models.jobs["reaction"].model == "sarvam-105b-conversations"


def test_prices_are_exact_decimals(settings):
    price = settings.prices.models["sarvam-105b"]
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
            "model: sarvam-105b-conversations",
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
