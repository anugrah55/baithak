"""The exact requests sent to Sarvam and how its answers are read. Nothing leaves the machine."""

import asyncio
from decimal import Decimal

import httpx
import pytest
from pydantic import SecretStr

from baithak.errors import ProviderError
from baithak.llm.client import LLMClient
from baithak.llm.cost import Meter
from baithak.llm.sarvam import SarvamProvider, fetch_prices, price_changes, request_body
from baithak.llm.store import CallLog
from baithak.llm.throttle import Throttle
from baithak.llm.types import Message, Usage
from tests.helpers import Answer, FakeTime, a_request

KEY = "key-that-must-never-show"


def a_body(content='{"word": "theek"}', finish_reason="stop", **changes):
    body = {
        "id": "req-1",
        "choices": [
            {"finish_reason": finish_reason, "message": {"role": "assistant", "content": content}}
        ],
        "usage": {"prompt_tokens": 120, "completion_tokens": 30, "total_tokens": 150},
    }
    return {**body, **changes}


def provider(handler):
    return SarvamProvider(
        SecretStr(KEY), "https://api.sarvam.ai/v2", 5, transport=httpx.MockTransport(handler)
    )


def send(handler, request=None):
    async def go():
        sarvam = provider(handler)
        try:
            return await sarvam.send(request or a_request())
        finally:
            await sarvam.close()

    return asyncio.run(go())


def test_the_request_goes_to_v2_with_the_key_in_its_header():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=a_body())

    send(handler)
    [request] = seen
    assert str(request.url) == "https://api.sarvam.ai/v2/chat/completions"
    assert request.headers["api-subscription-key"] == KEY
    assert KEY not in request.content.decode()


def test_reasoning_is_turned_off_explicitly_because_it_is_on_by_default():
    assert request_body(a_request(reasoning="disabled"))["reasoning_effort"] == "none"


def test_other_reasoning_settings():
    assert request_body(a_request(reasoning="low"))["reasoning_effort"] == "low"
    assert "reasoning_effort" not in request_body(a_request(reasoning="not_supported"))


def test_limits_and_a_strict_schema_are_always_sent():
    body = request_body(a_request(max_tokens=321))
    assert body["max_tokens"] == 321
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["response_format"]["json_schema"]["name"] == "Answer"
    assert not {"seed", "n", "stream"} & set(body)


@pytest.mark.parametrize(
    ("details", "cached", "reasoning"),
    [
        ({}, None, None),
        ({"prompt_tokens_details": None, "completion_tokens_details": None}, None, None),
        (
            {
                "prompt_tokens_details": {"cached_tokens": 96},
                "completion_tokens_details": {"reasoning_tokens": 0},
            },
            96,
            0,
        ),
    ],
)
def test_token_counts_keep_unknown_apart_from_zero(details, cached, reasoning):
    usage = {"prompt_tokens": 120, "completion_tokens": 30, **details}
    reply = send(lambda request: httpx.Response(200, json=a_body(usage=usage)))
    assert reply.usage == Usage(
        input_tokens=120, cached_tokens=cached, output_tokens=30, reasoning_tokens=reasoning
    )


def test_a_reply_without_token_counts_is_still_read():
    reply = send(lambda request: httpx.Response(200, json=a_body(usage=None)))
    assert reply.text
    assert reply.usage is None


def test_a_reply_spent_entirely_on_reasoning_is_seen_as_cut_off():
    choice = {
        "finish_reason": "length",
        "message": {"role": "assistant", "content": None, "reasoning_content": "soch raha hoon"},
    }
    reply = send(lambda request: httpx.Response(200, json=a_body(choices=[choice])))
    assert (reply.text, reply.finish_reason, reply.has_reasoning_text) == ("", "length", True)


@pytest.mark.parametrize(
    ("status", "code", "retryable"),
    [
        (429, "rate_limit_exceeded_error", True),
        (429, "seat_budget_exhausted_error", False),
        (500, "internal_server_error", True),
        (502, "model_call_failed", True),
        (503, "model_overloaded", True),
        (400, "invalid_request_error", False),
        (402, "insufficient_quota_error", False),
        (403, "invalid_api_key_error", False),
        (404, "not_found_error", False),
    ],
)
def test_which_errors_are_worth_another_try(status, code, retryable):
    error_body = {"error": {"message": "nope", "code": code}}
    with pytest.raises(ProviderError) as caught:
        send(lambda request: httpx.Response(status, json=error_body))
    error = caught.value
    assert (error.status, error.code, error.retryable) == (status, code, retryable)
    assert not error.maybe_billed


