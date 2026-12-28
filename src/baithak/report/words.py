"""The fixed words of a report. The text file and the web page both take them from here, so the
label, the headings and the limits are the same in both."""

from baithak.objections import LISTS, TOP
from baithak.report.results import Results

SIMULATED = "SIMULATED. This is not market research."
USE = "Use this to decide what to ask real people. It cannot tell you what they will say."

ASSUMPTIONS = "Five risky assumptions to test first"
NO_ASSUMPTIONS = "The model gave no usable list. Start from the concerns below."
CONCERNS = "What may put people off"
ABOUT_THE_LISTS = (
    f"We asked the model {LISTS} times for the {TOP} likeliest objections, likeliest first. It "
    f"never saw its earlier lists, so some lines repeat each other in other words. Here is every "
    f"line. What was high on a list comes first, and lines with similar words stand together. That "
    f"a worry comes up again does not mean that it is common or serious."
)
ASK = "Ask 5 real people"
HOW_TO_ASK = "Ask what they did last time, and do not mention your idea until the end."
STANDARD = "These are standard questions, because the model did not write usable ones."
AI_WROTE_THEM = (
    "An AI suggested whom to find and wrote the five questions. Skip anything that does not fit."
)
TOLD = "What the model was told"

LIMITS_TITLE = "What this cannot tell you"
LIMITS = (
    "How many people would buy, at this price or any other.",
    "How common or serious a concern is among real people.",
    "What the model did not think of. Real people will surprise you.",
    "Concerns tied to religion, caste or community. Baithak leaves these out on purpose, so ask "
    "about things like food rules yourself.",
)


def who_wrote_it(results: Results) -> str:
    cost = f"This run cost ₹{results.rupees_with_gst:.2f} with GST"
    if results.reused_rupees_with_gst:
        cost += f" and reused saved replies worth ₹{results.reused_rupees_with_gst:.2f}"
    return (
        f"A language model ({results.written_by}) wrote everything below, on "
        f"{results.made_on:%d %B %Y}, as run {results.run_no}. Nobody real was asked. {cost}."
    )


def left_out(results: Results) -> str:
    """Empty if nothing was left out."""
    if not results.left_out:
        return ""
    return (
        f"Left out because they bring up religion, caste or community: {results.left_out} of the "
        f"{LISTS * TOP} lines."
    )


def told(results: Results) -> list[str]:
    return [*results.pitch.text().splitlines(), f"Who it is for: {results.card.target}"]
