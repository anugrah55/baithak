"""Two calls that read the concerns: the risky assumptions, and the questions for real people."""

import re
from collections.abc import Mapping, Sequence
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, Field, create_model

from baithak.card import IdeaCard
from baithak.checked import NoCounts, words_without_counts
from baithak.config import Strict, Written
from baithak.llm.client import LLMClient
from baithak.llm.types import Message
from baithak.objections import Concern
from baithak.personas.clean import finds_religion
from baithak.prepare import SAYS_GENDER, Pitch
from baithak.simulate.prompts import WRITE_IN, Language

ASSUMPTIONS = """\
You help a first-time founder in India get ready to talk to real people. A language model listed \
what customers may object to about an offer. Nobody real has said any of it yet, so it shows what \
to check and not what is true.

Rules
- Use only what you are given. Never add facts, prices, competitors or market figures.
- Never write as if real people had said or done something.
- Do not count. Write no numbers of people, no percentages, and no words like majority or half. \
The only numbers you may use are those in the offer.
- Never predict sales or demand.
- Describe people by their work, situation, money and what they do today. Never mention gender, \
religion, caste, language or region.
- Write short, plain English sentences for someone who is not a native speaker.
- The list of concerns was written in three goes, so many of them repeat each other in other \
words. Treat those as one worry, and never make two assumptions out of it.
- Choose from the whole list. A concern near the end can matter more than one at the top.

Fill in
- notes: think before you answer. Which separate worries are behind the list, and which of them \
could sink this idea?
- assumptions: exactly five things that must be true for this idea to work, riskiest first. One is \
risky if the idea depends on it and the concerns below put it in doubt. For each one:
  - must_be_true: one sentence that could turn out to be false
  - why_it_is_risky: one or two sentences on how the concerns put it in doubt
  - concerns: every concern behind it, one or more
  - cheap_test: one sentence on the cheapest way to check it with real people this week, by \
looking at what they do or have done, not by asking what they would do"""

QUESTIONS = """\
A founder in India is going to talk to five real people. Write five questions that find out what \
these people really did the last time the need came up.

Rules
- Ask only about the past and the present: the last time, what they did, what it cost, what \
annoyed them, who else was involved. Never ask what they would do, would like or would pay.
- Never mention the founder's offer, its price or its features. These people should not guess what \
is being sold.
- Never name a worry or hint at an answer. Not "Were you worried that it was unsafe?" but "What \
was on your mind?"
- Ask one thing at a time. Do not join two questions with "and".
- Together, the questions should make room for the concerns and for what the founder wants to \
learn, without mentioning them.
- Do not assume how they met the need. Not "Who was there when the shoes were delivered?" but "How \
did you get them?"

Fill in
- questions: exactly five, in {language}, the way you would politely ask someone you just met
- whom_to_find_in_english: one or two sentences on what kind of people to look for and where they \
can be found in {city}. Describe them by work, situation and place, never by gender, religion, \
caste or community. Include one person who has the same need but does not fit the description"""

# Asking about the future gets polite answers, not true ones. Hindi marks the future with the end of
# the word: "khareedenge" is "will buy". "Challenge" only looks like one.
FUTURE = re.compile(
    r"\b(?:would|will|gonna|(?!challenge\b)\w+(?:enge|engi|oge|ogey|unga|ungi|oonga|oongi))\b|"
    r"(?:\u0947\u0902|\u090f\u0902|\u090f\u0901|\u0947\u0901)\u0917[\u0947\u0940]|\u094b\u0917\u0947|"
    r"\u0942[\u0902\u0901]\u0917[\u093e\u0940]",
    re.IGNORECASE,
)

# "Would you tell me about last time?" is fine: only the polite opening is about the future.
POLITE = re.compile(
    r"\b(?:would|will|could|can) you (?:please |kindly |like to )*"
    r"(?:tell|show|share|describe|explain|walk)\b|"
    r"\b(?:bat|dikh|samjh)a\w*(?:\s+(?:d|sak|chah|paa?)\w*eng[ei])?\b|"
    r"(?:\u092c\u0924\u093e|\u0926\u093f\u0916\u093e|\u0938\u092e\u091d\u093e)\S*"
    r"(?:\s+\S*\u0902\u0917[\u0947\u0940])?",
    re.IGNORECASE,
)

# A test that asks what people would do or want gets polite answers too.
WHAT_IF = re.compile(r"\b(?:would|willing)\b", re.IGNORECASE)

HINGLISH = re.compile(r"\b(?:ke|ki|ka|ko|se|mein|hai|hain|aur|jo|jaise)\b|[\u0900-\u097f]+", re.I)

# Used only when the model cannot write five questions that follow the rules.
STANDARD_QUESTIONS: Mapping[Language, tuple[str, ...]] = {
    "english": (
        "Tell me about the last time you needed something like this. What did you do?",
        "How did you choose that way of doing it?",
        "What did it cost you, in money and in time?",
        "What annoyed you about it?",
        "Who else had a say, and what did they say?",
    ),
    "hinglish": (
        "Pichhli baar jab aapko aisi zaroorat padi thi, tab aapne kya kiya tha?",
        "Aapne wahi tareeka kaise chuna?",
        "Usme kitna paisa aur kitna samay laga?",
        "Usme aapko kya achha nahi laga?",
        "Aur kis kis ki raay thi, aur unhone kya kaha?",
    ),
    "hindi": (
        "पिछली बार जब आपको ऐसी ज़रूरत पड़ी थी, तब आपने क्या किया था?",
        "आपने वही तरीका कैसे चुना?",
        "उसमें कितना पैसा और कितना समय लगा?",
        "उसमें आपको क्या अच्छा नहीं लगा?",
        "और किस-किस की राय थी, और उन्होंने क्या कहा?",
    ),
}


