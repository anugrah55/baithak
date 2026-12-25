"""A few small real calls that show whether the key, the models and the settings work.

These are technical checks. Their answers are not findings about any idea.
"""

from collections.abc import Sequence
from decimal import Decimal

from pydantic import BaseModel

from baithak.config import Config, Strict
from baithak.errors import ProviderError
from baithak.llm.client import LLMClient
from baithak.llm.cost import PlannedCalls
from baithak.llm.types import Message, Usage
from baithak.simulate.prompts import reaction_messages
from baithak.simulate.schema import Reaction

# The fictional example from the build brief.
PITCH = """\
What it is: Home-cooked lunch tiffin delivered to the office, Monday to Saturday
Price: ₹2,600 per month
Where: Indore, Madhya Pradesh
How to get it: order on WhatsApp, pay by UPI"""

OFFICE = "An adult who lives in Indore and works in an office. Nothing else is known."
SHOP = "An adult who lives in Indore and works in a shop. Nothing else is known."

STOP_AT_ONCE = {402, 403, None}  # out of credit, bad key, cannot reach Sarvam

PLAIN_WORDS = {
    "cut_off": "the reply was cut off.",
    "filtered": "the reply was blocked by a content filter.",
    "empty": "the reply was empty.",
    "not_json": "the reply was not valid JSON.",
    "wrong_shape": "the reply left something out or did not fit the format.",
}


class Step(Strict):
    label: str
    job: str
    messages: tuple[Message, ...]
    reply_type: type[BaseModel]
    likely_output_tokens: int


class Result(BaseModel):
    step: Step
    model: str
    outcome: str
    ok: bool
    value: BaseModel | None = None
    text: str = ""
    usage: Usage | None = None
    rupees: Decimal = Decimal(0)
    tries: int = 1
    has_reasoning_text: bool = False

    @property
    def no_answer(self) -> bool:
        """The call itself failed, so it says nothing about the model."""
        return self.usage is None and not self.text


OFFICE_WORKER = reaction_messages(PITCH, OFFICE, "hinglish")

STEPS = (
    Step(
        label="Reaction",
        job="reaction",
        messages=OFFICE_WORKER,
        reply_type=Reaction,
        likely_output_tokens=400,
    ),
    Step(
        label="Reaction, same start",
        job="reaction",
        messages=reaction_messages(PITCH, SHOP, "hinglish"),
        reply_type=Reaction,
        likely_output_tokens=400,
    ),
    Step(
        label="Backup, reasoning off",
        job="reaction_backup",
        messages=OFFICE_WORKER,
        reply_type=Reaction,
        likely_output_tokens=400,
    ),
)


def planned_calls(settings: Config, steps: Sequence[Step] = STEPS) -> list[PlannedCalls]:
    return [
        PlannedCalls(
            model=settings.models.jobs[step.job].model,
            input_chars=sum(len(message.content) for message in step.messages),
            output_tokens=step.likely_output_tokens,
        )
        for step in steps
    ]


async def run_steps(client: LLMClient, steps: Sequence[Step] = STEPS) -> list[Result]:
    """One at a time, so the second call can reuse what the first one put in Sarvam's cache."""
    results = []
    for step in steps:
        model = client.models.jobs[step.job].model
        try:
            reply = await client.ask(step.job, step.messages, step.reply_type)
        except ProviderError as error:
            if error.status in STOP_AT_ONCE:
                raise
            results.append(Result(step=step, model=model, outcome=str(error), ok=False))
            continue
        results.append(
            Result(
                step=step,
                model=model,
                outcome=PLAIN_WORDS[reply.problem] if reply.problem else "ok",
                ok=reply.problem is None,
                value=reply.value,
                text=reply.text,
                usage=reply.usage,
                rupees=reply.rupees,
                tries=reply.tries,
                has_reasoning_text=reply.has_reasoning_text,
            )
        )
    return results


def findings(settings: Config, results: Sequence[Result]) -> list[str]:
    """What the three calls showed, in plain sentences."""
    reaction, same_start, backup = results
    return [
        _structured_output(reaction) + _advice(reaction, backup),
        _structured_output(backup),
        _reasoning(backup),
        _caching(same_start),
        _text_length(settings, reaction),
    ]


def _structured_output(result: Result) -> str:
    if not result.ok:
        return f"Structured output FAILED on {result.model}: {result.outcome}"
    if result.tries > 1:
        return f"Structured output on {result.model} is shaky: it needed a second try."
    return f"Structured output works on {result.model}."


def _advice(reaction: Result, backup: Result) -> str:
    if reaction.ok:
        return ""
    if backup.ok:
        return f" It works on {backup.model}, so use the reaction_backup settings."
    return " The backup failed too."


def _reasoning(backup: Result) -> str:
    """Sarvam's counter can be trusted: with reasoning on, it showed 4,095 (see DECISIONS.md)."""
    if backup.no_answer:
        return f"Reasoning off on {backup.model}: not tested, because that call failed."
    count = backup.usage.reasoning_tokens if backup.usage else None
    if count or backup.has_reasoning_text:
        used = f"{count:,} reasoning tokens" if count else "some reasoning text"
        return f"Reasoning is NOT off on {backup.model}: the reply came with {used}."
    if count is None:
        return f"Reasoning off on {backup.model}: Sarvam did not say how much was used."
    return f"Reasoning is off on {backup.model}: the reply used none."


def _caching(second: Result) -> str:
    if second.no_answer:
        return "Input caching: not tested, because the second call failed."
    cached = second.usage.cached_tokens if second.usage else None
    if not cached:
        return "Input caching: not seen on the second call, so estimates should not count on it."
    total = second.usage.input_tokens
    return f"Input caching works: {cached:,} of {total:,} input tokens came from the cache."


def _text_length(settings: Config, reaction: Result) -> str:
    assumed = settings.prices.chars_per_token
    if not (reaction.usage and reaction.usage.output_tokens and reaction.usage.input_tokens):
        return f"Characters per token: not measured. Estimates still assume {assumed}."
    sent = sum(len(message.content) for message in reaction.step.messages)
    return (
        f"Characters per token: {sent / reaction.usage.input_tokens:.1f} for the prompt, which is "
        f"mostly English, and {len(reaction.text) / reaction.usage.output_tokens:.1f} for the "
        f"Hinglish reply. "
        f"Estimates assume {assumed}."
    )
