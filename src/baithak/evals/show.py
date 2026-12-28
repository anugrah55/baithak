"""Puts the results of an evaluation into words and tables."""

from collections.abc import Sequence
from pathlib import Path

from baithak.evals.score import (
    RUNS,
    SYSTEMS,
    Evaluation,
    Gate,
    Marks,
    match_of,
    scores,
    spot_check,
)
from baithak.evals.systems import CountedLine
from baithak.objections import TOP, Line

WARNING = (
    "Simulated. A language model wrote every answer and quote here. This is not market research, "
    "and no quote may be used as a testimonial or review."
)
CREDIT = (
    "Simulated people are based on Nemotron-Personas-India by NVIDIA "
    "(https://huggingface.co/datasets/nvidia/Nemotron-Personas-India), licensed under CC BY 4.0 "
    "(https://creativecommons.org/licenses/by/4.0/). Changes: names and hints of religion or caste "
    "were removed, and money details were added."
)
MADE_UP = "This is made-up test data, so these numbers say nothing about Baithak."
ANSWERS = "raised in {count} of {total} simulated answers"
HIDDEN = "The scores stay hidden until the sheet is filled in, so that they cannot sway anyone."


def is_checked(evaluation: Evaluation, marks: Marks) -> bool:
    """Until then nothing may show how a system does. Even a count that moves after one mark would
    give away who wrote that guess."""
    return spot_check(evaluation, marks).first_empty is None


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
        "Also worth asking: guesses that match nothing real, but were marked as worth asking.",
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
        f"{check.marked} rows are marked, {check.by_owner} of them by the owner. The marks or the "
        f"judge saw a match in {check.matches} of them, and they agreed on {check.agreed} of those."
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
    notes = "\n".join(f"- {note}" for note in notes_on(evaluation))
    table = f"{in_markdown(rows(evaluation, marks))}\n\n{notes}"
    parts = [
        f"# Evaluation of {evaluation.business}",
        f"> {MADE_UP if evaluation.is_fake else WARNING}",
        f"Made on {evaluation.made_at:%d %B %Y}. The model calls cost "
        f"₹{evaluation.rupees_with_gst:.2f} with GST.",
        verdict(gate),
        "## Results",
        table if is_checked(evaluation, marks) else HIDDEN,
        about_the_check(evaluation, marks, sheet),
        "## The real objections",
        _where_from(evaluation),
        _real_objections(evaluation, marks),
        _worth_asking(evaluation, marks),
        f"---\n\n{CREDIT}",
    ]
    return "\n\n".join(part for part in parts if part) + "\n"


def _where_from(evaluation: Evaluation) -> str:
    if not evaluation.public_sources:
        return ""
    links = "\n".join(f"- <{link}>" for link in evaluation.public_sources)
    return (
        f"In our own words, from public sources. Nobody was interviewed about this idea.\n\n{links}"
    )


def _real_objections(evaluation: Evaluation, marks: Marks) -> str:
    if not is_checked(evaluation, marks):
        return "\n".join(f"{number}. {text}" for number, text in enumerate(evaluation.real, 1))
    found = scores(evaluation, marks)
    table = [("", "Real objection", *(SYSTEMS[score.system] for score in found))]
    for number, text in enumerate(evaluation.real, 1):
        times = (sum(number in one for one in score.found) for score in found)
        table.append((str(number), text, *(f"{count} of {RUNS} runs" for count in times)))
    return in_markdown(table)


def _worth_asking(evaluation: Evaluation, marks: Marks) -> str:
    if not is_checked(evaluation, marks):
        return ""
    lines = [
        f"- {guess.plain} ({SYSTEMS[guess.system]})"
        for row, guess in enumerate(evaluation.guesses, 1)
        if row in marks and marks[row].worth_asking and not match_of(row, guess, marks)
    ]
    return "\n".join(["## Guesses marked as worth asking", "", *lines]) if lines else ""


def write_baselines(
    name: str, just_ask: Sequence[Line], no_personas: Sequence[CountedLine], total: int
) -> str:
    def listed(lines: Sequence[Line]) -> str:
        return "\n".join(
            f"{rank}. **{line.name}.** {line.concern}{said(line)}"
            for rank, line in enumerate(lines, 1)
        )

    def said(line: Line) -> str:
        if not isinstance(line, CountedLine):
            return ""
        return f" ({ANSWERS.format(count=line.answers, total=total)})"

    return (
        "\n\n".join(
            [
                f"# {name}: the two baselines",
                f"> {WARNING}",
                "An evaluation compares the simulated people with these two lists. `baithak run` "
                "asks the first question three times and groups what it gets.",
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
