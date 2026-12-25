import pytest
from pydantic import TypeAdapter, ValidationError

from baithak.checked import hide_numbers, only_numbers_from, words_without_counts


def accepts(kind, text) -> bool:
    try:
        TypeAdapter(kind).validate_python(text)
    except ValidationError:
        return False
    return True


@pytest.mark.parametrize(
    ("text", "fine"),
    [
        ("Lunch for 2,600 rupees", True),
        ("Lunch for 2600 rupees.", True),
        ("Lunch, 6 days a week", True),
        ("Lunch with 4 rotis", False),
        ("Lunch for 26 rupees", False),
        ("   ", False),
        ("...", False),
    ],
)
def test_numbers_must_come_from_the_source(text, fine):
    assert accepts(only_numbers_from("₹2,600 per month", "6 days a week"), text) is fine


def test_numbers_that_are_not_allowed_are_hidden():
    said = "₹2,600 zyada hai, ₹1,800 theek hai"
    assert hide_numbers(said, "₹2,600 per month") == "₹2,600 zyada hai, ₹... theek hai"


@pytest.mark.parametrize(
    ("text", "fine"),
    [
        ("They worry about paying ₹2,600 in advance", True),
        ("Most of them eat at the canteen", True),
        ("40% said no", False),
        ("Seven per cent said no", False),
        ("Six out of ten said no", False),
        ("One in three said no", False),
        ("They go out of the office for lunch", True),
        ("One of the reasons is that they eat out of habit", True),
        ("The majority said no", False),
        ("About half of them said no", False),
        ("14 people said no", False),
    ],
)
def test_the_model_may_not_count_people(text, fine):
    assert accepts(words_without_counts("₹2,600 per month"), text) is fine
