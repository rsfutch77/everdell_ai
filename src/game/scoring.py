"""Points from cards, tokens, Prosperity bonuses and events; the final total and the ranking."""
from src.game.city import pairs
from src.game.data_loader import GameDataLoader
from src.game.state import GameState, PlayerState
from src.game.types import CardCategory, CardKind, EventKind, LocationKind

ARCHITECT_CAP = 6
WIFE_PAIR_BONUS = 3
BASIC_EVENT_KING_POINTS = 1
SPECIAL_EVENT_KING_POINTS = 2


def base_points(player: PlayerState, data: GameDataLoader) -> int:
    """Printed points of every card in the city, including a Fool's -2."""
    return sum(data.card_by_id[c.card_id].base_points for c in player.city)


def token_points(player: PlayerState) -> int:
    """Point tokens held by the player plus those still on cards (Chapel, Clock Tower)."""
    return player.point_tokens + sum(c.tokens for c in player.city)


def journey_points(player: PlayerState, data: GameDataLoader) -> int:
    """Points printed on the Journey locations where this player's workers stay until the end."""
    return sum(data.location_by_id[p].journey_cost for p in player.deployed
               if p in data.location_by_id and data.location_by_id[p].kind is LocationKind.JOURNEY)


def prosperity_bonus(player: PlayerState, data: GameDataLoader) -> int:
    """End-of-game bonus points printed on the player's purple Prosperity cards."""
    cards = [data.card_by_id[c.card_id] for c in player.city]
    ids = {c.card_id for c in cards}
    total = 0
    if "ARCHITECT" in ids:
        total += min(ARCHITECT_CAP, player.resources.resin + player.resources.pebble)
    if "CASTLE" in ids:
        total += sum(1 for c in cards if c.kind is CardKind.CONSTRUCTION and not c.unique)
    if "EVERTREE" in ids:
        total += sum(1 for c in cards if c.category is CardCategory.PROSPERITY)
    if "KING" in ids:
        total += sum(
            BASIC_EVENT_KING_POINTS if data.event_by_id[e].kind is EventKind.BASIC
            else SPECIAL_EVENT_KING_POINTS
            for e in player.events
        )
    if "PALACE" in ids:
        total += sum(1 for c in cards if c.kind is CardKind.CONSTRUCTION and c.unique)
    if "SCHOOL" in ids:
        total += sum(1 for c in cards if c.kind is CardKind.CRITTER and not c.unique)
    if "THEATRE" in ids:
        total += sum(1 for c in cards if c.kind is CardKind.CRITTER and c.unique)
    if "WIFE" in ids:
        total += WIFE_PAIR_BONUS * pairs(player.city)
    return total


PER_EVENT_POINTS = {
    "SPECIAL_REMEMBERING_THE_FALLEN": 3,  # per worker buried in the Cemetery
    "SPECIAL_FLYING_DOCTOR_SERVICE": 3,  # per Husband and Wife pair, counting every player
    "SPECIAL_MINISTERING_TO_MISCREANTS": 3,  # per prisoner in the Dungeon
    "SPECIAL_PATH_OF_THE_PILGRIMS": 3,  # per worker in the Monastery
    "SPECIAL_PRISTINE_CHAPEL_CEILING": 2,  # per point token on the Chapel
}


def _count_for_event(state: GameState, player: PlayerState, event_id: str) -> int:
    def card(card_id: str):
        return player.find_card(card_id)

    if event_id == "SPECIAL_REMEMBERING_THE_FALLEN":
        return card("CEMETERY").workers if card("CEMETERY") else 0
    if event_id == "SPECIAL_FLYING_DOCTOR_SERVICE":
        return sum(pairs(p.city) for p in state.players)
    if event_id == "SPECIAL_MINISTERING_TO_MISCREANTS":
        return len(card("DUNGEON").prisoners) if card("DUNGEON") else 0
    if event_id == "SPECIAL_PATH_OF_THE_PILGRIMS":
        return card("MONASTERY").workers if card("MONASTERY") else 0
    return card("CHAPEL").tokens if card("CHAPEL") else 0


def events_points(state: GameState, player_id: int, data: GameDataLoader) -> int:
    """Points from achieved events: printed points, points placed on them, and counts that follow the city."""
    player = state.player(player_id)
    total = player.event_points
    for event_id in player.events:
        total += data.event_by_id[event_id].points
        if event_id in PER_EVENT_POINTS:
            total += PER_EVENT_POINTS[event_id] * _count_for_event(state, player, event_id)
    return total


def score_breakdown(state: GameState, player_id: int, data: GameDataLoader) -> dict[str, int]:
    """Each source of points for one player."""
    player = state.player(player_id)
    return {
        "cards": base_points(player, data),
        "tokens": token_points(player),
        "journey": journey_points(player, data),
        "prosperity": prosperity_bonus(player, data),
        "events": events_points(state, player_id, data),
    }


def final_score(state: GameState, player_id: int, data: GameDataLoader) -> int:
    return sum(score_breakdown(state, player_id, data).values())


def ranking_key(state: GameState, player_id: int, data: GameDataLoader) -> tuple[int, int, int]:
    """Score, then number of events, then leftover resources; larger is better."""
    player = state.player(player_id)
    return (final_score(state, player_id, data), len(player.events), player.resources.total)


def rank_players(state: GameState, data: GameDataLoader) -> list[int]:
    """Player ids, best first."""
    return sorted(range(state.num_players), key=lambda p: ranking_key(state, p, data), reverse=True)


def winners(state: GameState, data: GameDataLoader) -> list[int]:
    """The players that share the best score, events and leftover resources."""
    ranked = rank_players(state, data)
    best = ranking_key(state, ranked[0], data)
    return [p for p in ranked if ranking_key(state, p, data) == best]
