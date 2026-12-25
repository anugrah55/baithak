"""Finds the card's city in the people dataset, which knows districts but not cities."""

from collections.abc import Mapping, Sequence
from difflib import get_close_matches

from pydantic import RootModel

from baithak.card import Place
from baithak.config import read_settings
from baithak.errors import PlaceUnknown


class RenamedCities(RootModel[dict[str, dict[str, str]]]):
    """config/city_districts.yaml: for each state, cities whose district has another name."""


def load_renamed_cities() -> dict[str, dict[str, str]]:
    return read_settings(RenamedCities, "city_districts.yaml").root


def find_place(
    place: Place, known: Mapping[str, Sequence[str]], renamed: Mapping[str, Mapping[str, str]]
) -> tuple[str, tuple[str, ...]]:
    """The state and districts to look in. No districts means the whole state.

    An unknown name is an error with suggestions. Guessing would quietly ask the wrong people.
    """
    state = _match(place.state, list(known))
    if state is None:
        raise PlaceUnknown(
            f'The people dataset has no state called "{place.state}". '
            f"Its states are: {', '.join(sorted(known))}."
        )
    if place.district is None and _same(place.city, state):
        return state, ()
    wanted = place.district or renamed.get(state, {}).get(place.city.strip().title(), place.city)
    # "Mumbai" should also find "Mumbai Suburban".
    found = tuple(
        district
        for district in sorted(known[state])
        if _same(district, wanted) or district.lower().startswith(f"{wanted.strip().lower()} ")
    )
    if found:
        return state, found
    close = get_close_matches(wanted.title(), known[state], n=5, cutoff=0.5)
    hint = f"The closest names are {', '.join(close)}. " if close else ""
    raise PlaceUnknown(
        f'The people dataset has no district called "{wanted}" in {state}. {hint}'
        f"Add the right one to the card, under location, as district. It uses names from 2011: "
        f"{', '.join(sorted(known[state]))}."
    )


def _match(name: str, options: Sequence[str]) -> str | None:
    return next((option for option in options if _same(option, name)), None)


def _same(one: str, other: str) -> bool:
    return _plain(one) == _plain(other)


def _plain(name: str) -> str:
    return " ".join(name.lower().replace("&", "and").split())
