"""Whether a card may be played into a city."""
from src.game.city import can_add
from src.game.data_loader import CardDef, GameDataLoader
from src.game.state import CityCard
from src.game.types import CardKind

RUINS = "RUINS"


def can_play(city: tuple[CityCard, ...], card: CardDef, data: GameDataLoader) -> bool:
    """True when `card` may be played into `city`.

    Ruins replaces a Construction already in the city, so it needs one and ignores the space limit."""
    if card.card_id == RUINS:
        return any(data.card_by_id[c.card_id].kind is CardKind.CONSTRUCTION for c in city)
    return can_add(city, card)
