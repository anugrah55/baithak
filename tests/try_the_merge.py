"""Paid calls: does merging the direct lists lose a real objection, mix two up, or merge too little?

It uses the three direct lists of each offer in eval/public_*, whose lines were marked by hand
before merging existed. The rules are in DECISIONS.md, and code can only check some of them: also
read every concern with two or more lines. Run it after changing the merge prompt or model. Change
the prompt on the offer for tuning only, and then look at the others once. An offer costs about
₹0.03 with GST, or nothing if the reply is saved:

    uv run python tests/try_the_merge.py public_solar_delhi
"""

import asyncio
import sys
from collections import Counter
from datetime import datetime
from decimal import Decimal

from baithak import config
from baithak.cli import make_provider
from baithak.evals.evaluate import every_business
from baithak.evals.score import RUNS, match_of
from baithak.llm.client import LLMClient
from baithak.llm.cost import Meter
from baithak.llm.store import CallLog, ReplyCache
from baithak.objections import Concern, Line, merge

# The meter sets aside the most a call could cost, which is about ₹0.36 here.
CAP = Decimal("0.50")
MORE_REPEATS = 2  # on top of those that no merging could take out


def marked_lists(name: str) -> tuple[list[list[Line]], list[list[int]]]:
    """The direct lists of an offer, and for each line the number of the real objection it is."""
    for done, marks in every_business():
        newest = max(done, key=lambda one: one.made_at)
        if newest.business != name:
            continue
        rows = sorted(
            (guess.run_no, guess.rank, guess.as_written, match_of(row, guess, marks) or 0)
            for row, guess in enumerate(newest.guesses, 1)
            if guess.system == "just_ask"
        )
        lists: list[list[Line]] = [[] for _ in range(RUNS)]
        real: list[list[int]] = [[] for _ in range(RUNS)]
        for run_no, _, text, number in rows:
            what, _, concern = text.partition(": ")
            lists[run_no - 1].append(Line(name=what, concern=concern))
            real[run_no - 1].append(number)
        return lists, real
    raise SystemExit(f"There is no finished evaluation of {name}.")


def unavoidable(real: list[list[int]]) -> int:
    """Repeats that no merging can take out, because lines of one list are never compared."""
    extra, known = 0, set()
    for numbers in real:
        new = [number for number in numbers if number and number not in known]
        extra += len(new) - len(set(new))
        known |= set(new)
    return extra


def show(name: str, lists: list[list[Line]], real: list[list[int]], merged: list[Concern]) -> None:
    before = {number for numbers in real for number in numbers} - {0}
    shown: Counter[int] = Counter()
    mixed = []
    for concern in merged:
        numbers = [real[place.list_no - 1][place.rank - 1] for place in concern.lines]
        shown[numbers[0]] += 1
        if len(set(numbers) - {0}) > 1:
            mixed.append(concern.letter)
        print(f"\n{concern.letter}. on {concern.lists} of {RUNS} lists")
        for place, number in zip(concern.lines, numbers, strict=True):
            line = lists[place.list_no - 1][place.rank - 1]
            print(f"   [{number or '-':>2}] {line.text}")
    lost = sorted(before - set(shown))
    extra = sum(times - 1 for number, times in shown.items() if number)
    most = unavoidable(real) + MORE_REPEATS
    print(f"\n{name}: {sum(map(len, lists))} lines became {len(merged)} concerns.")
    print(f"  Real objections shown: {len(before) - len(lost)} of {len(before)}. Lost: {lost}")
    print(f"  Concerns that mix two real objections: {mixed}")
    print(f"  Repeats of a real objection that are left: {extra}, and at most {most} are fine")
    print(
        "  Passes" if not lost and not mixed and extra <= most else "  FAILS", "what code can check"
    )


async def main(names: list[str]) -> None:
    settings = config.load_config()
    meter = Meter(settings.prices, CAP)
    folder = config.ROOT / "runs" / f"merge-test-{datetime.now():%Y%m%d-%H%M%S}"
    client = LLMClient(
        make_provider(settings),
        settings.models,
        meter,
        log=CallLog(folder / "calls.jsonl"),
        cache=ReplyCache(config.ROOT / "runs" / "saved-replies"),
    )
    try:
        for name in names:
            lists, real = marked_lists(name)
            merged = await merge(client, lists)
            if merged is None:
                print(f"\n{name}: the model gave no usable answer.")
            else:
                show(name, lists, real, merged)
    finally:
        await client.close()
    print(f"\nCost: ₹{meter.spent_with_gst:.2f} with GST")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or ["public_solar_delhi"]))
