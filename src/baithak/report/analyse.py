"""Two calls that read the answers: the risky assumptions, and the questions for real people."""

import re
from collections.abc import Mapping, Sequence
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, Field, create_model

from baithak.card import IdeaCard
from baithak.checked import NoCounts, hide_numbers, words_without_counts
from baithak.config import Strict
from baithak.llm.client import LLMClient
from baithak.llm.types import Message
from baithak.personas.clean import load_blocked_words
from baithak.personas.describe import DECIDES, PAYS, WATCHES_PRICES, Person
from baithak.prepare import SAYS_GENDER, Pitch
from baithak.simulate.group import Theme
from baithak.simulate.prompts import WRITE_IN, Language
from baithak.simulate.react import Answer

ANALYSIS = """\
You help a first-time founder in India read a rehearsal. A language model played different people, \
who heard an offer and said what puts them off. This is practice before the founder talks to real \
people. It does not show what real people want or do.

Rules
- Use only what you are given. Never add facts, prices, competitors or market figures.
- Do not count. Write no numbers of people, no percentages, and no words like majority or half. \
The only numbers you may use are those in the offer. Never quote anyone's age or spending.
- Never predict sales or demand.
- Describe people by their work, situation, money and what they do today. Never mention gender, \
religion, caste, language or region.
- Write short, plain English sentences for someone who is not a native speaker.

Fill in
- assumptions: exactly five things that must be true for this idea to work, riskiest first. One is \
risky if the idea depends on it and the concerns below put it in doubt. For each one:
  - must_be_true: one sentence that could turn out to be false
  - why_it_is_risky: one or two sentences on what these simulated people said
  - concerns: the concerns behind it, one or more
  - cheap_test: one sentence on the cheapest way to check it with real people this week, by \
looking at what they do or have done, not by asking what they would do
- leaned_in: two to four sentences on the people listed as open to it. What do their situations \
have in common, and what drew them? Describe the group, not one person after another.
- held_back: the same for the people listed as not open to it. What stopped them?"""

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


class Analysis(Strict):
    assumptions: tuple[Assumption, ...]
    leaned_in: str
    held_back: str


class InterviewGuide(Strict):
    whom_to_find: str
    questions: tuple[str, ...]
    written_by_model: bool = True


async def analyse(
    client: LLMClient,
    card: IdeaCard,
    pitch: Pitch,
    themes: Sequence[Theme],
    people: Mapping[int, Person],
    answers: Sequence[Answer],
    *,
    run_no: int = 1,
) -> Analysis | None:
    if not themes:
        return None
    neutral = _leaves_out_religion(card)
    text = Annotated[words_without_counts(pitch.text()), neutral]
    # The full name, not only the letter: a model that slips by one letter cites the wrong concern.
    letter_of = {f"{theme.letter}. {theme.name}": theme.letter for theme in themes}
    assumption = create_model(
        "RiskyAssumption",
        __base__=Strict,
        must_be_true=(text, ...),
        why_it_is_risky=(text, ...),
        concerns=(Annotated[list[Literal[tuple(letter_of)]], Field(min_length=1)], ...),
        cheap_test=(Annotated[NoCounts, neutral], ...),
    )
    shape = create_model(
        "Analysis",
        __base__=Strict,
        assumptions=(Annotated[list[assumption], Field(min_length=5, max_length=5)], ...),
        leaned_in=(text, ...),
        held_back=(text, ...),
    )
    given = "\n\n".join(
        [
            f"The offer\n{pitch.text()}",
            f"Who it is for\n{card.target}",
            f"The concerns, most common first\n{listed(themes)}",
            f"Open to it: they said yes or maybe\n"
            f"{_said_by(people, answers, pitch, 'yes', 'maybe')}",
            f"Not open to it: they said no\n{_said_by(people, answers, pitch, 'no')}",
        ]
    )
    messages = (Message(role="system", content=ANALYSIS), Message(role="user", content=given))
    reply = await client.ask("synthesis", messages, shape, run_no=run_no)
    if reply.value is None:
        return None
    said = reply.value.model_dump()
    for one in said["assumptions"]:
        one["concerns"] = tuple(dict.fromkeys(letter_of[name] for name in one["concerns"]))
    return Analysis.model_validate(said)


async def write_questions(
    client: LLMClient, card: IdeaCard, themes: Sequence[Theme], *, run_no: int = 1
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
            f"The concerns to cover\n{listed(themes[:10]) or 'None were raised.'}",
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
    """Nobody is described or picked by religion or caste. Words from the card itself are fine,
    because somebody may be selling Diwali sweets."""
    blocked = load_blocked_words().pattern()

    def found_in(text: str) -> set[str]:
        return {found.group().lower() for found in blocked.finditer(text)}

    own = found_in(f"{card.what_it_is} {card.target}")

    def check(text: str) -> str:
        if found := found_in(text) - own:
            raise ValueError(f"leave out religion, caste and community: {', '.join(sorted(found))}")
        return text

    return AfterValidator(check)


def _leaves_out_gender(card: IdeaCard) -> AfterValidator:
    def check(text: str) -> str:
        if (found := SAYS_GENDER.search(text)) and not SAYS_GENDER.search(card.target):
            raise ValueError(f"describe them without their gender: {found.group()}")
        return text

    return AfterValidator(check)


def _in_english(text: str) -> str:
    if len(HINGLISH.findall(text)) > 2:
        raise ValueError("write this field in English")
    return text


def _about_the_past(question: str) -> str:
    if found := FUTURE.search(POLITE.sub("", question)):
        raise ValueError(f"ask what they did last time, not what they will do: {found.group()}")
    return question.strip()


def listed(themes: Sequence[Theme]) -> str:
    return "\n".join(f"{theme.letter}. {theme.name}: {theme.concern}" for theme in themes)


def _said_by(
    people: Mapping[int, Person], answers: Sequence[Answer], pitch: Pitch, *choices: str
) -> str:
    lines = [
        _one_line(people[answer.person], answer, pitch)
        for answer in answers
        if answer.reaction and answer.reaction.would_consider in choices
    ]
    return "\n".join(lines) or "- nobody"


def _one_line(person: Person, answer: Answer, pitch: Pitch) -> str:
    """One person for the model to read. Gender is left out, so it cannot be used. So are amounts
    of money that are not in the offer, because "they would pay ₹1,800" would be a forecast."""
    money, said = person.money, answer.reaction
    who = (
        f"{'In the target' if person.in_target else 'Outside the target'}. {person.age}, "
        f"{person.job}, household of {money.household_size}. "
        f"{WATCHES_PRICES[money.price_sensitivity]} "
        f"{PAYS[money.usual_payment]} {DECIDES[money.who_decides]}"
    )
    words = (
        f"Today: {said.today_i} Reaction: {said.first_reaction} "
        f"Could change their mind: {said.what_would_change_my_mind or 'nothing'}"
    )
    return f"- {who} {hide_numbers(words, pitch.text())}"
