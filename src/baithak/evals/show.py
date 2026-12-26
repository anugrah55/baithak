"""Puts the results of an evaluation into words and tables."""

from collections.abc import Sequence
from pathlib import Path

from baithak.evals.score import (
    RUNS,
    SYSTEMS,
    TOP,
    Evaluation,
    Gate,
    Marks,
    match_of,
    scores,
    spot_check,
)
from baithak.evals.systems import Line
from baithak.report.results import CREDIT, WARNING

MADE_UP = "This is made-up test data, so these numbers say nothing about Baithak."
ANSWERS = "raised in {count} of {total} simulated answers"


def rows(evaluation: Evaluation, marks: Marks) -> list[tuple[str, ...]]:
    """The results table, with its heading first."""
    total = len(evaluation.real)
    table = [
        (
            "System",
            f"Found, of {total}",
            f"Recall@{TOP}",
            f"Precision@{TOP}",
            "Also worth asking",
        )
    ]
    for score in scores(evaluation, marks):
        table.append(
            (
                SYSTEMS[score.system],
                ", ".join(str(hits) for hits in score.hits),
                _mean_and_range(score.hits, total),
                _mean_and_range(score.hits, TOP),
                f"{score.worth_asking} of {score.worth_asked}" if score.worth_asked else "-",
            )
        )
    return table


def in_columns(table: Sequence[Sequence[str]]) -> str:
    widths = [max(map(len, column)) for column in zip(*table, strict=True)]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in table
    )


def in_markdown(table: Sequence[Sequence[str]]) -> str:
    heading, *body = ("| " + " | ".join(row) + " |" for row in table)
    return "\n".join([heading, "|" + "---|" * len(table[0]), *body])


def notes_on(evaluation: Evaluation) -> list[str]:
    total = len(evaluation.real)
    notes = [
        f"Found: how many of the {total} real objections were in the ten guesses of runs 1 to "
        f"{RUNS}. Recall is that number out of {total}, and precision is that number out of {TOP}. "
        f"Both show the mean and, in brackets, the range.",
        "Also worth asking: guesses that match nothing real, but that you marked as worth asking.",
    ]
    if total > TOP:
        notes.append(f"With {TOP} guesses, the best possible recall is {_percent(TOP / total)}.")
    if evaluation.unusable:
        notes.append(f"{evaluation.unusable} simulated answers were unusable and left out.")
    return notes


def about_the_check(evaluation: Evaluation, marks: Marks, sheet: Path) -> str:
    check = spot_check(evaluation, marks)
    if check.first_empty:
        every = check.needed == len(evaluation.guesses)
        which = "every row" if every else f"at least rows 1 to {check.needed}"
        return (
            f"Next, check the judge. Fill in {which} of {sheet} and save it as CSV. The next empty "
            f"one is row {check.first_empty}. The closest objection in the sheet is only the "
            f"judge's guess, so look through the numbered list in results.md before you write n. "
            f"Then run this again, which is free."
        )
    return (
        f"You marked {check.marked} rows. You or the judge saw a match in {check.matches} of them, "
        f"and you agreed on {check.agreed} of those."
    )


def verdict(gate: Gate) -> str:
    text = f"Gate for M1: {gate.state}\n" + "\n".join(f"- {reason}" for reason in gate.reasons)
    if gate.state == "FAILED":
        text += (
            "\n- Do not start M2. First look at which real objections the swarm missed. Do not "
            "change the scoring to make it pass."
        )
    if gate.state == "PASSED":
        text += "\n- With so few businesses, this is a direction and not proof."
    return text


def write_up(evaluation: Evaluation, marks: Marks, gate: Gate, sheet: Path) -> str:
    parts = [
        f"# Evaluation of {evaluation.business}",
        f"> {MADE_UP if evaluation.is_fake else WARNING}",
        f"Made on {evaluation.made_at:%d %B %Y}. The model calls cost "
        f"₹{evaluation.rupees_with_gst:.2f} with GST.",
        verdict(gate),
        "## Results",
        in_markdown(rows(evaluation, marks)),
        "\n".join(f"- {note}" for note in notes_on(evaluation)),
        about_the_check(evaluation, marks, sheet),
        "## The real objections",
        _real_objections(evaluation, marks),
        _worth_asking(evaluation, marks),
        f"---\n\n{CREDIT}",
    ]
    return "\n\n".join(part for part in parts if part) + "\n"


def _real_objections(evaluation: Evaluation, marks: Marks) -> str:
    """Which system found what waits for the owner's check, because it gives away who wrote what."""
    if spot_check(evaluation, marks).first_empty:
        listed = "\n".join(f"{number}. {text}" for number, text in enumerate(evaluation.real, 1))
        return f"{listed}\n\nWhich system found which one is shown once your check is done."
    found = scores(evaluation, marks)
    table = [("", "Real objection", *(SYSTEMS[score.system] for score in found))]
    for number, text in enumerate(evaluation.real, 1):
        times = (sum(number in one for one in score.found) for score in found)
        table.append((str(number), text, *(f"{count} of {RUNS} runs" for count in times)))
    return in_markdown(table)


def _worth_asking(evaluation: Evaluation, marks: Marks) -> str:
    if spot_check(evaluation, marks).first_empty:
        return ""
    lines = [
        f"- {guess.plain} ({SYSTEMS[guess.system]})"
        for row, guess in enumerate(evaluation.guesses, 1)
        if row in marks and marks[row].worth_asking and not match_of(row, guess, marks)
    ]
    return "\n".join(["## Guesses you marked as worth asking", "", *lines]) if lines else ""


def write_baselines(name: str, just_ask: Sequence[Line], no_personas: Sequence[Line], total: int):
    def listed(lines: Sequence[Line]) -> str:
        return "\n".join(
            f"{rank}. **{line.name}.** {line.concern}"
            + (f" ({ANSWERS.format(count=line.answers, total=total)})" if line.answers else "")
            for rank, line in enumerate(lines, 1)
        )

    return (
        "\n\n".join(
            [
                f"# {name}: the two baselines",
                f"> {WARNING}",
                "Compare these with the concerns in the report of `baithak run`. If they are "
                "just as useful, the simulated people do not add much.",
                "## Baseline A: just ask the model once",
                listed(just_ask),
                f"## Baseline B: {total} answers without a persona",
                listed(no_personas) or "Nobody raised an objection.",
            ]
        )
        + "\n"
    )


def _mean_and_range(hits: Sequence[int], out_of: int) -> str:
    mean = sum(hits) / len(hits) / out_of
    return f"{_percent(mean)} ({_percent(min(hits) / out_of)} to {_percent(max(hits) / out_of)})"


def _percent(share: float) -> str:
    return f"{100 * share:.0f}%"
