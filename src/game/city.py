"""Rules for what a city can hold."""
from dataclasses import replace

from src.game.data_loader import CardDef
from src.game.state import CITY_LIMIT, CityCard, PlayerState

WANDERER = "WANDERER"
HUSBAND = "HUSBAND"
WIFE = "WIFE"


def pairs(city: tuple[CityCard, ...]) -> int:
    """Husbands and Wives share a space as pairs, one Husband per Wife."""
    husbands = sum(1 for c in city if c.card_id == HUSBAND)
    wives = sum(1 for c in city if c.card_id == WIFE)
    return min(husbands, wives)


def spaces_used(city: tuple[CityCard, ...]) -> int:
    """Spaces taken: each card, less one per Husband and Wife pair, none for a Wanderer."""
    cards = sum(1 for c in city if c.card_id != WANDERER)
    return cards - pairs(city)


def can_add(city: tuple[CityCard, ...], card: CardDef) -> bool:
    """True when `card` may join `city`: a Unique card is not already there, and a space is free."""
    if card.unique and any(c.card_id == card.card_id for c in city):
        return False
    return spaces_used(city + (CityCard(card.card_id),)) <= CITY_LIMIT


def add_to_city(player: PlayerState, card_id: str) -> PlayerState:
    """Return `player` with `card_id` added to the city. The caller has checked `can_add`."""
    return replace(player, city=player.city + (CityCard(card_id),))


def remove_from_city(player: PlayerState, card_id: str) -> PlayerState:
    """Return `player` without one copy of `card_id`, preferring an unused copy."""
    city = list(player.city)
    index = next((i for i, c in enumerate(city) if c.card_id == card_id and not c.occupied), None)
    if index is None:
        index = next(i for i, c in enumerate(city) if c.card_id == card_id)
    del city[index]
    return replace(player, city=tuple(city))
