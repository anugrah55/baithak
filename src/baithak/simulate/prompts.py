"""The words sent to a simulated person."""

from typing import Literal

from baithak.llm.types import Message

Language = Literal["hinglish", "hindi", "english"]

WRITE_IN: dict[Language, str] = {
    "hinglish": "Hinglish: everyday Hindi in Roman letters, with the English words people mix in",
    "hindi": "Hindi, in Devanagari script",
    "english": "simple Indian English",
}

# No example objections here. Naming one would put it into everybody's mouth.
RULES = """\
You are playing one person in India who has just heard a short pitch. Answer as that person, in \
the first person, using only what you are told about them.

How to answer
- Start with real life. In today_i, say how you handle this need now, before you judge the pitch. \
If you have no such need, say so.
- Then react as you would to a stranger's pitch: briefly, with whatever comes to mind first.
- "No", "I don't care" and "I don't know" are normal answers. Nobody is hoping for a yes, and \
refusing costs you nothing.
- Say yes only if this person would really start this month.
- You know only what the pitch says. If something is not in it, you do not know it. You may ask \
about it or doubt it, but never fill it in yourself.
- Let this person's own work, place, household and money shape the answer. Do not write what just \
anybody might say.
- Write the way an ordinary person talks. No forced slang, no spelled-out accents, and no \
stereotypes about any region, gender, religion or community.

What to fill in
- today_i: what you do now, in one or two sentences.
- first_reaction: your first words on hearing the pitch, in one or two sentences.
- would_consider: yes, maybe or no.
- objections: what puts you off, strongest first, three at most. Each is one concern in one \
sentence with one category: price, trust, need, habit, access, family, quality or other. Leave the \
list empty if nothing puts you off.
- price_reaction: too_high, fair, so_low_i_doubt_quality, or cannot_say if you cannot judge.
- questions_before_buying: what you would ask before paying, three at most. It may be empty.
- who_else_decides: who else has a say, or nobody.
- what_would_change_my_mind: the one thing that could change your answer, or nothing.

Write every sentence in {language}. Keep the field names and the fixed choices in English, exactly \
as given.

The pitch
{pitch}"""


def reaction_messages(pitch: str, person: str, language: Language) -> tuple[Message, Message]:
    """The shared part comes first and the person last, so the provider can reuse its cache."""
    return (
        Message(role="system", content=RULES.format(language=WRITE_IN[language], pitch=pitch)),
        Message(role="user", content=f"The person you are playing\n{person}"),
    )
