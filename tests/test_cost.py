from datetime import date
from decimal import Decimal

import pytest

from baithak.errors import BudgetExceeded, PricesOutOfDate
from baithak.llm.cost import (
    Meter,
    PlannedCalls,
    add_gst,
    call_cost,
    estimate,
    show_rupees,
    worst_case_cost,
)
from baithak.llm.types import Usage
from tests.helpers import a_request, some_usage

DAY = date(2026, 12, 25)


@pytest.fixture
def price(settings):
    return settings.prices.models["sarvam-105b"]


@pytest.fixture
def meter(settings):
    return Meter(settings.prices, cap=Decimal(1), today=DAY)


@pytest.mark.parametrize(
    ("usage", "rupees"),
    [
        (Usage(input_tokens=1_000_000, output_tokens=0), "10"),
        (Usage(input_tokens=0, output_tokens=1_000_000), "25"),
        (Usage(input_tokens=1_000_000, cached_tokens=1_000_000, output_tokens=0), "0.25"),
        # 400 fresh and 1,000 cached input tokens, 300 output: 0.004 + 0.00025 + 0.0075
        (Usage(input_tokens=1_400, cached_tokens=1_000, output_tokens=300), "0.01175"),
        # reasoning is already counted in the output tokens, so it must not be charged twice
        (Usage(input_tokens=0, output_tokens=1_000, reasoning_tokens=800), "0.025"),
        (Usage(input_tokens=0, output_tokens=0), "0"),
    ],
)
def test_the_cost_of_one_call(price, usage, rupees):
    assert call_cost(price, usage) == Decimal(rupees)


def test_gst_is_added_on_top(settings):
    assert add_gst(settings.prices, Decimal(100)) == Decimal(118)


def test_an_estimate_adds_up_groups_of_calls(settings):
    planned = [
        PlannedCalls(model="sarvam-105b", count=60, input_chars=4_200, output_tokens=400),
        PlannedCalls(model="sarvam-105b", input_chars=3_000, output_tokens=1_000),
    ]
    # 3 characters per token: 60 x (1,400 in + 400 out) and 1 x (1,000 in + 1,000 out)
    assert estimate(settings.prices, planned) == Decimal("1.44") + Decimal("0.035")


@pytest.mark.parametrize("text", ["hello " * 300, "नमस्ते " * 300, "₹2,600 mahine ka " * 100])
def test_the_worst_case_is_never_below_one_token_per_byte(price, text):
    request = a_request(text)
    most_input = len(text.encode())
    floor = call_cost(price, Usage(input_tokens=most_input, output_tokens=request.max_tokens))
    assert worst_case_cost(price, request) > floor


def test_a_settled_call_replaces_the_held_amount(meter):
    held = meter.hold(a_request())
    assert meter.held == held > 0
    cost = meter.settle(held, "sarvam-105b", some_usage(fresh=100, output=20))
    assert (meter.held, meter.spent) == (0, cost)
    assert cost == Decimal("0.0015")


def test_a_call_with_no_usage_report_counts_as_the_worst_case(meter):
    held = meter.hold(a_request())
    assert meter.settle(held, "sarvam-105b", None) == held == meter.spent


def test_a_released_call_costs_nothing(meter):
    meter.release(meter.hold(a_request()))
    assert (meter.held, meter.spent) == (0, 0)


def test_calls_in_flight_count_toward_the_cap(settings):
    one = worst_case_cost(settings.prices.models["sarvam-105b"], a_request())
    room_for_three = add_gst(settings.prices, one * 3)
    meter = Meter(settings.prices, cap=room_for_three, today=DAY)
    for _ in range(3):
        meter.hold(a_request())
    with pytest.raises(BudgetExceeded, match="--max-cost"):
        meter.hold(a_request())
    assert meter.held == one * 3


def test_the_cap_includes_gst(settings):
    one = worst_case_cost(settings.prices.models["sarvam-105b"], a_request())
    with pytest.raises(BudgetExceeded):
        Meter(settings.prices, cap=one, today=DAY).hold(a_request())


@pytest.mark.parametrize(("today", "allowed"), [("2026-12-31", True), ("2027-01-01", False)])
def test_old_prices_stop_paid_calls(settings, today, allowed):
    meter = Meter(settings.prices, cap=Decimal(1), today=date.fromisoformat(today))
    if allowed:
        assert meter.hold(a_request()) > 0
    else:
        with pytest.raises(PricesOutOfDate, match="2026-12-31"):
            meter.hold(a_request())


@pytest.mark.parametrize(
    ("amount", "shown"), [("0.0118", "₹0.0118"), ("2.3345", "₹2.33"), ("20", "₹20.00")]
)
def test_rupees_are_readable(amount, shown):
    assert show_rupees(Decimal(amount)) == shown
