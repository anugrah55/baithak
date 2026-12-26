"""Writes the results as a Markdown report a founder can read."""

import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence

from baithak.personas.describe import Person
from baithak.personas.jobs import JobGroups
from baithak.personas.people import age_band
from baithak.report.results import Quote, Results, ThemeResult
from baithak.simulate.group import MOST_THEMES
from baithak.simulate.sameness import TOO_MANY

SHOWN_IN_FULL = 12
SPENDING = "Household spending a month"
IN_ORDER = {"Age", SPENDING}

PRICE_WORDS = {
    "too_high": "too high",
    "fair": "fair",
    "so_low_i_doubt_quality": "so low that they doubted the quality",
    "cannot_say": "hard to judge",
}


def write_report(results: Results, people: Mapping[int, Person], jobs: JobGroups) -> str:
    parts = [
        f"# {results.card.name}: what to check with real people",
        _banner(results),
        _assumptions(results),
        _themes(results),
        _leaning(results),
        _price(results),
        _interview(results),
        _limits(results),
        _who_was_asked(results, people, jobs),
        f"---\n\n{results.credit}",
    ]
    return "\n\n".join(part for part in parts if part) + "\n"


def of_everyone(count: int, results: Results) -> str:
    return f"{count} of {results.answered} simulated people"


def in_target(theme: ThemeResult, results: Results) -> str:
    return f"{theme.people_in_target} of {results.answered_in_target} in the target"


def split_up(results: Results) -> str | None:
    """A long list usually means that one concern was split into several small ones."""
    if len(results.themes) <= MOST_THEMES:
        return None
    return (
        f"This run lists {len(results.themes)} separate concerns, more than the {MOST_THEMES} "
        f"asked for. Some are probably one concern split up, which makes it look rarer than it is."
    )


def _banner(results: Results) -> str:
    missing = results.asked - results.answered
    unusable = f" {missing} more gave no usable answer." if missing else ""
    cost = f"This run cost ₹{results.rupees_with_gst:.2f} with GST"
    if results.reused_rupees_with_gst:
        cost += f" and reused saved replies worth ₹{results.reused_rupees_with_gst:.2f}"
    return (
        f"> **SIMULATED. This is not market research.**\n"
        f"> {results.answered} simulated people answered.{unusable} "
        f"Their words were written by {' and '.join(results.answered_by) or 'nobody'}, on "
        f"{results.made_on:%d %B %Y}, as run {results.run_no}. {cost}.\n"
        f"> Use this to decide what to ask real people. It cannot tell you what they will say."
    )


def _assumptions(results: Results) -> str:
    heading = "## Five risky assumptions to test first"
    if results.analysis is None:
        return f"{heading}\n\nThe model gave no usable list. Start from the concerns below."
    names = {theme.letter: theme.name for theme in results.themes}
    items = []
    for number, one in enumerate(results.analysis.assumptions, 1):
        concerns = ", ".join(f"{letter} ({names[letter]})" for letter in one.concerns)
        items.append(
            f"{number}. **{_plain(one.must_be_true)}**\n"
            f"   - Why it is risky [simulated]: {_plain(one.why_it_is_risky)}\n"
            f"   - Cheapest test: {_plain(one.cheap_test)}\n"
            f"   - Concerns behind it: {concerns}"
        )
    return f"{heading}\n\n" + "\n".join(items)


def _themes(results: Results) -> str:
    heading = "## What put them off"
    if not results.themes:
        return f"{heading}\n\nNobody raised an objection. Do not read that as a good sign."
    intro = (
        "Most common first. The counts show how often a language model raised a concern while "
        "playing these people, not how common it is in India."
    )
    blocks = [_theme(theme, results) for theme in results.themes[:SHOWN_IN_FULL]]
    rest = [
        f"- {theme.letter}. {theme.name}: {of_everyone(theme.people, results)}"
        for theme in results.themes[SHOWN_IN_FULL:]
    ]
    if rest:
        blocks.append("### Raised less often\n\n" + "\n".join(rest))
    if results.fits_none:
        lines = "\n".join(_quote(quote) for quote in results.fits_none)
        blocks.append(f"### Did not fit any concern above\n\n{lines}")
    if results.not_sorted:
        lines = "\n".join(_quote(quote) for quote in results.not_sorted)
        blocks.append(
            f"### Not sorted\n\nThe model gave no usable answer about these, so some counts above "
            f"may be too low. Running this again is almost free and may fix it.\n\n{lines}"
        )
    if warning := split_up(results):
        intro += f"\n\n**Read related concerns together.** {warning}"
    if results.may_repeat:
        intro += (
            " Two concerns below may be the same one, because the check for that failed. Running "
            "this again is almost free and may fix it."
        )
    return "\n\n".join([heading, intro, *blocks])


