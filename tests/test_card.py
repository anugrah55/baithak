from pathlib import Path

import pytest
import yaml

from baithak.card import load_card
from baithak.errors import ConfigError, VagueCard

EXAMPLE = Path(__file__).parents[1] / "ideas" / "dabba.yaml"


@pytest.fixture
def card_with(tmp_path):
    """The example card with some fields changed."""

    def write(**changes) -> Path:
        path = tmp_path / "idea.yaml"
        card = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
        path.write_text(yaml.safe_dump({**card, **changes}, allow_unicode=True), encoding="utf-8")
        return path

    return write


def test_the_example_card_is_clear_enough():
    card = load_card(EXAMPLE)
    assert card.where == "Indore, Madhya Pradesh"
    assert card.plain_price == "₹2,600 per month"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("price", "affordable"),
        ("price", "₹2,600"),
        ("price", 2600),
        ("price", "Rs. 2600 only!"),
        ("target", "everyone"),
        ("target", "All people in Indore who want it"),
        ("target", "Hindu families"),
        ("target", "Brahmin office-goers"),
        ("what_it_is", "Tiffin"),
        ("channel", "Online"),
    ],
)
def test_a_vague_field_leads_to_a_question_about_it(card_with, field, value):
    with pytest.raises(VagueCard, match=f"{field} says"):
        load_card(card_with(**{field: value}))


def test_all_questions_come_at_once(card_with):
    with pytest.raises(VagueCard) as stopped:
        load_card(card_with(price="cheap", target="everyone", channel="app"))
    assert str(stopped.value).count(" says ") == 3


@pytest.mark.parametrize("price", ["Free", "₹10 per piece", "2% per order", "Rs 499 one time"])
def test_a_clear_price_is_accepted(card_with, price):
    assert load_card(card_with(price=price)).price == price


def test_hype_is_taken_out_of_the_price(card_with):
    assert load_card(card_with(price="Only ₹99 per week!")).plain_price == "₹99 per week"


def test_a_misspelled_or_missing_field_is_named(card_with, tmp_path):
    with pytest.raises(ConfigError, match="targets"):
        load_card(card_with(targets="Office-goers"))
    with pytest.raises(ConfigError, match=r"location\.zone"):
        load_card(
            card_with(location={"city": "Indore", "state": "Madhya Pradesh", "zone": "metro"})
        )
    with pytest.raises(ConfigError, match=r"nothing\.yaml is missing"):
        load_card(tmp_path / "nothing.yaml")
