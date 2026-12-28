"""Writes the results as a Markdown report a founder can read."""

from baithak.objections import LISTS, TOP
from baithak.report.results import Results

LIMITS = """\
## What this cannot tell you

- How many people would buy, at this price or any other.
- How common or serious a concern is among real people.
- What the model did not think of. Real people will surprise you.
- Concerns tied to religion, caste or community. Baithak leaves these out on purpose, so ask about \
things like food rules yourself."""


def write_report(results: Results) -> str:
    parts = [
        f"# {results.card.name}: what to check with real people",
        _banner(results),
        _assumptions(results),
        _concerns(results),
        _interview(results),
        LIMITS,
        _what_the_model_heard(results),
    ]
    return "\n\n".join(parts) + "\n"


def _banner(results: Results) -> str:
    cost = f"This run cost ₹{results.rupees_with_gst:.2f} with GST"
    if results.reused_rupees_with_gst:
        cost += f" and reused saved replies worth ₹{results.reused_rupees_with_gst:.2f}"
    return (
        f"> **SIMULATED. This is not market research.**\n"
        f"> A language model ({results.written_by}) wrote everything below, on "
        f"{results.made_on:%d %B %Y}, as run {results.run_no}. Nobody real was asked. {cost}.\n"
        f"> Use this to decide what to ask real people. It cannot tell you what they will say."
    )


def _assumptions(results: Results) -> str:
    heading = "## Five risky assumptions to test first"
    if results.assumptions is None:
        return f"{heading}\n\nThe model gave no usable list. Start from the concerns below."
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
    return f"{heading}\n\n" + "\n".join(items)


def _concerns(results: Results) -> str:
    intro = (
        f"We asked the model {LISTS} times for the {TOP} likeliest objections, likeliest first. It "
        f"never saw its earlier lists, so some lines repeat each other in other words. Here is "
        f"every line. What was high on a list comes first, and lines with similar words stand "
        f"together. That a worry comes up again does not mean that it is common or serious."
    )
    lines = [f"- **{one.letter}. {one.name}.** {_plain(one.concern)}" for one in results.concerns]
    if results.left_out:
        lines.append(
            f"\nLeft out because they bring up religion, caste or community: {results.left_out} "
            f"of the {LISTS * TOP} lines."
        )
    return "\n\n".join(["## What may put people off [simulated]", intro, "\n".join(lines)])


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


def _what_the_model_heard(results: Results) -> str:
    heard = "\n".join(f"- {line}" for line in results.pitch.text().splitlines())
    return f"## What the model was told\n\n{heard}\n- Who it is for: {results.card.target}"


def _plain(text: str) -> str:
    return " ".join(text.split())
