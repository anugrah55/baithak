import pytest

from baithak.card import Place
from baithak.errors import PlaceUnknown
from baithak.personas.places import find_place, load_renamed_cities

KNOWN = {
    "Karnataka": ["Bangalore", "Bangalore Rural", "Mysore"],
    "Madhya Pradesh": ["Bhopal", "Indore"],
    "Maharashtra": ["Mumbai", "Mumbai Suburban", "Pune"],
    "NCT of Delhi": ["Central", "New Delhi"],
}


def find(city, state, district=None):
    place = Place(city=city, state=state, zone="urban", district=district)
    return find_place(place, KNOWN, load_renamed_cities())


@pytest.mark.parametrize(
    ("city", "state", "districts"),
    [
        ("Indore", "Madhya Pradesh", ("Indore",)),
        (" indore ", "madhya  pradesh", ("Indore",)),
        ("Bengaluru", "Karnataka", ("Bangalore", "Bangalore Rural")),
        ("Mumbai", "Maharashtra", ("Mumbai", "Mumbai Suburban")),
        ("Karnataka", "Karnataka", ()),
    ],
)
def test_a_city_leads_to_its_districts(city, state, districts):
    assert find(city, state)[1] == districts


def test_the_card_can_name_the_district_itself():
    assert find("Mhow", "Madhya Pradesh", district="Indore") == ("Madhya Pradesh", ("Indore",))


def test_an_unknown_place_is_an_error_with_suggestions_not_a_guess():
    with pytest.raises(PlaceUnknown, match="closest names are Indore"):
        find("Indor", "Madhya Pradesh")
    with pytest.raises(PlaceUnknown, match="Its states are: Karnataka, Madhya Pradesh"):
        find("Indore", "Central India")
