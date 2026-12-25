"""Asks every simulated person, each on their own. Nobody sees anyone else's answer."""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine, Sequence
from typing import Any, TypeVar

from baithak.config import Strict
from baithak.errors import ProviderError
from baithak.llm.client import LLMClient
from baithak.simulate.prompts import Language, reaction_messages
from baithak.simulate.schema import Reaction

T = TypeVar("T")

# Out of credit, bad key, cannot reach the service: every other call would fail the same way.
STOP_AT_ONCE = {401, 402, 403, None}


class Voice(Strict):
    """Someone who can answer. The version without personas uses the same words for everybody."""

    number: int
    in_target: bool
    described_as: str
    call_no: int = 0


class Answer(Strict):
    """What one voice said, or why there is nothing to count."""

    person: int
    in_target: bool
    model: str
    reaction: Reaction | None
    problem: str | None = None


async def ask_everyone(
    client: LLMClient,
    pitch: str,
    voices: Sequence[Voice],
    language: Language,
    *,
    run_no: int = 1,
    on_answer: Callable[[], None] = lambda: None,
) -> list[Answer]:
    async def ask(voice: Voice) -> Answer:
        answer = await _ask_one(client, pitch, voice, language, run_no)
        on_answer()
        return answer

    return await all_or_stop([ask(voice) for voice in voices])


async def _ask_one(
    client: LLMClient, pitch: str, voice: Voice, language: Language, run_no: int
) -> Answer:
    messages = reaction_messages(pitch, voice.described_as, language)
    problem = None
    for job in ("reaction", "reaction_backup"):
        model = client.models.jobs[job].model
        try:
            reply = await client.ask(job, messages, Reaction, run_no=run_no, call_no=voice.call_no)
        except ProviderError as error:
            if error.status in STOP_AT_ONCE:
                raise
            problem = str(error)
            continue
        if reply.value is not None:
            return Answer(
                person=voice.number, in_target=voice.in_target, model=model, reaction=reply.value
            )
        problem = reply.problem
    return Answer(
        person=voice.number, in_target=voice.in_target, model=model, reaction=None, problem=problem
    )


async def all_or_stop(calls: Sequence[Coroutine[Any, Any, T]]) -> list[T]:
    """Run calls together. If one of them raises, stop the rest instead of leaving them running."""
    tasks: list[Awaitable[T]] = [asyncio.create_task(call) for call in calls]
    try:
        return list(await asyncio.gather(*tasks))
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
