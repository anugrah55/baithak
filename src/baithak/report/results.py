"""Everything a run found, in one shape."""

from datetime import date
from typing import Literal

from baithak.card import IdeaCard
from baithak.config import Strict
from baithak.objections import Concern
from baithak.prepare import Pitch
from baithak.report.analyse import Assumption, InterviewGuide

WARNING = (
    "Simulated. A language model wrote everything here, and nobody real was asked. This is not "
    "market research, and none of it may be used as a testimonial or review."
)


class Results(Strict):
    simulated: Literal[True] = True
    warning: str = WARNING
    card: IdeaCard
    pitch: Pitch
    run_no: int
    made_on: date
    written_by: str  # the model
    left_out: int  # lines about religion or caste that are not here
    merged: bool  # if False, nothing is grouped, so a concern may be here once for every list
    concerns: tuple[Concern, ...]  # together they have every line the model wrote
    assumptions: tuple[Assumption, ...] | None
    interview: InterviewGuide
    rupees_with_gst: float
    reused_rupees_with_gst: float
