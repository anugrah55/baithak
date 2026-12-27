"""One rehearsal from start to end: ask the model three times, merge its lists, write it up."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

from baithak.card import IdeaCard
from baithak.config import Config
from baithak.llm.client import LLMClient
from baithak.llm.cost import PlannedCalls, a_call, add_gst
from baithak.objections import (
    JUST_ASK,
    LISTS,
    MERGE,
    TOP,
    ask_for_lists,
    leave_out_religion,
    link,
    merge,
)
from baithak.prepare import Pitch, calls_for_the_pitch
from baithak.report.analyse import ASSUMPTIONS, QUESTIONS, find_assumptions, write_questions
from baithak.report.results import Results
from baithak.report.write import write_report

# For the estimate: characters in one line of a list. Measured on 90 lines, which had 162.
LINE_CHARS = 170


async def rehearse(
    client: LLMClient,
    card: IdeaCard,
    pitch: Pitch,
    folder: Path,
    *,
    run_no: int = 1,
    today: date | None = None,
    say: Callable[[str], None] = lambda text: None,
) -> Results:
    say(f"Asking for the {TOP} likeliest objections, {LISTS} times.")
    asked = await ask_for_lists(client, card, pitch, run_no=run_no)
    lists, left_out = leave_out_religion(asked, card)
    say("Merging the lists.")
    merged = await merge(client, lists, run_no=run_no)
    concerns = link(lists, {}) if merged is None else merged
    say("Writing the report.")
    assumptions = await find_assumptions(client, card, pitch, concerns, run_no=run_no)
    interview = await write_questions(client, card, concerns, run_no=run_no)
    results = Results(
        card=card,
        pitch=pitch,
        run_no=run_no,
        made_on=today or date.today(),
        written_by=client.models.jobs["synthesis"].model,
        lists=lists,
        left_out=left_out,
        merged=merged is not None,
        concerns=concerns,
        assumptions=assumptions,
        interview=interview,
        rupees_with_gst=float(client.meter.spent_with_gst),
        reused_rupees_with_gst=float(add_gst(client.meter.prices, client.meter.reused)),
    )
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "results.json").write_text(results.model_dump_json(indent=2), encoding="utf-8")
    (folder / "report.md").write_text(write_report(results), encoding="utf-8")
    return results


def planned_calls(settings: Config, pitch: Pitch | None) -> list[PlannedCalls]:
    """What a run will send. It assumes that merging finds no repeats, so it is on the high side."""
    lines = LISTS * TOP * LINE_CHARS
    calls = [
        a_call(settings, "synthesis", len(JUST_ASK) + 400, 700, LISTS),
        a_call(settings, "synthesis", len(MERGE) + lines, 600),
        a_call(settings, "synthesis", len(ASSUMPTIONS) + 400 + lines, 900),
        a_call(settings, "synthesis", len(QUESTIONS) + 400 + lines, 300),
    ]
    return calls if pitch else [*calls_for_the_pitch(settings), *calls]
