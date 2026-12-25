"""The one door to every model. It handles pacing, retries, costs, saved replies and checking."""

import asyncio
import random
import time
from collections.abc import Callable, Sequence
from decimal import Decimal
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ValidationError

from baithak.config import Models
from baithak.errors import ProviderError
from baithak.llm.cost import Meter
from baithak.llm.schema import strict_schema
from baithak.llm.store import CallLog, ReplyCache
from baithak.llm.throttle import Throttle
from baithak.llm.types import CallRequest, Message, Provider, ProviderReply, Usage

T = TypeVar("T", bound=BaseModel)

Problem = Literal["cut_off", "filtered", "empty", "not_json", "wrong_shape"]

LONGEST_WAIT = 60.0


class Reply(BaseModel, Generic[T]):
    """A checked answer. When value is None, problem says why, and rupees was still spent."""

    value: T | None
    problem: Problem | None
    text: str
    usage: Usage | None
    rupees: Decimal
    from_cache: bool = False
    tries: int = 1
    has_reasoning_text: bool = False


def read_reply(
    raw: ProviderReply, reply_type: type[T]
) -> tuple[T | None, Problem | None, str | None]:
    """The checked answer, or what is wrong with it: a short label, and words for the model."""
    if raw.finish_reason == "length":
        return None, "cut_off", None
    if raw.finish_reason == "content_filter":
        return None, "filtered", None
    if not raw.text.strip():
        return None, "empty", None
    try:
        return reply_type.model_validate_json(raw.text), None, None
    except ValidationError as error:
        problems = error.errors()
    broken = any(problem["type"] == "json_invalid" for problem in problems)
    why = "; ".join(
        f"{'.'.join(map(str, problem['loc'])) or 'the reply'}: "
        f"{problem['msg'].removeprefix('Value error, ')}"
        for problem in problems[:8]
    )
    return None, "not_json" if broken else "wrong_shape", why


