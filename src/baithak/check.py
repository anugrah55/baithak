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


class NeutralPitch(Strict):
    pitch: str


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


STEPS = (
    Step(
        label="Reaction",
        job="reaction",
        messages=reaction_messages(PITCH, OFFICE, "hinglish"),
        reply_type=Reaction,
        likely_output_tokens=350,
    ),
    Step(
        label="Reaction, same start",
        job="reaction",
        messages=reaction_messages(PITCH, SHOP, "hinglish"),
        reply_type=Reaction,
        likely_output_tokens=350,
    ),
    Step(
        label="Backup, reasoning off",
        job="reaction_backup",
        messages=reaction_messages(PITCH, OFFICE, "hinglish"),
        reply_type=Reaction,
        likely_output_tokens=350,
    ),
    Step(
        label="Rewrite, low reasoning",
        job="synthesis",
        messages=(
            Message(
                role="user",
                content="Rewrite this product description in plain, neutral words. Keep every fact "
                f"and number. Add nothing and praise nothing.\n\n{PITCH}",
            ),
        ),
        reply_type=NeutralPitch,
        likely_output_tokens=800,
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
                outcome=reply.problem or "ok",
                ok=reply.problem is None,
                value=reply.value,
                text=reply.text,
                usage=reply.usage,
                rupees=reply.rupees,
            )
        )
    return results


def findings(settings: Config, results: Sequence[Result]) -> list[str]:
    """What the four calls showed, in plain sentences."""
    reaction, same_start, backup, _ = results
    return [
        _structured_output(reaction, backup),
        _reasoning(backup),
        _caching(same_start),
        _text_length(settings, reaction),
    ]


def _structured_output(reaction: Result, backup: Result) -> str:
    if reaction.ok:
        return f"Structured output works on {reaction.model}."
    advice = (
        f"It works on {backup.model} with reasoning off, so use the reaction_backup settings."
        if backup.ok
        else "The backup failed too."
    )
    return f"Structured output FAILED on {reaction.model}: {reaction.outcome} {advice}"


def _reasoning(backup: Result) -> str:
    count = backup.usage.reasoning_tokens if backup.usage else None
    if count is None:
        return f"Reasoning off on {backup.model}: Sarvam did not report a count, so unconfirmed."
    if count:
        return f"Reasoning is NOT off on {backup.model}: it used {count:,} reasoning tokens."
    return f"Reasoning is off on {backup.model}: 0 reasoning tokens."


def _caching(second: Result) -> str:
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
        f"Characters per token: {sent / reaction.usage.input_tokens:.1f} for the prompt and "
        f"{len(reaction.text) / reaction.usage.output_tokens:.1f} for the reply. "
        f"Estimates assume {assumed}."
    )
