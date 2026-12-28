"""Paid calls: does the judge agree with marks that were written before it was asked?

Run this after changing the judge's prompt or model. It costs about ₹0.50 with GST, or nothing if
the replies are saved:

    uv run python tests/try_the_judge.py
"""

import asyncio
import random
from collections import Counter
from datetime import datetime
from decimal import Decimal

import yaml

from baithak import config
from baithak.evals.judge import in_plain_words, judge
from baithak.llm.client import LLMClient
from baithak.llm.cost import Meter
from baithak.llm.store import CallLog, ReplyCache
from baithak.prepare import Pitch
from baithak.spending import make_provider

FAKE = yaml.safe_load((config.ROOT / "tests/fixtures/FAKE_judge.yaml").read_text("utf-8"))
ORDERS = ("one", "two", "three")
CAP = Decimal("1.00")


async def verdicts(client: LLMClient, real: list[str], order: str) -> dict[tuple[str, int], int]:
    rows = [
        ((system, place), line)
        for system, lines in FAKE["guesses"].items()
        for place, line in enumerate(lines)
    ]
    random.Random(order).shuffle(rows)
    plain = await in_plain_words(client, [line for _, line in rows])
    decisions = await judge(client, Pitch(**FAKE["pitch"]), real, plain)
    pairs = zip(rows, decisions, strict=True)
    return {key: one.closest if one.same else 0 for (key, _), one in pairs}


def compare(marks: dict[str, list], judged: list[dict[tuple[str, int], int]]) -> Counter:
    count = Counter()
    for one in judged:
        for (system, place), said in one.items():
            mark = marks[system][place]
            mine, *fine = mark if isinstance(mark, list) else [mark]
            if mine:
                count["matches"] += 1
                count["right"] += said == mine
            else:
                count["others"] += 1
                count["false"] += said not in (0, *fine)
    count["steady"] = sum(len({one[key] for one in judged}) == 1 for key in judged[0])
    return count


async def main() -> None:
    settings = config.load_config()
    meter = Meter(settings.prices, CAP)
    folder = config.ROOT / "runs" / f"judge-test-{datetime.now():%Y%m%d-%H%M%S}"
    client = LLMClient(
        make_provider(settings),
        settings.models,
        meter,
        log=CallLog(folder / "calls.jsonl"),
        cache=ReplyCache(config.ROOT / "runs" / "saved-replies"),
    )
    try:
        for one in FAKE["sets"]:
            asked = [verdicts(client, one["objections"], order) for order in ORDERS]
            count = compare(one["marks"], await asyncio.gather(*asked))
            print(
                f"{one['name']}: {count['right']} of {count['matches']} matches right, "
                f"{count['false']} false matches in {count['others']} other rows, "
                f"{count['steady']} of 30 verdicts the same in all {len(ORDERS)} orders"
            )
    finally:
        await client.close()
    print(f"Cost: ₹{meter.spent_with_gst:.2f} with GST")


if __name__ == "__main__":
    asyncio.run(main())
