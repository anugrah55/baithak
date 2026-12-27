"""The baithak command."""

import asyncio
import json
import shutil
import sys
from collections.abc import Awaitable, Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, TypeVar

import typer

from baithak import check as checks
from baithak import config
from baithak.card import IdeaCard, load_card
from baithak.errors import BaithakError, BudgetExceeded, PeopleMissing, PricesOutOfDate
from baithak.evals import evaluate as evaluation
from baithak.evals import show
from baithak.evals.business import CARD, Business, business_folder, load_business
from baithak.evals.score import RUNS, SYSTEMS, Evaluation, gate
from baithak.evals.sheet import read_sheet, write_sheet
from baithak.evals.systems import ask_and_sort, top_ten, voices_without_personas
from baithak.llm.client import LLMClient
from baithak.llm.cost import Meter, PlannedCalls, add_gst, estimate, show_rupees
from baithak.llm.sarvam import SarvamProvider, fetch_prices, price_changes
from baithak.llm.store import CallLog, ReplyCache
from baithak.llm.types import Provider
from baithak.objections import TOP, Line, just_ask
from baithak.personas import source
from baithak.personas.jobs import load_job_groups
from baithak.personas.people import People
from baithak.prepare import (
    Prepared,
    filters_in_words,
    load_prepared,
    prepared_file,
    save_prepared,
)
from baithak.rehearse import (
    Crowd,
    calls_to_prepare,
    gather,
    planned_calls,
    prepare,
    rehearse,
    save_lines,
)
from baithak.report.results import Results
from baithak.report.write import in_target, make_up, of_everyone, split_up

T = TypeVar("T")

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


@app.command()
def people(
    language: Annotated[
        source.Edition, typer.Argument(help="hinglish (also used for Hindi cards) or english.")
    ] = "hinglish",
    yes: Annotated[bool, typer.Option("--yes", help="Download without asking.")] = False,
) -> None:
    """Download the simulated people from Hugging Face. This is needed once for each language."""
    with plain_errors():
        size = source.missing_mb(language)
        if not size:
            typer.echo(f"The {language} people are already in {source.folder()}")
            return
        typer.echo(f"This downloads about {size} MB from {source.DATASET} on Hugging Face.")
        if not yes:
            typer.confirm("Download it now?", abort=True)
        typer.echo("Downloading. This took about 90 seconds on a fast connection.")
        source.download(language)
        typer.echo(f"Done. The people are in {source.folder()}")


@app.command()
def run(
    card_path: Annotated[Path, typer.Argument(metavar="CARD", help="An idea card in YAML.")],
    count: Annotated[int, typer.Option("--n", min=5, max=300, help="How many people to ask.")] = 60,
    max_cost: Annotated[
        float, typer.Option("--max-cost", min=0, help="Most this may cost, in ₹ with GST.")
    ] = 20.0,
    run_no: Annotated[
        int, typer.Option("--run", min=1, help="A new number asks new people. The same is free.")
    ] = 1,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the estimate only. No calls, no key needed.")
    ] = False,
) -> None:
    """Rehearse an idea: ask simulated people, and write a report of what to check for real."""
    with plain_errors():
        settings = config.load_config()
        card = load_card(card_path)
        prepared = load_prepared(card_path, card)
        dataset = _people_for(card.language, dry_run)
        crowd = (
            gather(card, prepared.filters, dataset, count, run_no) if prepared and dataset else None
        )
        if prepared:
            _show_prepared(prepared)
        if crowd:
            _show_crowd(crowd)
        planned = planned_calls(settings, card, prepared, crowd.people if crowd else None, count)
        cap = _show_estimate(settings, planned, max_cost, dry_run)
        if dry_run:
            return
        folder = _new_run_folder(card_path.stem)

        async def work(client: LLMClient) -> Results:
            ready, who = prepared, crowd
            if ready is None:
                ready = await _prepare_and_show(client, card, card_path, dataset)
            if who is None:
                who = gather(card, ready.filters, dataset, count, run_no)
                _show_crowd(who)
            return await rehearse(
                client,
                card,
                ready,
                who,
                folder,
                run_no=run_no,
                on_answer=_progress(count),
                say=typer.echo,
            )

        results = _spend(settings, cap, folder, work)
        typer.echo("\nWhat put them off [simulated]")
        for theme in results.themes[:10]:
            typer.echo(
                f"  {theme.letter}. {theme.name}: {of_everyone(theme.people, results)} "
                f"({in_target(theme, results)})"
            )
        if warning := split_up(results):
            typer.secho(f"Note: {warning}", fg=typer.colors.YELLOW)
        typer.echo(f"\nReport: {folder / 'report.md'}")


