"""Small builders shared by the tests."""

from pydantic import BaseModel

from baithak.llm.types import CallRequest, Message, Usage


class Answer(BaseModel):
    word: str


def a_request(text="hello", **changes) -> CallRequest:
    values = {
        "job": "reaction",
        "model": "sarvam-105b",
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


class FakeTime:
    """A clock that moves only when somebody sleeps, so waiting tests finish at once."""

    def __init__(self) -> None:
        self.now = 0.0

    def clock(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds
