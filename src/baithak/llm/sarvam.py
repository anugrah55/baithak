"""Sarvam's chat API. Reference: https://docs.sarvam.ai/api-reference/chat/chat-completions-v2"""

from decimal import Decimal
from typing import Any

import httpx
from pydantic import SecretStr, ValidationError

from baithak.config import Prices, Strict
from baithak.errors import ProviderError
from baithak.llm.types import CallRequest, ProviderReply, Usage

BUSY = {429, 500, 502, 503}

PLAIN_WORDS = {
    402: "Your Sarvam credit has run out. Add credit in the Sarvam dashboard, then run this again.",
    403: "Sarvam did not accept the API key. Check SARVAM_API_KEY in the .env file.",
}


class SarvamProvider:
    def __init__(
        self,
        key: SecretStr,
        base_url: str,
        timeout_seconds: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._key = key
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"api-subscription-key": key.get_secret_value()},
            timeout=httpx.Timeout(timeout_seconds, connect=10),
            transport=transport,
        )

    async def send(self, request: CallRequest) -> ProviderReply:
        try:
            response = await self._http.post("/chat/completions", json=request_body(request))
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise ProviderError("Could not reach Sarvam.", retryable=True) from None
        except httpx.TransportError as error:
            # The request may have arrived, so Sarvam may charge for an answer we never saw.
            raise ProviderError(
                f"Lost the connection to Sarvam ({type(error).__name__}).",
                retryable=True,
                maybe_billed=True,
            ) from None
        if response.status_code != 200:
            raise self._explain(response)
        return self._read(response)

    def _read(self, response: httpx.Response) -> ProviderReply:
        try:
            data = response.json()
            choice = data["choices"][0]
            message = choice["message"]
            return ProviderReply(
                text=message.get("content") or "",
                finish_reason=choice["finish_reason"],
                usage=read_usage(data.get("usage")),
                request_id=data.get("id"),
                has_reasoning_text=bool(message.get("reasoning_content")),
            )
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise ProviderError(
                f"Sarvam sent a reply this version cannot read ({type(error).__name__}).",
                status=200,
                maybe_billed=True,
            ) from None

    def _explain(self, response: httpx.Response) -> ProviderError:
        status = response.status_code
        try:
            details = response.json().get("error") or {}
        except (ValueError, AttributeError):
            details = {}
        code = details.get("code")
        said = str(details.get("message") or "").replace(self._key.get_secret_value(), "[key]")
        retryable = status in BUSY and code != "seat_budget_exhausted_error"
        message = PLAIN_WORDS.get(status) or f"Sarvam returned an error ({status}). {said}".strip()
        return ProviderError(
            message,
            status=status,
            code=code,
            retryable=retryable,
            retry_after=_seconds(response.headers.get("retry-after")),
        )

    async def close(self) -> None:
        await self._http.aclose()


def request_body(request: CallRequest) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": request.model,
        "messages": [message.model_dump() for message in request.messages],
        "max_tokens": request.max_tokens,
        "temperature": request.temperature,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": request.reply_name,
                "strict": True,
                "schema": request.reply_schema,
            },
        },
    }
    if request.reasoning == "disabled":
        # Reasoning is on unless told otherwise, and Sarvam's own sources disagree on how: its live
        # model list says "none", its model page says null. `baithak check` shows if this worked.
        body["reasoning_effort"] = "none"
    elif request.reasoning != "not_supported":
        body["reasoning_effort"] = request.reasoning
    return body


def read_usage(usage: dict[str, Any] | None) -> Usage | None:
    if not usage:
        return None
    # The details are null when nothing was cached, which is not the same as reporting zero.
    return Usage(
        input_tokens=usage["prompt_tokens"],
        cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
        output_tokens=usage["completion_tokens"],
        reasoning_tokens=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
    )


class LivePrice(Strict):
    """Rupees per 1 million tokens, before GST, as Sarvam lists them today."""

    input: Decimal
    cached_input: Decimal
    output: Decimal


async def fetch_prices(
    base_url: str, transport: httpx.AsyncBaseTransport | None = None
) -> dict[str, LivePrice]:
    """Sarvam's public price list. It needs no key, so none is sent. Empty if it cannot be read."""
    try:
        async with httpx.AsyncClient(timeout=15, transport=transport) as http:
            response = await http.get(f"{base_url}/models")
        return {
            model["id"]: LivePrice(
                **{name: model["pricing"][name] for name in LivePrice.model_fields}
            )
            for model in response.json()["data"]
            if set(LivePrice.model_fields) <= set(model.get("pricing") or {})
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, ValidationError):
        return {}


def price_changes(prices: Prices, live: dict[str, LivePrice]) -> list[str]:
    """Where our price file differs from the live list."""
    return [
        f"{model} {name}: ₹{getattr(ours, name)} in the file, ₹{getattr(live[model], name)} now"
        for model, ours in prices.models.items()
        if model in live
        for name in LivePrice.model_fields
        if getattr(ours, name) != getattr(live[model], name)
    ]


def _seconds(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None
