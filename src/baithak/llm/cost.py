"""What calls cost in rupees, and the meter that stops a run before it passes its cap."""

import json
from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from baithak.config import Config, ModelPrice, Prices, Strict
from baithak.errors import BudgetExceeded, PricesOutOfDate
from baithak.llm.types import CallRequest, Usage

MILLION = Decimal(1_000_000)

# Room for tokens the service may add around our messages.
HIDDEN_INPUT_TOKENS = 500


class PlannedCalls(Strict):
    """A group of similar calls that has not been made yet."""

    model: str
    count: int = 1
    input_chars: int
    output_tokens: int


def a_call(
    settings: Config, job: str, chars: float, output_tokens: int, times: int = 1
) -> PlannedCalls:
    return PlannedCalls(
        model=settings.models.jobs[job].model,
        count=times,
        input_chars=round(chars),
        output_tokens=output_tokens,
    )


def call_cost(price: ModelPrice, usage: Usage) -> Decimal:
    """Rupees before GST. Output already includes reasoning tokens."""
    cached = usage.cached_tokens or 0
    fresh = usage.input_tokens - cached
    return (
        fresh * price.input + cached * price.cached_input + usage.output_tokens * price.output
    ) / MILLION


def worst_case_cost(price: ModelPrice, request: CallRequest) -> Decimal:
    """The most one call could cost.

    A token covers at least one byte of text, so the size in bytes can only overstate the input.
    """
    sent = {
        "messages": [message.model_dump() for message in request.messages],
        "schema": request.reply_schema,
    }
    input_tokens = len(json.dumps(sent, ensure_ascii=False).encode()) + HIDDEN_INPUT_TOKENS
    return (input_tokens * price.input + request.max_tokens * price.output) / MILLION


def add_gst(prices: Prices, amount: Decimal) -> Decimal:
    return amount * (1 + prices.gst_percent / 100)


def estimate(prices: Prices, planned: Iterable[PlannedCalls]) -> Decimal:
    """Likely rupees before GST, assuming no input comes from the provider's cache."""
    total = Decimal(0)
    for calls in planned:
        usage = Usage(
            input_tokens=round(calls.input_chars / prices.chars_per_token),
            output_tokens=calls.output_tokens,
        )
        total += calls.count * call_cost(prices.models[calls.model], usage)
    return total


def show_rupees(amount: Decimal) -> str:
    """Small amounts keep four decimals, because one call costs only a paisa or two."""
    if amount == 0:
        return "₹0"
    return f"₹{amount:.4f}" if amount < Decimal("0.1") else f"₹{amount:.2f}"


class Meter:
    """Tracks spending against a cap that includes GST.

    Before a call is sent, hold() sets aside the most it could cost. If that does not fit under the
    cap, the call is refused, so even many calls at once cannot take a run past it.
    """

    def __init__(self, prices: Prices, cap: Decimal, today: date | None = None) -> None:
        self.prices = prices
        self.cap = cap
        self.today = today or date.today()
        self.spent = Decimal(0)
        self.held = Decimal(0)
        self.reused = Decimal(0)  # what replies read from disk cost when they were first bought

    @property
    def spent_with_gst(self) -> Decimal:
        return add_gst(self.prices, self.spent)

    def check_prices(self, model: str) -> ModelPrice:
        price = self.prices.models[model]
        if self.today > price.valid_until:
            raise PricesOutOfDate(
                f"The prices in config/prices.yaml were only valid until {price.valid_until}, so "
                f"the cost of a call is not certain. Open the pricing page linked in that file, "
                f"correct the numbers and the dates, then try again."
            )
        return price

    def fits(self, request: CallRequest) -> bool:
        amount = worst_case_cost(self.check_prices(request.model), request)
        return add_gst(self.prices, self.spent + self.held + amount) <= self.cap

    def hold(self, request: CallRequest) -> Decimal:
        amount = worst_case_cost(self.check_prices(request.model), request)
        if not self.fits(request):
            raise BudgetExceeded(
                f"The next call could take this run past its cap of {show_rupees(self.cap)}. "
                f"Spent so far: {show_rupees(self.spent_with_gst)} with GST. "
                f"To allow more, raise --max-cost."
            )
        self.held += amount
        return amount

    def settle(self, held: Decimal, model: str, usage: Usage | None) -> Decimal:
        """Swap a held amount for the real cost. With no usage report, count the worst case."""
        cost = held if usage is None else call_cost(self.prices.models[model], usage)
        self.held -= held
        self.spent += cost
        return cost

    def reuse(self, model: str, usage: Usage | None) -> None:
        if usage is not None:
            self.reused += call_cost(self.prices.models[model], usage)

    def release(self, held: Decimal) -> None:
        """The call was refused or never reached the service, so it cost nothing."""
        self.held -= held
