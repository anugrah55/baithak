"""A stand-in for a real model, for tests and for working without a key."""

import asyncio
import json
from collections.abc import Callable
from typing import Any

from baithak.llm.types import CallRequest, ProviderReply, Usage

Script = Callable[[CallRequest], ProviderReply | Exception]


def filler(schema: dict[str, Any]) -> Any:
    """The simplest value that fits a schema. Text is marked FAKE so nobody mistakes it."""
    if "enum" in schema:
        return schema["enum"][0]
    if "anyOf" in schema:
        return filler(schema["anyOf"][0])
    match schema.get("type"):
        case "object":
            return {name: filler(child) for name, child in schema["properties"].items()}
        case "array":
            return [filler(schema["items"])]
        case "string":
            return "FAKE"
        case "integer" | "number":
            return 0
        case "boolean":
            return False
    return None


def fake_reply(text: str, *, finish_reason: str = "stop", usage: Usage | None = None):
    return ProviderReply(
        text=text,
        finish_reason=finish_reason,
        usage=usage
        or Usage(input_tokens=100, cached_tokens=0, output_tokens=50, reasoning_tokens=0),
    )


class FakeProvider:
    """Answers from a script, or with filler that fits the requested schema.

    Each answer takes a few turns of the event loop. More turns means more calls in flight at once.
    """

    def __init__(self, script: Script | None = None, turns: int = 1) -> None:
        self.script = script
        self.turns = turns
        self.requests: list[CallRequest] = []

    async def send(self, request: CallRequest) -> ProviderReply:
        self.requests.append(request)
        for _ in range(self.turns):
            await asyncio.sleep(0)
        if self.script is None:
            return fake_reply(json.dumps(filler(request.reply_schema)))
        answer = self.script(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def close(self) -> None:
        return None
