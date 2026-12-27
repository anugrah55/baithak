"""A made-up people dataset and a scripted crowd. Every text says FAKE, so nobody can mistake it
for a finding."""

import csv
import json
import random
import re
from pathlib import Path

import duckdb

from baithak.llm.fake import fake_reply
from baithak.llm.types import CallRequest, Usage

DETAILS = ("chai", "dost", "ghar", "kaam", "roti", "bus", "subah", "shaam", "paisa", "samay")

# What the crowd can object to: a word that marks the concern, its category and its weight.
CONCERNS = {
    "daam": ("price", 9),
    "chhutti": ("price", 7),
    "swaad": ("quality", 6),
    "safai": ("trust", 5),
    "deri": ("access", 5),
    "advance": ("trust", 4),
    "canteen": ("habit", 4),
    "zaroorat": ("need", 4),
    "teekha": ("quality", 3),
    "badlav": ("quality", 3),
    "sunday": ("access", 2),
    "patni": ("family", 2),
    "whatsapp": ("access", 1),
}


def crowd(request: CallRequest):
    """Answers every kind of request a rehearsal makes, the same way each time."""
    user = request.messages[1].content
    answer = ANSWERS[request.reply_name](request, user)
    usage = Usage(
        input_tokens=sum(len(message.content) for message in request.messages) // 3,
        cached_tokens=0,
        output_tokens=len(json.dumps(answer)) // 3,
        reasoning_tokens=0,
    )
    return fake_reply(json.dumps(answer, ensure_ascii=False), usage=usage)


def _reaction(request: CallRequest, user: str) -> dict:
    rng = random.Random(f"{user} {request.run_no} {request.call_no}")
    words, weights = list(CONCERNS), [weight for _, weight in CONCERNS.values()]
    picked = list(dict.fromkeys(rng.choices(words, weights, k=rng.randint(0, 4))))
    details = " ".join(rng.sample(DETAILS, 5))
    return {
        "today_i": f"FAKE today {details}",
        "first_reaction": f"FAKE first {details}",
        "would_consider": rng.choice(["yes", "maybe", "no", "no"]),
        "objections": [
            {"category": CONCERNS[word][0], "text": f"FAKE {word} {details}"} for word in picked
        ],
        "price_reaction": rng.choice(["too_high", "too_high", "fair", "cannot_say"]),
        "questions_before_buying": ["FAKE question"],
        "who_else_decides": "FAKE nobody",
        "what_would_change_my_mind": "FAKE nothing",
    }


def _concerns(request: CallRequest, user: str) -> dict:
    return {
        "concerns": [
            {"name": f"FAKE {word}", "concern": f"FAKE people worry about {word}"}
            for word in CONCERNS
            if f" {word} " in user
        ]
    }


def _repeats(request: CallRequest, user: str) -> dict:
    """Two concerns repeat each other if they are about the same word."""
    first: dict[str, str] = {}
    listed = re.findall(r"^([A-Z]+)\. FAKE (\w+)", request.messages[0].content, re.M)
    repeats = {letter: first.setdefault(word, letter) for letter, word in listed}
    return {
        letter: {"settled_by": "FAKE", "repeats": "none" if earlier == letter else earlier}
        for letter, earlier in repeats.items()
    }


def _sorted(request: CallRequest, user: str) -> dict:
    letters = dict(re.findall(r"^([A-Z]+)\. FAKE (\w+):", request.messages[0].content, re.M))
    of_word = {word: letter for letter, word in letters.items()}
    said = dict(re.findall(r"^(\d+)\. FAKE (\w+)", user, re.M))
    return {f"n{number}": of_word.get(word, "none") for number, word in said.items()}


def _analysis(request: CallRequest, user: str) -> dict:
    concerns = re.findall(r"^([A-Z]+\. FAKE [^:]+):", user, re.M)
    return {
        "assumptions": [
            {
                "must_be_true": f"FAKE assumption {word}",
                "why_it_is_risky": "FAKE reason",
                "concerns": [concerns[place % len(concerns)]],
                "cheap_test": "FAKE test",
            }
            for place, word in enumerate(["one", "two", "three", "four", "five"])
        ],
        "leaned_in": "FAKE leaned in",
        "held_back": "FAKE held back",
    }


def _just_ask(request: CallRequest, user: str) -> dict:
    """Each further list drops the last concern and starts with one that no list before it had."""
    words = list(CONCERNS)[3 - request.call_no :][:10]
    return {
        "notes": "FAKE notes",
        "objections": [
            {"name": f"FAKE {word}", "concern": f"FAKE people worry about {word}"} for word in words
        ],
    }


