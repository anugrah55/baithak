"""Taking names, and hints of religion or caste, out of the persona texts. All texts are made up."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from baithak.config import read_settings
from baithak.personas.clean import BlockedWords, Cleaner

BLOCKED = read_settings(BlockedWords, "blocked_words.yaml", Path(__file__).parents[1])
PLACES = frozenset({"Indore", "Madhya Pradesh", "Uttar Pradesh", "Udham Singh Nagar"})
CLEANER = Cleaner(BLOCKED, PLACES)

ABOUT = "{} ek mehnati 40-saal ke darzi hain jo {}, aur ve har mahine thodi bachat karte hain."
WORK = "Ek anubhavi darzi, {}, dukan mein kurte silte hain aur naye karigaron ko kaam sikhate hain."


def clean(name="Bansi Savle", likes="cricket dekhte hain", work=WORK):
    return CLEANER.clean(ABOUT.format(name, likes), work.format(name))


def test_the_name_goes_and_the_rest_stays():
    about, work = clean()
    assert "Bansi" not in about + work
    assert "Savle" not in about + work
    assert about.startswith("ek mehnati 40-saal ke darzi hain jo cricket dekhte hain")
    assert work.startswith("Ek anubhavi darzi, dukan mein kurte silte hain")


@pytest.mark.parametrize("name", ["Bansi Singh", "Indore Savle"])
def test_a_name_that_looks_like_a_place_still_goes(name):
    text = " ".join(clean(name))
    assert not set(name.split()) & set(text.replace(",", "").split())


def test_a_shared_place_is_not_taken_for_the_name():
    about = "40 saal ke Indore ke darzi Bansi Savle cricket ke shaukin hain, aur bachat karte hain."
    work = "Bansi Savle Indore mein ek chhoti dukan chalate hain, jahan ve kurte silte hain roz."
    assert "Savle" not in " ".join(CLEANER.clean(about, work))


def test_only_the_clause_that_hints_at_religion_goes():
    about, _ = clean(likes="subah mandir jaate hain")
    assert "mandir" not in about
    assert "thodi bachat karte hain" in about


@pytest.mark.parametrize(
    "hint",
    [
        "bhajano ke shaukin hain",
        "roz Namaaz padhte hain",
        "Garba khelte hain",
        "ghazal sunte hain",
        "apni janjatiya kala dikhate hain",
        "pyaj-mukt bhojan karte hain",
        "church jaate hain",
        "bete Ramesh ke saath rehte hain",
        "Warli kala banate hain",
    ],
)
def test_hints_and_unknown_capitalised_words_go(hint):
    about, _ = clean(likes=hint)
    assert hint not in about


@pytest.mark.parametrize(
    "ordinary",
    [
        "bachchon ko sikhana pasand karte hain",
        "buddhiman aur shant hain",
        "kabhi dawa bhool jaate hain",
        "gaon ki mandi jaate hain",
        "sabko mantramugdh karte hain",
        "das saal se kaam karte hain",
        "Bollywood ke shaukin hain",
        "Indore ki galiyan jaante hain",
        "shakahari khana pasand karte hain",
    ],
)
def test_ordinary_words_that_look_similar_stay(ordinary):
    about, _ = clean(likes=ordinary)
    assert ordinary in about


def test_nothing_is_used_when_the_name_cannot_be_found():
    assert CLEANER.clean(ABOUT.format("Bansi Savle", "ghoomte hain"), WORK.format("ve")) == []
    assert CLEANER.clean(None, "...") == []


def test_a_name_in_lower_case_is_not_mistaken_for_another_word():
    """Both texts share Tamil, which must not be taken for the name."""
    about = ABOUT.format("bansi savle", "Tamil filmein dekhte hain")
    assert CLEANER.clean(about, WORK.format("bansi savle, Tamil samajhne wale")) == []


def test_scraps_are_not_used():
    texts = clean(work="{} mandir jaate hain, aur shaam ko chai peete hain.")
    assert len(texts) == 1


def test_blocked_words_must_be_lower_case():
    with pytest.raises(ValidationError, match="lower case: Mandir"):
        BlockedWords.model_validate(BLOCKED.model_dump() | {"places": ["Mandir"]})


def test_a_leftover_english_they_becomes_ve_only_in_hinglish_texts():
    about = "Bansi Savle (they) har din khana banate hain aur they roz cricket khelte hain."
    work = "Bansi Savle ek anubhavi darzi hain jo apna kaam samay par poora karte hain."
    assert CLEANER.clean(about, work)[0].endswith("aur ve roz cricket khelte hain")
    about = "Bansi Savle cooks at home every day, and they often play cricket after work."
    work = "Bansi Savle runs a small tailoring shop and keeps the accounts in order."
    assert "they often play cricket" in CLEANER.clean(about, work)[0]
