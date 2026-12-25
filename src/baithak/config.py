"""Loads settings from config/ and the API key from the project's .env file."""

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal, TypeVar

import yaml
from dotenv import dotenv_values
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    ValidationError,
    model_validator,
)

from baithak.errors import ConfigError, MissingKey

ROOT = Path(__file__).resolve().parents[2]

# Text that has something in it.
Written = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

Reasoning = Literal["not_supported", "disabled", "low", "medium", "high"]


class Strict(BaseModel):
    """Unknown fields are errors, so a typo in a settings file cannot go unnoticed."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class Job(Strict):
    model: str
    reasoning: Reasoning
    temperature: float = Field(ge=0, le=2)
    max_tokens: int = Field(gt=0)


class Limits(Strict):
    requests_per_minute: int = Field(gt=0)
    max_output_tokens: int = Field(gt=0)
    timeout_seconds: float = Field(gt=0)
    max_attempts: int = Field(gt=0)


class Models(Strict):
    provider: Literal["sarvam"]
    base_url: str
    limits: Limits
    jobs: dict[str, Job]

    @model_validator(mode="after")
    def _within_the_plan(self) -> "Models":
        for name, job in self.jobs.items():
            if job.max_tokens > self.limits.max_output_tokens:
                raise ValueError(
                    f"job {name!r} asks for {job.max_tokens} tokens, "
                    f"more than the plan's {self.limits.max_output_tokens}"
                )
        return self


class ModelPrice(Strict):
    """Rupees per 1 million tokens, before GST."""

    input: Decimal = Field(ge=0)
    cached_input: Decimal = Field(ge=0)
    output: Decimal = Field(ge=0)
    valid_until: date


class Prices(Strict):
    gst_percent: Decimal = Field(ge=0)
    chars_per_token: float = Field(gt=0)
    models: dict[str, ModelPrice]


class Config(Strict):
    models: Models
    prices: Prices

    @model_validator(mode="after")
    def _every_model_has_a_price(self) -> "Config":
        for name, job in self.models.jobs.items():
            if job.model not in self.prices.models:
                raise ValueError(
                    f"job {name!r} uses {job.model}, but prices.yaml has no such model"
                )
        return self


S = TypeVar("S", bound=BaseModel)

# The C version reads the word lists about ten times faster.
YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def _read_yaml(path: Path) -> Any:
    try:
        return yaml.load(path.read_text(encoding="utf-8"), Loader=YAML_LOADER)
    except FileNotFoundError:
        raise ConfigError(f"{path} is missing.") from None
    except yaml.YAMLError as error:
        raise ConfigError(f"{path} is not valid YAML: {error}") from None


def _build(shape: type[S], data: Any, source: str) -> S:
    try:
        return shape.model_validate(data)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in e['loc']) or 'file'}: {e['msg']}"
            for e in error.errors()
        )
        raise ConfigError(f"{source} has a problem. {problems}") from None


def read_settings(shape: type[S], name: str, root: Path | None = None) -> S:
    """Load one file from config/ and check it against its shape."""
    return _build(shape, _read_yaml((root or ROOT) / "config" / name), f"config/{name}")


def read_yaml_file(shape: type[S], path: Path) -> S:
    return _build(shape, _read_yaml(path), path.name)


def load_config(root: Path | None = None) -> Config:
    models = read_settings(Models, "models.yaml", root)
    prices = read_settings(Prices, "prices.yaml", root)
    return _build(Config, {"models": models, "prices": prices}, "config/")


def load_key(name: str, root: Path | None = None) -> SecretStr:
    """Read a key from the project's .env file, and from nowhere else.

    interpolate=False matters: by default python-dotenv fills in ${VAR} from the shell.
    """
    path = (root or ROOT) / ".env"
    values = dotenv_values(path, interpolate=False) if path.is_file() else {}
    key = (values.get(name) or "").strip()
    if not key:
        advice = (
            f"Open that file and add your key after {name}=."
            if path.is_file()
            else "Copy .env.example to .env and add your key there."
        )
        raise MissingKey(f"{name} is not set in {path}. {advice}")
    if "${" in key:
        raise MissingKey(
            f"{name} in {path} points to a shell variable. Put the key itself in the file."
        )
    return SecretStr(key)
