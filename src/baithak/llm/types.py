"""The shapes that pass between the client and a model provider."""

from typing import Any, Literal, Protocol

from baithak.config import Reasoning, Strict


class Message(Strict):
    role: Literal["system", "user", "assistant"]
    content: str


class CallRequest(Strict):
    """One call to a model, with every setting that can change the answer.

    run_no and call_no do not reach the model. They keep saved replies apart: a new run_no asks for
    a fresh sample, and call_no separates calls whose prompts are identical.
    """

    job: str
    model: str
    messages: tuple[Message, ...]
    max_tokens: int
    temperature: float
    reasoning: Reasoning
    reply_schema: dict[str, Any]
    reply_name: str
    run_no: int = 1
    call_no: int = 0


class Usage(Strict):
    """Token counts as the provider reported them. None means it did not say."""

    input_tokens: int
    cached_tokens: int | None = None
    output_tokens: int
    reasoning_tokens: int | None = None


class ProviderReply(Strict):
    text: str
    finish_reason: str
    usage: Usage | None
    request_id: str | None = None
    has_reasoning_text: bool = False


class Provider(Protocol):
    """A model service. It sends one request once; retries and costs are the client's job."""

    async def send(self, request: CallRequest) -> ProviderReply: ...

    async def close(self) -> None: ...