@app.command()
def baseline(
    card_path: Annotated[Path, typer.Argument(metavar="CARD", help="An idea card in YAML.")],
    count: Annotated[int, typer.Option("--n", min=5, max=300, help="Answers in baseline B.")] = 60,
    max_cost: Annotated[
        float, typer.Option("--max-cost", min=0, help="Most this may cost, in ₹ with GST.")
    ] = 20.0,
    run_no: Annotated[
        int, typer.Option("--run", min=1, help="A new number gives a fresh sample.")
    ] = 1,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the estimate only. No calls, no key needed.")
    ] = False,
) -> None:
    """Look for objections without simulated people, to see what the people add."""
    with plain_errors():
        settings = config.load_config()
        card = load_card(card_path)
        prepared = load_prepared(card_path, card)
        # The people dataset is only needed to look up the card's place.
        dataset = None if prepared else _people_for(card.language, dry_run)
        planned = evaluation.planned_baselines(settings, card, prepared, count)
        if prepared is None:
            planned += calls_to_prepare(settings)
        cap = _show_estimate(settings, planned, max_cost, dry_run)
        if dry_run:
            return
        folder = _new_run_folder(f"{card_path.stem}-baseline")

        async def work(client: LLMClient) -> tuple[list[Line], list[Line]]:
            ready = prepared or await _prepare_and_show(client, card, card_path, dataset)
            asked = await just_ask(client, card, ready.pitch, run_no=run_no)
            answers, grouping = await ask_and_sort(
                client,
                card,
                ready.pitch,
                voices_without_personas(card, count),
                run_no=run_no,
                on_answer=_progress(count),
            )
            save_lines(folder / "answers.jsonl", answers, simulated=True)
            return asked, top_ten(grouping)

        asked, sorted_out = _spend(settings, cap, folder, work)
        both = {"just_ask": asked, "no_personas": sorted_out}
        lists = {name: [line.model_dump() for line in lines] for name, lines in both.items()}
        saved = json.dumps({"simulated": True, "answers": count, **lists}, ensure_ascii=False)
        (folder / "baselines.json").write_text(saved, encoding="utf-8")
        text = show.write_baselines(card.name, asked, sorted_out, count)
        (folder / "baselines.md").write_text(text, encoding="utf-8")
        for title, lines in (
            ("Baseline A: just ask the model once", asked),
            (f"Baseline B: {count} answers without a persona [simulated]", sorted_out),
        ):
            typer.echo(f"\n{title}")
            for rank, line in enumerate(lines, 1):
                typer.echo(f"  {rank}. {line.name}: {line.concern}")
        typer.echo(f"\nSaved: {folder / 'baselines.md'}")


@app.command(name="eval")
def evaluate_business(
    folder: Annotated[
        Path, typer.Argument(help="A folder in eval/ with idea.yaml and real_objections.yaml.")
    ],
    max_cost: Annotated[
        float, typer.Option("--max-cost", min=0, help="Most this may cost, in ₹ with GST.")
    ] = 20.0,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show the estimate only. No calls, no key needed.")
    ] = False,
) -> None:
    """Compare the swarm and both baselines with what real people objected to.

    The first run only makes the pitch and the filters, so that you can check them. The next one
    makes the comparison. Both ask before they spend anything. After that it is free, and reads the
    marks.
    """
    with plain_errors():
        settings = config.load_config()
        business = load_business(folder)
        card_path = business.folder / CARD
        prepared = load_prepared(card_path, business.card)
        if prepared and not dry_run:
            setup = evaluation.setup_of(settings, business, prepared)
            finished = evaluation.evaluation_file(business, setup)
            if finished.exists():
                _show_evaluation(business, evaluation.load_evaluation(finished))
                return
        dataset = _people_for(business.card.language, dry_run)
        planned = evaluation.planned_evaluation(settings, business, prepared)
        cap = _show_estimate(settings, planned, max_cost, dry_run)
        if dry_run:
            return
        replies = business.results / "saved-replies"
        if prepared is None:
            typer.confirm(
                "\nFirst a model turns the card into a pitch and filters, with two small calls. "
                "Make them now?",
                abort=True,
            )
            _spend(
                settings,
                cap,
                business.results,
                lambda client: _prepare_and_show(
                    client, business.card, card_path, dataset, carry_on=False
                ),
                saved_replies=replies,
            )
            typer.echo(
                "\nNothing has been compared yet. Check the pitch and the filters now, because "
                "changing them later means starting over. Then run this again."
            )
            return
        _ask_before_evaluating(settings, business, sum(calls.count for calls in planned), cap)
        done = _spend(
            settings,
            cap,
            business.results,
            lambda client: evaluation.evaluate(
                client, settings, business, prepared, dataset, say=typer.echo
            ),
            saved_replies=replies,
        )
        evaluation.save_evaluation(business, done)
        _show_evaluation(business, done)