def _theme(theme: ThemeResult, results: Results) -> str:
    quotes = "\n".join(_quote(quote) for quote in theme.quotes)
    return (
        f"### {theme.letter}. {theme.name}\n\n"
        f"**{of_everyone(theme.people, results)}** ({in_target(theme, results)}). "
        f"{_plain(theme.concern)}\n\n{quotes}"
    )


def _quote(quote: Quote) -> str:
    return f'- [simulated] "{_plain(quote.text)}" ({quote.said_by})'


def _leaning(results: Results) -> str:
    if results.analysis is None:
        return ""
    return (
        f"## Who leaned in, and who did not\n\n"
        f"**More open [simulated]:** {_plain(results.analysis.leaned_in)}\n\n"
        f"**Less open [simulated]:** {_plain(results.analysis.held_back)}"
    )


def _price(results: Results) -> str:
    lines = "\n".join(
        f"- {PRICE_WORDS[kind].capitalize()}: {of_everyone(count, results)}"
        for kind, count in results.price_reactions.items()
    )
    return (
        f"## How the price sounded\n\n"
        f"They heard: {results.pitch.price}. Their spending is assumed, so treat this as a hint "
        f"about what to ask, not as a finding.\n\n{lines}"
    )


def _interview(results: Results) -> str:
    guide = results.interview
    questions = "\n".join(f"{n}. {question}" for n, question in enumerate(guide.questions, 1))
    standard = (
        ""
        if guide.written_by_model
        else "\n\nThese are standard questions, because the model did not write usable ones."
    )
    return (
        f"## Ask 5 real people\n\n"
        f"**Whom to find:** {_plain(guide.whom_to_find)}\n\n"
        f"Ask what they did last time, and do not mention your idea until the end.\n\n"
        f"{questions}{standard}"
    )


def _limits(results: Results) -> str:
    limits = [
        "How many people would buy, at this price or any other.",
        "How common a concern is among real people.",
        "What nobody here thought of. Real people will surprise you.",
        "Concerns tied to religion, caste or community. Baithak leaves these out on purpose, so "
        "ask about things like food rules yourself.",
        "Anything about income. The dataset has none, so spending, payment habits and who decides "
        "are assumptions. Only the base spending figures are official (MOSPI, 2023-24).",
    ]
    if results.sound_alike > TOO_MANY * results.answered:
        limits.append(
            f"How varied opinions are. {of_everyone(results.sound_alike, results)} gave the same "
            f"reasons as someone else, so trust the counts even less than usual."
        )
    return "## What this cannot tell you\n\n" + "\n".join(f"- {limit}" for limit in limits)


def _who_was_asked(results: Results, people: Mapping[int, Person], jobs: JobGroups) -> str:
    heard = "\n".join(f"- {line}" for line in results.pitch.text().splitlines())
    notes = "".join(f"\n\nNote: {note}" for note in results.notes)
    return (
        f"## Who was asked, and what they heard\n\n"
        f"{heard}\n\n{make_up_table(list(people.values()), jobs)}{notes}"
    )


def make_up(people: Sequence[Person], jobs: JobGroups) -> list[tuple[str, str, int, int]]:
    """Counts of each trait: its name, its value, how many in the target and how many outside."""
    traits: tuple[tuple[str, Callable[[Person], str]], ...] = (
        ("Sex", lambda person: person.sex),
        ("Age", lambda person: age_band(person.age)),
        ("Work", lambda person: jobs.by_key[person.job_group].name),
        ("Place", lambda person: person.district),
        (SPENDING, lambda person: person.money.monthly_household_spend_band),
    )
    rows = []
    for name, value_of in traits:
        inside = Counter(value_of(person) for person in people if person.in_target)
        outside = Counter(value_of(person) for person in people if not person.in_target)
        values = sorted(inside | outside, key=lambda v: (-(inside[v] + outside[v]), v))
        if name in IN_ORDER:
            values.sort(key=_first_number)
        rows += [(name, value, inside[value], outside[value]) for value in values]
    return rows


def _first_number(value: str) -> int:
    """Sorts "under ₹5,000" before "₹5,000 to ₹7,500"."""
    number = int(re.sub(r"\D", "", value.split(" to ")[0]))
    return number - value.startswith("under")


def make_up_table(people: Sequence[Person], jobs: JobGroups) -> str:
    inside = sum(person.in_target for person in people)
    lines = [
        f"| | | In the target ({inside}) | Outside it ({len(people) - inside}) |",
        "|---|---|---|---|",
    ]
    last = ""
    for name, value, within, beyond in make_up(people, jobs):
        lines.append(f"| {name if name != last else ''} | {value} | {within} | {beyond} |")
        last = name
    return "\n".join(lines)


def _plain(text: str) -> str:
    return " ".join(text.split())
