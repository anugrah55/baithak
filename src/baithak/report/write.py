"""Writes the results as a Markdown report a founder can read."""

from collections.abc import Iterable

from baithak.report import words
from baithak.report.results import Results


def write_report(results: Results) -> str:
    parts = [
        f"# {results.card.name}: what to check with real people",
        f"> **{words.SIMULATED}**\n> {words.who_wrote_it(results)}\n> {words.USE}",
        _assumptions(results),
        _concerns(results),
        _interview(results),
        _section(words.LIMITS_TITLE, _bullets(words.LIMITS)),
        _section(words.TOLD, _bullets(words.told(results))),
    ]
    return "\n\n".join(parts) + "\n"


def _assumptions(results: Results) -> str:
    if results.assumptions is None:
        return _section(words.ASSUMPTIONS, words.NO_ASSUMPTIONS)
    names = {concern.letter: concern.name for concern in results.concerns}
    items = []
    for number, one in enumerate(results.assumptions, 1):
        concerns = ", ".join(f"{letter} ({names[letter]})" for letter in one.concerns)
        items.append(
            f"{number}. **{_plain(one.must_be_true)}**\n"
            f"   - Why it is risky [simulated]: {_plain(one.why_it_is_risky)}\n"
            f"   - Cheapest test: {_plain(one.cheap_test)}\n"
            f"   - Concerns behind it: {concerns}"
        )
    return _section(words.ASSUMPTIONS, "\n".join(items))


def _concerns(results: Results) -> str:
    lines = _bullets(
        f"**{one.letter}. {one.name}.** {_plain(one.concern)}" for one in results.concerns
    )
    left_out = words.left_out(results)
    return _section(
        f"{words.CONCERNS} [simulated]",
        "\n\n".join([words.ABOUT_THE_LISTS, lines, *([left_out] if left_out else [])]),
    )


def _interview(results: Results) -> str:
    guide = results.interview
    questions = "\n".join(f"{n}. {question}" for n, question in enumerate(guide.questions, 1))
    parts = [f"**Whom to find:** {_plain(guide.whom_to_find)}", words.HOW_TO_ASK, questions]
    if not guide.written_by_model:
        parts.append(words.STANDARD)
    return _section(words.ASK, "\n\n".join(parts))


def _section(title: str, text: str) -> str:
    return f"## {title}\n\n{text}"


def _bullets(lines: Iterable[str]) -> str:
    return "\n".join(f"- {line}" for line in lines)


def _plain(text: str) -> str:
    return " ".join(text.split())