@app.command()
def forget(
    folder: Annotated[Path, typer.Argument(help="The folder in eval/ to delete.")],
) -> None:
    """Delete a business from eval/ for good: notes, objections, replies, logs and results."""
    with plain_errors():
        target = business_folder(folder)
        files = sorted(path for path in target.rglob("*") if not path.is_dir())
        for path in files[:20]:
            typer.echo(f"  {path.relative_to(target)}")
        if len(files) > 20:
            typer.echo(f"  and {len(files) - 20} more")
        typer.confirm(f"Delete {target} and its {len(files)} files for good?", abort=True)
        shutil.rmtree(target)
        typer.echo(
            "Deleted from this computer. Backups may still have a copy. So may Sarvam, for as long "
            "as your data policy there says."
        )


def _ask_before_evaluating(
    settings: config.Config, business: Business, calls: int, cap: Decimal
) -> None:
    pace = settings.models.limits.requests_per_minute
    typer.echo(f"At {pace} calls a minute, that takes {calls / pace:.0f} minutes or more.")
    typer.echo("\nWhat the judge reads:")
    for number, text in enumerate(business.real, 1):
        typer.echo(f"  {number}. {text}")
    typer.echo(
        "\nBefore you say yes:\n"
        "  - Could any line above identify a person? If so, fix it or add the name to "
        "names_to_remove.\n"
        "  - Were these objections written before anyone saw what Baithak says about this idea?\n"
        "  - Does idea.yaml leave out all of them?"
    )
    if not business.public_sources:
        typer.echo(
            '  - Is Model APIs set to "No retention"? Otherwise Sarvam keeps these lines:\n'
            "    https://indus.sarvam.ai/settings/workspace/data-policy"
        )
    if business.used_for == "final":
        typer.echo(
            "  - Is everything ready? This business was kept back, so it counts only once. If you "
            "change its\n    objections, its card, a prompt or the judge after this, it no longer "
            "counts for the gate.\n    Score the business you tune on first.\n"
            f"  - Will all {RUNS * TOP * len(SYSTEMS)} guesses be marked by hand? On a business "
            f"that was kept back, those marks\n    decide and not the judge."
        )
    typer.echo("")
    typer.confirm(f"Start {RUNS} runs of each system, for at most {show_rupees(cap)}?", abort=True)


def _show_evaluation(business: Business, done: Evaluation) -> None:
    sheet = evaluation.sheet_file(business.results, done.setup)
    write_sheet(sheet, done)
    marks = read_sheet(sheet, done)
    outcome = gate(evaluation.every_business())
    text = show.write_up(done, marks, outcome, sheet)
    report = business.results / "results.md"
    report.write_text(text, encoding="utf-8")
    typer.echo(f"\n{done.business}")
    if done.is_fake:
        typer.echo(show.MADE_UP)
    if show.is_checked(done, marks):
        typer.echo(f"\n{show.in_columns(show.rows(done, marks))}\n")
        for note in show.notes_on(done):
            typer.echo(f"- {note}")
    else:
        typer.echo(f"\n{show.HIDDEN}")
    typer.echo(f"\n{show.about_the_check(done, marks, sheet)}")
    typer.echo(f"\n{show.verdict(outcome)}")
    typer.echo(f"\nWritten up in {report}")


