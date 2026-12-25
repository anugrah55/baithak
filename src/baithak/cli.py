"""The baithak command."""

import asyncio
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated

import typer

from baithak import check as checks
from baithak import config
from baithak.errors import BaithakError, BudgetExceeded, PricesOutOfDate
from baithak.llm.client import LLMClient
from baithak.llm.cost import Meter, add_gst, estimate, show_rupees
from baithak.llm.sarvam import SarvamProvider, fetch_prices, price_changes
from baithak.llm.store import CallLog
from baithak.llm.types import Provider

# Rich tracebacks can print local variables, and one of those could be the key.
app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_enable=False)


@app.callback()
def about() -> None:
    """Baithak: a rehearsal room for founders. Everything its people say is simulated."""


@contextmanager
def plain_errors() -> Iterator[None]:
    """Show expected problems as one sentence, without a traceback."""
    try:
        yield
    except BaithakError as error:
        typer.secho(f"Stopped. {error}", fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from None


def make_provider(settings: config.Config) -> Provider:
    return SarvamProvider(
        config.load_key("SARVAM_API_KEY"),
        settings.models.base_url,
        settings.models.limits.timeout_seconds,
    )


@app.command()
def check(
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the estimate only. No calls, no key needed.")
    ] = False,
    max_cost: Annotated[
        float, typer.Option("--max-cost", min=0, help="Most this may cost, in ₹ with GST.")
    ] = 1.0,
) -> None:
    """Make three small real calls to test your key, the models and the settings."""
    with plain_errors():
        settings = config.load_config()
        cap = Decimal(str(max_cost))
        likely = add_gst(settings.prices, estimate(settings.prices, checks.planned_calls(settings)))
        typer.echo(
            f"Three small calls, about {show_rupees(likely)} with GST. "
            f"The cap is {show_rupees(cap)}."
        )
        if dry_run:
            _warn_if_prices_are_old(settings)
            typer.echo("Dry run: no calls were made.")
            return
        if likely > cap:
            raise BudgetExceeded("The estimate is above the cap. To allow more, raise --max-cost.")
        meter = Meter(settings.prices, cap)
        for job in settings.models.jobs.values():
            meter.check_prices(job.model)
        provider = make_provider(settings)
        typer.echo(_compare_with_live_prices(settings))
        log = CallLog(_new_run_folder("check") / "calls.jsonl")
        results = asyncio.run(_run_check(provider, settings, meter, log))
        _show_check(settings, meter, results, log.path)


def _compare_with_live_prices(settings: config.Config) -> str:
    live = asyncio.run(fetch_prices(settings.models.base_url))
    if not live:
        return "Could not read Sarvam's live price list, so prices were not compared."
    changes = price_changes(settings.prices, live)
    if changes:
        raise PricesOutOfDate(
            f"Sarvam's prices have changed. {'; '.join(changes)}. "
            f"Update config/prices.yaml, then run this again."
        )
    return "The price file matches Sarvam's live price list."


async def _run_check(
    provider: Provider, settings: config.Config, meter: Meter, log: CallLog
) -> list[checks.Result]:
    # No saved replies here: a check that reads old answers would check nothing.
    client = LLMClient(provider, settings.models, meter, log=log)
    try:
        return await checks.run_steps(client)
    finally:
        await client.close()


def _show_check(
    settings: config.Config, meter: Meter, results: Sequence[checks.Result], log: Path
) -> None:
    row = "{:<24}{:<27}{:<9}{:>7}{:>8}{:>8}{:>11}{:>10}"
    typer.echo("")
    typer.echo(
        row.format("Call", "Model", "Result", "Input", "Cached", "Output", "Reasoning", "Cost")
    )
    for result in results:
        usage = result.usage
        counts = (
            (usage.input_tokens, usage.cached_tokens, usage.output_tokens, usage.reasoning_tokens)
            if usage
            else (None,) * 4
        )
        typer.echo(
            row.format(
                result.step.label,
                result.model,
                "FAILED" if not result.ok else "ok" if result.tries == 1 else "2nd try",
                *("-" if count is None else f"{count:,}" for count in counts),
                show_rupees(result.rupees),
            )
        )
    if any(result.tries > 1 for result in results):
        typer.echo("2nd try: the tokens are for the second reply only. The cost covers both.")
    typer.echo("")
    for finding in checks.findings(settings, results):
        typer.echo(f"- {finding}")
    first = results[0].value
    if first is not None:
        typer.echo(f'\nSample reply [simulated]: "{first.first_reaction}"')
    typer.echo(
        f"\nCost: {show_rupees(meter.spent)} before GST, {show_rupees(meter.spent_with_gst)} with."
    )
    typer.echo(f"Every call is logged in {log}")


def _warn_if_prices_are_old(settings: config.Config) -> None:
    oldest = min(price.valid_until for price in settings.prices.models.values())
    if date.today() > oldest:
        typer.echo(f"These prices were only valid until {oldest}. Update config/prices.yaml.")


def _new_run_folder(kind: str) -> Path:
    return config.ROOT / "runs" / f"{kind}-{datetime.now():%Y%m%d-%H%M%S}"
