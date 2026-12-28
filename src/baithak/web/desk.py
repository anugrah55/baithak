"""Does the paid work of the web app: one piece at a time, while the page shows how far it is."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from decimal import Decimal

from baithak import config, spending
from baithak.errors import BaithakError, BudgetExceeded, Busy
from baithak.prepare import Pitch, write_pitch
from baithak.rehearse import planned_calls, rehearse
from baithak.web.ideas import Idea

Say = Callable[[str], None]
Work = Callable[[Say], Awaitable[None]]

UNKNOWN = "Something went wrong inside Baithak. The window where you started it shows the details."


@dataclass
class Job:
    idea_id: str
    task: asyncio.Task[None] | None = None
    said: list[str] = field(default_factory=list)
    problem: str = ""

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()


class Desk:
    def __init__(self, cap: Decimal) -> None:
        self.cap = cap  # the most one piece of work may cost, in rupees with GST
        self.job: Job | None = None

    def running(self, idea: Idea) -> Job | None:
        """The work on this idea, if it is still going on."""
        job = self.job
        return job if job and job.running and job.idea_id == idea.id else None

    def problem(self, idea: Idea) -> str:
        """Why the last work stopped, if it was on this idea."""
        return self.job.problem if self.job and self.job.idea_id == idea.id else ""

    def find_wording(self, idea: Idea) -> None:
        async def work(say: Say) -> None:
            say("Putting your idea in plain words, without praise.")
            pitch = await spending.spend(
                config.load_config(),
                self.cap,
                idea.folder,
                lambda client: write_pitch(client, idea.card),
                saved_replies=idea.saved_replies,
            )
            idea.save_pitch(pitch)

        self._start(idea, work)

    def make_report(self, idea: Idea, pitch: Pitch) -> None:
        async def work(say: Say) -> None:
            settings = config.load_config()
            if spending.likely_cost(settings, planned_calls(settings, pitch)) > self.cap:
                raise BudgetExceeded(
                    "A report would cost more than your limit. To allow more, start Baithak with a "
                    "higher --max-cost."
                )
            folder = idea.new_run()
            await spending.spend(
                settings,
                self.cap,
                folder,
                lambda client: rehearse(client, idea.card, pitch, folder, say=say),
                saved_replies=idea.saved_replies,
            )

        self._start(idea, work)

    async def close(self) -> None:
        """Baithak is being closed. Replies that were paid for are saved already."""
        if self.job and self.job.task:
            self.job.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.job.task

    def _start(self, idea: Idea, work: Work) -> None:
        if self.job and self.job.running:
            raise Busy("Baithak does one thing at a time, and it is still working on another idea.")
        job = Job(idea.id)
        # The job holds on to its task, because Python may otherwise throw a running task away.
        job.task = asyncio.create_task(self._do(job, work))
        self.job = job

    async def _do(self, job: Job, work: Work) -> None:
        try:
            await work(job.said.append)
        except BaithakError as error:
            job.problem = str(error)
        except Exception:
            logging.getLogger(__name__).exception("The work on idea %s failed", job.idea_id)
            job.problem = UNKNOWN
