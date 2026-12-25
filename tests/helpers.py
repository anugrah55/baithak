"""Small builders shared by the tests."""

import asyncio
from decimal import Decimal

from pydantic import BaseModel

from baithak.config import Config
from baithak.llm.client import LLMClient
from baithak.llm.cost import Meter
from baithak.llm.fake import FakeProvider
from baithak.llm.throttle import Throttle
from baithak.llm.types import CallRequest, Message, Usage

# The two models in tests/config/.
CHAT = "test-chat"
THINKER = "test-thinker"


class Answer(BaseModel):
    word: str


def a_request(text="hello", **changes) -> CallRequest:
    values = {
        "job": "reaction",
        "model": CHAT,
        "messages": (Message(role="user", content=text),),
        "max_tokens": 100,
        "temperature": 0.6,
        "reasoning": "disabled",
        "reply_schema": Answer.model_json_schema(),
        "reply_name": "Answer",
    }
    return CallRequest(**{**values, **changes})


def some_usage(fresh=1000, cached=None, output=200, reasoning=None) -> Usage:
    return Usage(
        input_tokens=fresh + (cached or 0),
        cached_tokens=cached,
        output_tokens=output,
        reasoning_tokens=reasoning,
    )


def a_client(settings: Config, script=None, *, cap=100, **options) -> LLMClient:
    """A client on the fake provider, with no waiting between calls."""
    return LLMClient(
        FakeProvider(script, turns=3),
        settings.models,
        Meter(settings.prices, Decimal(cap)),
        throttle=Throttle(per_minute=1_000_000),
        **options,
    )


class FakeTime:
    """A clock that moves only when somebody sleeps, so waiting tests finish at once."""

    def __init__(self) -> None:
        self.now = 0.0

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
        await asyncio.sleep(0)
