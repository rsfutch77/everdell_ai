"""Places a worker can be put: locations, and Destination cards in a city.

A place is named by a string: a location id, or `CARD:<owner>:<card_id>` for a Destination card."""
from src.game.data_loader import GameDataLoader, LocationDef
from src.game.state import GameState
from src.game.types import CardCategory, CardKind, LocationKind, Occupancy, Season

CARD_PREFIX = "CARD"
OPEN_DESTINATIONS = ("INN", "POST_OFFICE")  # opponents may visit; the owner gets 1 point
PERMANENT_WORKER_CARDS = {"CEMETERY": "UNDERTAKER", "MONASTERY": "MONK"}  # card -> card that unlocks a second worker
UNIVERSITY = "UNIVERSITY"
STOREHOUSE = "STOREHOUSE"  # a Production card that also works as a place for a worker
POST_OFFICE_CARDS = 2
MONASTERY_RESOURCES = 2


def card_place(owner: int, card_id: str) -> str:
    return f"{CARD_PREFIX}:{owner}:{card_id}"


def parse_card_place(place_id: str) -> tuple[int, str] | None:
    parts = place_id.split(":")
    return (int(parts[1]), parts[2]) if len(parts) == 3 and parts[0] == CARD_PREFIX else None


def locations_in_play(state: GameState, data: GameDataLoader) -> list[LocationDef]:
    """Basic locations, the Haven, the Journey spaces and the forest locations dealt for this game."""
    out = [loc for loc in data.locations if loc.kind is not LocationKind.FOREST]
    out += [data.location_by_id[i] for i in state.forest]
    return out


def can_visit_location(state: GameState, player_id: int, location: LocationDef) -> bool:
    player = state.player(player_id)
    if player.workers_available <= 0:
        return False
    if location.kind is LocationKind.JOURNEY:
        if player.season is not Season.AUTUMN or len(player.hand) < location.journey_cost:
            return False
    if location.occupancy is Occupancy.SHARED:
        return True
    return not state.workers_on(location.location_id)


def university_targets(city, data: GameDataLoader) -> list[str]:
    """Card ids in a city the University may discard: any Construction or Critter but the University."""
    return list(dict.fromkeys(
        c.card_id for c in city
        if c.card_id != UNIVERSITY and data.card_by_id[c.card_id].kind in (CardKind.CONSTRUCTION, CardKind.CRITTER)))


def worker_capacity(owner_city, card_id: str) -> int:
    unlock = PERMANENT_WORKER_CARDS.get(card_id)
    return 2 if unlock and any(c.card_id == unlock for c in owner_city) else 1


def can_visit_card(state: GameState, player_id: int, owner: int, card_id: str, data: GameDataLoader) -> bool:
    player = state.player(player_id)
    card = next((c for c in state.player(owner).city if c.card_id == card_id), None)
    is_place = data.card_by_id[card_id].category is CardCategory.DESTINATION or card_id == STOREHOUSE
    if card is None or not is_place:
        return False
    if player.workers_available <= 0 or (owner != player_id and card_id not in OPEN_DESTINATIONS):
        return False
    if card_id in PERMANENT_WORKER_CARDS:
        if card.workers >= worker_capacity(state.player(owner).city, card_id):
            return False
    elif len(state.workers_on(card_place(owner, card_id))) >= sum(
            1 for c in state.player(owner).city if c.card_id == card_id):
        return False  # each copy of the card in the city holds one worker (A55)
    if card_id == "POST_OFFICE":
        return len(player.hand) >= POST_OFFICE_CARDS
    if card_id == "MONASTERY":
        return player.resources.total >= MONASTERY_RESOURCES
    if card_id == UNIVERSITY:
        return bool(university_targets(player.city, data))
    return True


def available_places(state: GameState, player_id: int, data: GameDataLoader) -> list[str]:
    """Every place the player could put a worker on now, in a fixed order."""
    out = [loc.location_id for loc in locations_in_play(state, data)
           if can_visit_location(state, player_id, loc)]
    for owner in range(state.num_players):
        for card in state.player(owner).city:
            if can_visit_card(state, player_id, owner, card.card_id, data):
                out.append(card_place(owner, card.card_id))
    return out