def _show_estimate(
    settings: config.Config, planned: Sequence[PlannedCalls], max_cost: float, dry_run: bool
) -> Decimal:
    """Print what a run should cost, and stop if that is above the cap. Returns the cap."""
    cap = Decimal(str(max_cost))
    likely = add_gst(settings.prices, estimate(settings.prices, planned))
    calls = sum(group.count for group in planned)
    typer.echo(
        f"\nAbout {calls} calls, likely under {show_rupees(likely)} with GST. Replies that are "
        f"already saved are free. The cap is {show_rupees(cap)}."
    )
    if dry_run:
        _warn_if_prices_are_old(settings)
        typer.echo("Dry run: no calls were made.")
    elif likely > cap:
        raise BudgetExceeded("The estimate is above the cap. To allow more, raise --max-cost.")
    return cap


def _spend(
    settings: config.Config,
    cap: Decimal,
    folder: Path,
    work: Callable[[LLMClient], Awaitable[T]],
    saved_replies: Path | None = None,
) -> T:
    """Do paid work under a cap, log every call, and show the cost even if it stops halfway."""
    meter = Meter(settings.prices, cap)
    for job in settings.models.jobs.values():
        meter.check_prices(job.model)
    provider = make_provider(settings)
    typer.echo(_compare_with_live_prices(settings))
    client = LLMClient(
        provider,
        settings.models,
        meter,
        log=CallLog(folder / "calls.jsonl"),
        cache=ReplyCache(saved_replies or config.ROOT / "runs" / "saved-replies"),
    )

    async def go() -> T:
        try:
            return await work(client)
        finally:
            await client.close()

    try:
        return asyncio.run(go())
    finally:
        before, after = show_rupees(meter.spent), show_rupees(meter.spent_with_gst)
        typer.echo(f"\nCost: {before} before GST, {after} with.")
        if meter.reused:
            reused = show_rupees(add_gst(meter.prices, meter.reused))
            typer.echo(f"Saved replies were reused. They first cost {reused}.")


async def _prepare_and_show(
    client: LLMClient, card: IdeaCard, card_path: Path, dataset: People, *, carry_on: bool = True
) -> Prepared:
    if prepared_file(card_path).exists():
        typer.echo(f"{card_path.name} has changed, so its pitch and filters are made again.")
    prepared, notes = await prepare(client, card, dataset)
    saved_to = save_prepared(card_path, prepared)
    _show_prepared(prepared)
    for note in notes:
        typer.echo(f"Note: {note}")
    typer.echo(f"Saved in {saved_to}. If something looks wrong, change it there.")
    if carry_on and sys.stdin.isatty():
        typer.confirm("Carry on with these?", default=True, abort=True)
    return prepared


def _people_for(language: str, dry_run: bool) -> People | None:
    try:
        return People(language, load_job_groups())
    except PeopleMissing as error:
        if not dry_run:
            raise
        typer.echo(f"Using usual sizes for the estimate. {error}")
        return None


def _show_prepared(prepared: Prepared) -> None:
    typer.echo("What they will hear")
    for line in prepared.pitch.text().splitlines():
        typer.echo(f"  {line}")
    typer.echo("Who counts as being in the target")
    for line in filters_in_words(prepared.filters, load_job_groups()):
        typer.echo(f"  {line}")


def _show_crowd(crowd: Crowd) -> None:
    inside = sum(person.in_target for person in crowd.people)
    typer.echo(
        f"Who is asked: {inside} people in the target and {len(crowd.people) - inside} outside"
    )
    rows = make_up(crowd.people, load_job_groups())
    for trait in dict.fromkeys(name for name, *_ in rows):
        values = "; ".join(f"{value} ({a + b})" for name, value, a, b in rows if name == trait)
        typer.echo(f"  {trait}: {values}")
    for note in crowd.notes:
        typer.secho(f"Note: {note}", fg=typer.colors.YELLOW)


def _progress(total: int) -> Callable[[], None]:
    done = 0

    def one_more() -> None:
        nonlocal done
        done += 1
        if done % 10 == 0 or done == total:
            typer.echo(f"{done} of {total} have answered.")

    return one_more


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
