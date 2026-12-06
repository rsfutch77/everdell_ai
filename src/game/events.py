"""Which events a player may claim."""
from src.game.data_loader import EventDef, GameDataLoader
from src.game.state import GameState, PlayerState
from src.game.types import EventKind

CROAK_WART_CURE = "SPECIAL_CROAK_WART_CURE"
CROAK_WART_BERRIES = 2
CROAK_WART_DISCARDS = 2


def events_in_play(state: GameState, data: GameDataLoader) -> list[EventDef]:
    """The four basic events and the special events dealt for this game."""
    return list(data.events_of(EventKind.BASIC)) + [data.event_by_id[e] for e in state.special_events]


def meets_requirements(player: PlayerState, event: EventDef, data: GameDataLoader) -> bool:
    if any(player.find_card(card_id) is None for card_id in event.req_cards):
        return False
    for category, needed in event.req_categories:
        if sum(1 for c in player.city if data.card_by_id[c.card_id].category is category) < needed:
            return False
    if event.event_id == CROAK_WART_CURE:
        return player.resources.berry >= CROAK_WART_BERRIES and len(player.city) >= CROAK_WART_DISCARDS
    return True


def can_claim(state: GameState, player_id: int, event: EventDef, data: GameDataLoader) -> bool:
    player = state.player(player_id)
    return (state.event_owner(event.event_id) is None and player.workers_available > 0
            and meets_requirements(player, event, data))