class LLMClient:
    def __init__(
        self,
        provider: Provider,
        models: Models,
        meter: Meter,
        *,
        log: CallLog | None = None,
        cache: ReplyCache | None = None,
        throttle: Throttle | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.provider = provider
        self.models = models
        self.meter = meter
        self.log = log
        self.cache = cache
        self.throttle = throttle or Throttle(models.limits.requests_per_minute)
        self._clock = clock
        self._money_back = asyncio.Condition()

    async def ask(
        self,
        job: str,
        messages: Sequence[Message],
        reply_type: type[T],
        *,
        run_no: int = 1,
        call_no: int = 0,
    ) -> Reply[T]:
        """Ask one question and return a checked answer.

        A cut-off or malformed answer gets one more try. If that fails too, the reply comes back
        with value=None, so one bad answer cannot end a whole run.
        """
        request = self.build(job, messages, reply_type, run_no=run_no, call_no=call_no)
        saved = self.cache.get(request) if self.cache else None
        if saved is not None:
            value, problem, _ = read_reply(saved, reply_type)
            if problem is None:
                self.meter.reuse(request.model, saved.usage)
                self._record(request, saved, rupees=Decimal(0), result="ok", from_cache=True)
                return Reply(
                    value=value,
                    problem=None,
                    text=saved.text,
                    usage=saved.usage,
                    rupees=Decimal(0),
                    from_cache=True,
                )

        raw, spent = await self._send(request, reply_type)
        value, problem, why = read_reply(raw, reply_type)
        tries = 1
        if problem is not None:
            tries = 2
            again = self._second_try(request, raw, problem, why)
            raw, more = await self._send(again, reply_type)
            spent += more
            value, problem, _ = read_reply(raw, reply_type)
        if problem is None and self.cache:
            self.cache.put(request, raw)
        return Reply(
            value=value,
            problem=problem,
            text=raw.text,
            usage=raw.usage,
            rupees=spent,
            tries=tries,
            has_reasoning_text=raw.has_reasoning_text,
        )

    def build(
        self,
        job: str,
        messages: Sequence[Message],
        reply_type: type[BaseModel],
        *,
        run_no: int = 1,
        call_no: int = 0,
    ) -> CallRequest:
        settings = self.models.jobs[job]
        return CallRequest(
            job=job,
            model=settings.model,
            messages=tuple(messages),
            max_tokens=settings.max_tokens,
            temperature=settings.temperature,
            reasoning=settings.reasoning,
            reply_schema=strict_schema(reply_type),
            reply_name=reply_type.__name__,
            run_no=run_no,
            call_no=call_no,
        )

    def _second_try(
        self, request: CallRequest, raw: ProviderReply, problem: Problem, why: str | None
    ) -> CallRequest:
        """An answer that broke a rule goes back with the reason. A cut-off answer gets more room,
        unless it ended in endless blank lines.

        Those come from a model that is stuck, and more room would only cost more.
        """
        if why:
            correction = f"That reply cannot be used. {why}. Send all of it again with this fixed."
            return request.model_copy(
                update={
                    "messages": (
                        *request.messages,
                        Message(role="assistant", content=raw.text),
                        Message(role="user", content=correction),
                    )
                }
            )
        stuck = raw.text[-40:].isspace()
        if problem != "cut_off" or stuck:
            return request
        room = min(request.max_tokens * 2, self.models.limits.max_output_tokens)
        return request.model_copy(update={"max_tokens": room})

    async def _send(
        self, request: CallRequest, reply_type: type[BaseModel]
    ) -> tuple[ProviderReply, Decimal]:
        """Send one request, waiting and trying again while the service is busy."""
        spent = Decimal(0)
        for attempt in range(1, self.models.limits.max_attempts + 1):
            await self.throttle.wait()
            held = await self._hold(request)
            started = self._clock()
            try:
                raw = await self.provider.send(request)
            except ProviderError as error:
                rupees = self._after_failure(held, request, error)
                await self._tell_waiting_calls()
                spent += rupees
                self._record(
                    request, None, rupees=rupees, result="failed", error=error, started=started
                )
                if not error.retryable or attempt == self.models.limits.max_attempts:
                    raise
                self.throttle.pause(self._wait_before_retry(attempt, error))
                continue
            except BaseException:
                # Interrupted mid-call. The service may still bill it.
                rupees = self.meter.settle(held, request.model, None)
                self._record(request, None, rupees=rupees, result="interrupted", started=started)
                raise
            rupees = self.meter.settle(held, request.model, raw.usage)
            await self._tell_waiting_calls()
            _, problem, why = read_reply(raw, reply_type)
            self._record(
                request, raw, rupees=rupees, result=problem or "ok", why=why, started=started
            )
            return raw, spent + rupees
        raise AssertionError("unreachable: the last attempt returns or raises")

    async def _hold(self, request: CallRequest) -> Decimal:
        """Set money aside. If it does not fit, wait for calls in flight, which usually cost less
        than was set aside for them. With nothing left in flight, the meter refuses the call."""
        async with self._money_back:
            await self._money_back.wait_for(
                lambda: self.meter.fits(request) or self.meter.held == 0
            )
            return self.meter.hold(request)

    async def _tell_waiting_calls(self) -> None:
        async with self._money_back:
            self._money_back.notify_all()

    def _after_failure(self, held: Decimal, request: CallRequest, error: ProviderError) -> Decimal:
        if error.maybe_billed:
            return self.meter.settle(held, request.model, None)
        self.meter.release(held)
        return Decimal(0)

    @staticmethod
    def _wait_before_retry(attempt: int, error: ProviderError) -> float:
        """1, 2, 4, 8... seconds plus a little randomness, or longer if the service asks for it."""
        backoff = 2 ** (attempt - 1) * random.uniform(1.0, 1.25)
        return min(max(backoff, error.retry_after or 0), LONGEST_WAIT)

    def _record(
        self,
        request: CallRequest,
        raw: ProviderReply | None,
        *,
        rupees: Decimal,
        result: str,
        why: str | None = None,
        started: float | None = None,
        error: ProviderError | None = None,
        from_cache: bool = False,
    ) -> None:
        if self.log is None:
            return
        entry: dict[str, Any] = {
            "job": request.job,
            "model": request.model,
            "run_no": request.run_no,
            "call_no": request.call_no,
            "result": result,
            "why": why,
            "from_cache": from_cache,
            "seconds": None if started is None else round(self._clock() - started, 3),
            "rupees_before_gst": round(float(rupees), 6),
            "settings": request.model_dump(include={"max_tokens", "temperature", "reasoning"}),
            "reply_name": request.reply_name,
            "messages": [message.model_dump() for message in request.messages],
        }
        if raw is not None:
            entry["tokens"] = raw.usage.model_dump() if raw.usage else None
            entry["has_reasoning_text"] = raw.has_reasoning_text
            entry["finish_reason"] = raw.finish_reason
            entry["request_id"] = raw.request_id
            entry["reply"] = raw.text
        if error is not None:
            entry["error"] = {"status": error.status, "code": error.code, "message": str(error)}
        self.log.write(entry)

    async def close(self) -> None:
        await self.provider.close()
