"""Paid work under a cap. The command line and the web app both spend money only through here."""

from collections.abc import Awaitable, Callable, Iterable
from decimal import Decimal
from pathlib import Path
from typing import TypeVar

from baithak import config
from baithak.errors import PricesOutOfDate
from baithak.llm.client import LLMClient
from baithak.llm.cost import Meter, PlannedCalls, add_gst, estimate, show_rupees
from baithak.llm.sarvam import SarvamProvider, fetch_prices, price_changes
from baithak.llm.store import CallLog, ReplyCache
from baithak.llm.types import Provider

T = TypeVar("T")

KEY = "SARVAM_API_KEY"


def make_provider(settings: config.Config) -> Provider:
    return SarvamProvider(
        config.load_key(KEY), settings.models.base_url, settings.models.limits.timeout_seconds
    )


def likely_cost(settings: config.Config, planned: Iterable[PlannedCalls]) -> Decimal:
    """What calls should cost in rupees, with GST."""
    return add_gst(settings.prices, estimate(settings.prices, planned))


def check_prices(settings: config.Config) -> None:
    """Stops if the price file has expired, because then no cost can be trusted."""
    meter = Meter(settings.prices, Decimal(0))
    for job in settings.models.jobs.values():
        meter.check_prices(job.model)


async def compare_with_live_prices(settings: config.Config) -> str:
    live = await fetch_prices(settings.models.base_url)
    if not live:
        return "Could not read Sarvam's live price list, so prices were not compared."
    changes = price_changes(settings.prices, live)
    if changes:
        raise PricesOutOfDate(
            f"Sarvam's prices have changed. {'; '.join(changes)}. "
            f"Update config/prices.yaml, then run this again."
        )
    return "The price file matches Sarvam's live price list."


async def spend(
    settings: config.Config,
    cap: Decimal,
    folder: Path,
    work: Callable[[LLMClient], Awaitable[T]],
    *,
    saved_replies: Path | None = None,
    say: Callable[[str], None] = lambda text: None,
) -> T:
    """Do paid work, log every call in the folder, and tell the cost even if it stops halfway."""
    check_prices(settings)
    provider = make_provider(settings)
    say(await compare_with_live_prices(settings))
    meter = Meter(settings.prices, cap)
    client = LLMClient(
        provider,
        settings.models,
        meter,
        log=CallLog(folder / "calls.jsonl"),
        cache=ReplyCache(saved_replies or config.ROOT / "runs" / "saved-replies"),
    )
    try:
        return await work(client)
    finally:
        await client.close()
        before, after = show_rupees(meter.spent), show_rupees(meter.spent_with_gst)
        say(f"\nCost: {before} before GST, {after} with.")
        if meter.reused:
            reused = show_rupees(add_gst(meter.prices, meter.reused))
            say(f"Saved replies were reused. They first cost {reused}.")