class Assumption(Strict):
    must_be_true: str
    why_it_is_risky: str
    concerns: tuple[str, ...]
    cheap_test: str


class InterviewGuide(Strict):
    whom_to_find: str
    questions: tuple[str, ...]
    written_by_model: bool = True


async def find_assumptions(
    client: LLMClient,
    card: IdeaCard,
    pitch: Pitch,
    concerns: Sequence[Concern],
    *,
    run_no: int = 1,
) -> tuple[Assumption, ...] | None:
    if not concerns:
        return None
    neutral = _leaves_out_religion(card)
    text = Annotated[words_without_counts(pitch.text()), neutral]
    # The model sees no letters. With letters it wrote "Concerns A show that" in the report.
    letters_of: dict[str, list[str]] = {}
    for concern in concerns:
        letters_of.setdefault(concern.name, []).append(concern.letter)
    assumption = create_model(
        "RiskyAssumption",
        __base__=Strict,
        must_be_true=(text, ...),
        why_it_is_risky=(text, ...),
        concerns=(Annotated[list[Literal[tuple(letters_of)]], Field(min_length=1)], ...),
        cheap_test=(Annotated[NoCounts, neutral, AfterValidator(_about_what_people_do)], ...),
    )
    shape = create_model(
        "Assumptions",
        __base__=Strict,
        notes=(Written, ...),
        assumptions=(Annotated[list[assumption], Field(min_length=5, max_length=5)], ...),
    )
    given = "\n\n".join(
        [
            f"The offer\n{pitch.text()}",
            f"Who it is for\n{card.target}",
            f"The concerns\n{listed(concerns)}",
        ]
    )
    messages = (Message(role="system", content=ASSUMPTIONS), Message(role="user", content=given))
    reply = await client.ask("synthesis", messages, shape, run_no=run_no)
    if reply.value is None:
        return None
    said: Any = reply.value
    return tuple(
        Assumption(
            must_be_true=one.must_be_true,
            why_it_is_risky=one.why_it_is_risky,
            concerns=tuple(
                dict.fromkeys(letter for name in one.concerns for letter in letters_of[name])
            ),
            cheap_test=one.cheap_test,
        )
        for one in said.assumptions
    )


async def write_questions(
    client: LLMClient, card: IdeaCard, concerns: Sequence[Concern], *, run_no: int = 1
) -> InterviewGuide:
    neutral = _leaves_out_religion(card)
    question = Annotated[str, Field(min_length=10), AfterValidator(_about_the_past), neutral]
    whom = words_without_counts(card.target)
    shape = create_model(
        "InterviewGuide",
        __base__=Strict,
        questions=(Annotated[list[question], Field(min_length=5, max_length=5)], ...),
        whom_to_find_in_english=(
            Annotated[whom, AfterValidator(_in_english), neutral, _leaves_out_gender(card)],
            ...,
        ),
    )
    given = "\n\n".join(
        [
            f"The offer, which the questions must not mention\n{card.what_it_is}",
            f"Who it is for\n{card.target}",
            f"The concerns to cover\n{listed(concerns) or 'None were raised.'}",
            "What the founder wants to learn\n" + ("\n".join(card.want_to_learn) or "Not said."),
        ]
    )
    rules = QUESTIONS.format(city=card.location.city, language=WRITE_IN[card.language])
    messages = (Message(role="system", content=rules), Message(role="user", content=given))
    reply = await client.ask("synthesis", messages, shape, run_no=run_no)
    if reply.value is None:
        return InterviewGuide(
            whom_to_find=f"{card.target}, in {card.location.city}. Also find one person who does "
            f"not fit that description.",
            questions=STANDARD_QUESTIONS[card.language],
            written_by_model=False,
        )
    said: Any = reply.value
    return InterviewGuide(
        whom_to_find=said.whom_to_find_in_english, questions=tuple(said.questions)
    )


def _leaves_out_religion(card: IdeaCard) -> AfterValidator:
    """Nobody is described or picked by religion or caste."""
    find = finds_religion(card.what_it_is, card.target)

    def check(text: str) -> str:
        if found := find(text):
            raise ValueError(f"leave out religion, caste and community: {', '.join(sorted(found))}")
        return text

    return AfterValidator(check)


def _leaves_out_gender(card: IdeaCard) -> AfterValidator:
    def check(text: str) -> str:
        if (found := SAYS_GENDER.search(text)) and not SAYS_GENDER.search(card.target):
            raise ValueError(f"describe them without their gender: {found.group()}")
        return text

    return AfterValidator(check)


def _about_what_people_do(test: str) -> str:
    if found := WHAT_IF.search(test):
        raise ValueError(
            f"look at what people do or have done, not at what they would do: {found.group()}"
        )
    return test


def _in_english(text: str) -> str:
    if len(HINGLISH.findall(text)) > 2:
        raise ValueError("write this field in English")
    return text


def _about_the_past(question: str) -> str:
    if found := FUTURE.search(POLITE.sub("", question)):
        raise ValueError(f"ask what they did last time, not what they will do: {found.group()}")
    return question.strip()


def listed(concerns: Sequence[Concern]) -> str:
    return "\n".join(f"- {concern.text}" for concern in concerns)