def _merged(request: CallRequest, user: str) -> dict:
    """A line repeats the first line about the same word, if that is on an earlier list."""
    first: dict[str, str] = {}
    looks = {}
    for number, text in enumerate(user.split("\n\n")):
        listed = re.findall(r"^([A-Z]+)\. FAKE (\w+):", text, re.M)
        if number:
            looks |= {
                letter: {"settled_by": "FAKE", "repeats": first.get(word, "none")}
                for letter, word in listed
            }
        for letter, word in listed:
            first.setdefault(word, letter)
    return looks


def _plain_lines(request: CallRequest, user: str) -> dict:
    lines = re.findall(r"^(\d+)\. FAKE (\w+)", user, re.M)
    return {f"n{number}": f"FAKE {word} in plain words" for number, word in lines}


def _judged(request: CallRequest, user: str) -> dict:
    """A guess is the same concern as a real objection about the same word."""
    listed = re.findall(r"^(\d+\. FAKE (\w+).*)$", request.messages[0].content, re.M)
    real = {word: line for line, word in listed}
    return {
        f"n{number}": {
            "closest": real.get(word, listed[0][0]),
            "change": "FAKE change",
            "same_concern": word in real,
        }
        for number, word in re.findall(r"^(\d+)\. FAKE (\w+)", user, re.M)
    }


ANSWERS = {
    "Reaction": _reaction,
    "JustAsk": _just_ask,
    "Merged": _merged,
    "PlainLines": _plain_lines,
    "Judged": _judged,
    "NeutralPitch": lambda request, user: {
        "what_it_is": "FAKE lunch tiffin delivered to the office",
        "channel": "FAKE order on WhatsApp and pay by UPI",
    },
    "TargetFilters": lambda request, user: {
        "jobs": ["office", "teaching"],
        "age_from": 18,
        "age_to": 60,
        "sex": "any",
        "marital_status": [],
        "education_at_least": "any",
        "lives_without_family": True,
        "not_in_the_list": "",
    },
    "Concerns": _concerns,
    "Repeats": _repeats,
    "Sorted": _sorted,
    "Analysis": _analysis,
    "InterviewGuide": lambda request, user: {
        "whom_to_find_in_english": "FAKE people near an office",
        "questions": [f"FAKE question about last time {word}?" for word in "abcde"],
    },
}


LABELS = (
    "sex",
    "age",
    "marital_status",
    "education_level",
    "occupation",
    "first_language",
    "zone",
    "state",
    "district",
)
JOBS = (
    ("Accounts Clerk", "Graduate & above"),
    ("Primary School Teacher", "Graduate & above"),
    ("Tailor", "Middle"),
    ("Agricultural Labourer", "Illiterate"),
    ("No Occupation / Homemaker", "Primary"),
)


def make_people(labels: Path, texts: Path, in_each_place: int = 300) -> None:
    """Fills three places evenly with every kind of person. Some are too young to be asked."""
    places = (
        ("Urban", "Madhya Pradesh", "Indore", "Hindi"),
        ("Urban", "Madhya Pradesh", "Bhopal", "Hindi"),
        ("Rural", "Madhya Pradesh", "Indore", "Hindi"),
        ("Urban", "Karnataka", "Bangalore", "Kannada"),
    )
    people, written = [], []
    for zone, state, district, language in places:
        for n in range(in_each_place):
            who = f"{zone}-{district}-{n:04}".lower()
            job, school = JOBS[n % len(JOBS)]
            married = ("Never Married", "Currently Married")[n // 3 % 2]
            sex, age = ("Male", "Female")[n // 5 % 2], 16 + n % 60
            people.append((who, sex, age, married, school, job, language, zone, state, district))
            written.append(
                (
                    who,
                    f"Fakir Fakewala ek nakli shaks hain jo har din apna khana khud banate hain, "
                    f"jo mandir ke paas rehte hain, lekin number {who} ko cricket pasand hai.",
                    "Fakir Fakewala ek nakli karmchari hain jo apna kaam samay par karte hain.",
                )
            )
    _save(labels, ("uuid", *LABELS), people)
    _save(texts, ("uuid", "persona", "professional_persona"), written)


def _save(target: Path, columns: tuple[str, ...], rows: list[tuple]) -> None:
    draft = target.with_suffix(".csv")
    with draft.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows([columns, *rows])
    with duckdb.connect() as db:
        db.execute(f"COPY (FROM read_csv('{draft}', header=true)) TO '{target}' (FORMAT parquet)")
    draft.unlink()