def test_common_errors_say_what_to_do():
    for status, advice in [(402, "Add credit"), (403, "SARVAM_API_KEY")]:
        with pytest.raises(ProviderError, match=advice):
            send(lambda request, status=status: httpx.Response(status, json={}))


def test_the_requested_wait_is_read():
    with pytest.raises(ProviderError) as caught:
        send(lambda request: httpx.Response(429, headers={"Retry-After": "7"}, text="busy"))
    assert caught.value.retry_after == 7


@pytest.mark.parametrize(
    ("failure", "maybe_billed"),
    [
        (httpx.ConnectError("x"), False),
        (httpx.ConnectTimeout("x"), False),
        (httpx.ReadTimeout("x"), True),
        (httpx.RemoteProtocolError("x"), True),
    ],
)
def test_a_lost_connection_may_still_have_been_charged(failure, maybe_billed):
    def handler(request):
        raise failure

    with pytest.raises(ProviderError) as caught:
        send(handler)
    assert (caught.value.retryable, caught.value.maybe_billed) == (True, maybe_billed)


@pytest.mark.parametrize("body", ["not json", "[]", '{"choices": []}', '{"choices": [{}]}'])
def test_an_unreadable_reply_is_reported(body):
    with pytest.raises(ProviderError, match="cannot read") as caught:
        send(lambda request: httpx.Response(200, text=body))
    assert caught.value.maybe_billed


def test_the_key_never_reaches_an_error_or_the_log(settings, tmp_path):
    def handler(request):
        return httpx.Response(400, json={"error": {"message": f"bad call with {KEY}"}})

    async def go():
        time = FakeTime()
        client = LLMClient(
            provider(handler),
            settings.models,
            Meter(settings.prices, Decimal(1), today=min(p.valid_until for p in prices)),
            log=CallLog(tmp_path / "calls.jsonl"),
            throttle=Throttle(50, time.clock, time.sleep),
        )
        await client.ask("reaction", [Message(role="user", content="hi")], Answer)

    prices = settings.prices.models.values()
    with pytest.raises(ProviderError) as caught:
        asyncio.run(go())
    log = (tmp_path / "calls.jsonl").read_text()
    assert "[key]" in str(caught.value)
    assert "[key]" in log
    assert KEY not in str(caught.value) + repr(caught.value) + log


def live_list(**changes):
    pricing = {"input": 10.0, "cached_input": 0.25, "output": 25.0, **changes}
    by_the_page = {"id": "some-other-api", "pricing": {"per_page": 0.5}}
    return {"data": [{"id": "sarvam-105b", "pricing": pricing}, by_the_page, {"id": "unpriced"}]}


def fetch(handler):
    return asyncio.run(fetch_prices("https://api.sarvam.ai/v2", httpx.MockTransport(handler)))


def test_the_live_price_list_is_read_without_a_key(settings):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=live_list())

    live = fetch(handler)
    assert list(live) == ["sarvam-105b"]
    assert price_changes(settings.prices, live) == []
    assert str(seen[0].url) == "https://api.sarvam.ai/v2/models"
    assert "api-subscription-key" not in seen[0].headers


def test_a_changed_price_is_spelled_out(settings):
    live = fetch(lambda request: httpx.Response(200, json=live_list(output=40.0)))
    [change] = price_changes(settings.prices, live)
    assert "sarvam-105b output" in change
    assert "₹25 in the file" in change
    assert "₹40" in change


@pytest.mark.parametrize("answer", ["not json", "[]", '{"data": [1]}'])
def test_an_unreadable_price_list_is_treated_as_missing(answer):
    assert fetch(lambda request: httpx.Response(200, text=answer)) == {}


def test_an_unreachable_price_list_is_treated_as_missing():
    def handler(request):
        raise httpx.ConnectError("x")

    assert fetch(handler) == {}
