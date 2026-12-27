"""Takes names, and hints of religion or caste, out of the persona texts.

The texts are synthetic, but a full name often shows a person's religion or caste. Both texts about
a person mention the same capitalised name, which is how we find it. When we cannot find it we
cannot remove it either, so such a person is described by plain details only.
"""

import re
from collections.abc import Callable

from pydantic import field_validator

from baithak.config import Strict, read_settings

WORD = re.compile("[^\\W\\d_]+(?:['\u2019.-][^\\W\\d_]+)*")

# Commas and the like end a clause, and so do these words, which open the next one.
OPENERS = (
    "jo|jinke|jinka|jinki|jabki|lekin|parantu|halanki|phir bhi|sath hi|saath hi|aur ve|aur unka|"
    "aur unki|aur unke|who|whose|while|yet|but|although|and he|and she|and they"
)
CLAUSE_END = re.compile(rf"\s*[,;:.!?\u2014\u2013]\s+|\s+-\s+|\s+(?=(?:{OPENERS})\b)")
IN_HINGLISH = re.compile(r"\b(?:hain?|karte|karti|apn[aei])\b", re.IGNORECASE)
EDGES = " ,;:.!?\u2014\u2013-"

# Capitalised words that are safe to keep: they say nothing about who somebody is.
SAFE_CAPITALS = """
    ek ve apne apni yeh unka unki unke hindi angrezi english hinglish bollywood hollywood bharat
    bharatiya india indian tv diy excel cnc python crm pos ai cad ms office whatsapp hr gis it qa
    tally erp gps youtube instagram facebook google canva photoshop autocad sip upi sql gst iot led
    cctv plc sap java ui ux sop sops ict hvac iso haccp stem mbbs jee upsc ngo ngos asha ipl cricket
    kabaddi football chess ludo sudoku rummy carrom netflix word microsoft adobe illustrator zoho
    jira selenium matlab spss arduino railway rail bus metro computer engineering mechanical science
    arts business health manager officer guard engineer inspector home fixed deposit fd emi atm b.ed
    b.tech b.com mba ca iti jugaad street food radio club gym yoga
"""
KNOWN = frozenset(SAFE_CAPITALS.split())


class BlockedWords(Strict):
    worship: tuple[str, ...]
    places: tuple[str, ...]
    people: tuple[str, ...]
    beliefs: tuple[str, ...]
    gods: tuple[str, ...]
    festivals: tuple[str, ...]
    songs: tuple[str, ...]
    food: tuple[str, ...]
    names: tuple[str, ...]
    caste: tuple[str, ...]

    @field_validator("*")
    @classmethod
    def _lower_case(cls, words: tuple[str, ...]) -> tuple[str, ...]:
        if bad := [word for word in words if word != word.lower()]:
            raise ValueError(f"write these in lower case: {', '.join(bad)}")
        return words

    def pattern(self, *groups: str) -> re.Pattern[str]:
        """Finds any blocked word, or only those of the given groups."""
        names = groups or tuple(type(self).model_fields)
        words = [word for name in names for word in getattr(self, name)]
        by_letter: dict[str, list[str]] = {}
        for word in sorted(set(words)):
            end = r"\b" if word.endswith("$") else ""
            by_letter.setdefault(word[0], []).append(re.escape(word[1:].removesuffix("$")) + end)
        # Grouped by first letter, which makes the search several times faster.
        groups = [f"{letter}(?:{'|'.join(rest)})" for letter, rest in by_letter.items()]
        return re.compile(rf"\b(?:{'|'.join(groups)})", re.IGNORECASE)


class Cleaner:
    def __init__(self, blocked: BlockedWords, places: frozenset[str]) -> None:
        self._blocked = blocked.pattern()
        self._places = frozenset(place.lower() for place in places)
        self._safe = KNOWN | {word.lower() for place in places for word in WORD.findall(place)}

    def clean(self, about: str | None, work: str | None) -> list[str]:
        """What is left of the two texts, or nothing if the person's name cannot be found."""
        about, work = _tidy(about), _tidy(work)
        # A text that opens in lower case often has the name in lower case too, where the search
        # below would miss it or take another word for it.
        if about[:1].islower() or work[:1].islower():
            return []
        name = self._find_name(about, work)
        if not name:
            return []
        kept = [self._keep_safe_clauses(_without(text, name)) for text in (about, work)]
        return [text for text in kept if len(text) >= 40]

    def _find_name(self, about: str, work: str) -> set[str]:
        """The first group of capitalised words that both texts share and that is not a place."""
        in_work = [set(words) for words in _capitalised(work)]
        for words in _capitalised(about):
            if " ".join(words) in self._places:
                continue
            for other in in_work:
                if (set(words) & other) - KNOWN:
                    return (set(words) | other) - KNOWN
        return set()

    def _keep_safe_clauses(self, text: str) -> str:
        kept: list[str] = []
        joined = False
        at = 0
        for end in [*CLAUSE_END.finditer(text), None]:
            clause = text[at : end.start() if end else len(text)].strip(EDGES)
            if clause and self._is_safe(
                clause, starts=at == 0 or text[at - 2 : at].strip() in ".!?"
            ):
                kept.append(f" {clause}" if joined and kept else f", {clause}" if kept else clause)
                joined = end is not None and not end.group().strip()
            elif clause:
                joined = False
            at = end.end() if end else at
        return "".join(kept)

    def _is_safe(self, clause: str, *, starts: bool) -> bool:
        if self._blocked.search(clause):
            return False
        words = WORD.findall(clause)
        # The first word of a sentence is capitalised anyway, so it says nothing.
        return all(
            part.lower() in self._safe
            for word in words[1 if starts else 0 :]
            if word[0].isupper()
            for part in re.split(r"[-.]", word)
            if part[:1].isupper()
        )


def _tidy(text: str | None) -> str:
    text = re.sub("[\u200b-\u200f\u2060\ufeff]", "", text or "")
    # About 4% of the Hinglish texts kept an English "they" where Hindi says "ve".
    if IN_HINGLISH.search(text):
        text = re.sub(r"\bthey\b", "ve", re.sub(r"\(they\)", "", text, flags=re.I), flags=re.I)
    return re.sub(r"\s+", " ", text.replace("\u2011", "-").replace("\u2010", "-")).strip()


def _capitalised(text: str) -> list[list[str]]:
    """Groups of capitalised words with only spaces between them, in lower case."""
    groups: list[list[str]] = []
    last_end = -1
    for match in WORD.finditer(text):
        if not match.group()[0].isupper():
            continue
        if groups and text[last_end : match.start()] == " ":
            groups[-1].append(match.group().lower())
        else:
            groups.append([match.group().lower()])
        last_end = match.end()
    return groups


def _without(text: str, name: set[str]) -> str:
    longest_first = sorted(name, key=len, reverse=True)
    return re.sub(rf"\b(?:{'|'.join(map(re.escape, longest_first))})\b", "", text, flags=re.I)


def load_blocked_words() -> BlockedWords:
    return read_settings(BlockedWords, "blocked_words.yaml")


def finds_religion(*allowed: str) -> Callable[[str], set[str]]:
    """Finds words about religion, caste and community in a text. Words that the allowed texts use
    themselves are fine, because somebody may be selling Diwali sweets."""
    pattern = load_blocked_words().pattern()

    def words_in(text: str) -> set[str]:
        return {found.group().lower() for found in pattern.finditer(text)}

    own = set().union(*map(words_in, allowed))
    return lambda text: words_in(text) - own
