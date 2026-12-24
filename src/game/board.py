"""Setup, drawing and meadow operations. All return new states."""
import random
from dataclasses import replace

from src.game.data_loader import GameDataLoader
from src.game.errors import IllegalActionError
from src.game.state import HAND_LIMIT, GameState, PlayerState
from src.game.types import EventKind, LocationKind

MEADOW_SIZE = 8
FOREST_CARDS = {2: 3, 3: 4, 4: 4}
STARTING_HAND = (5, 6, 7, 8)
SPECIAL_EVENTS_IN_PLAY = 4


def setup_game(data: GameDataLoader, num_players: int = 2, seed: int = 0) -> GameState:
    """Deal a new game following the rulebook setup."""
    if num_players not in FOREST_CARDS:
        raise IllegalActionError(f"unsupported player count: {num_players}")
    rng = random.Random(seed)
    deck = data.deck_card_ids()
    rng.shuffle(deck)
    forest = [loc.location_id for loc in data.locations_of(LocationKind.FOREST)]
    rng.shuffle(forest)
    specials = [e.event_id for e in data.events_of(EventKind.SPECIAL)]
    rng.shuffle(specials)

    meadow, deck = deck[:MEADOW_SIZE], deck[MEADOW_SIZE:]
    players = []
    for pid in range(num_players):
        hand, deck = deck[:STARTING_HAND[pid]], deck[STARTING_HAND[pid]:]
        players.append(PlayerState(player_id=pid, hand=tuple(hand)))
    return GameState(
        players=tuple(players), deck=tuple(deck), discard=(), meadow=tuple(meadow),
        forest=tuple(forest[:FOREST_CARDS[num_players]]),
        special_events=tuple(specials[:SPECIAL_EVENTS_IN_PLAY]), seed=seed,
    )


def _reshuffle(state: GameState) -> GameState:
    """Turn the discard pile into the deck. Deterministic in (seed, reshuffles)."""
    rng = random.Random(state.seed * 1_000_003 + state.reshuffles + 1)
    cards = list(state.discard)
    rng.shuffle(cards)
    return replace(state, deck=state.deck + tuple(cards), discard=(), reshuffles=state.reshuffles + 1)


def draw_from_deck(state: GameState, count: int) -> tuple[GameState, tuple[str, ...]]:
    """Take up to `count` cards from the deck, reshuffling the discard when it runs out."""
    drawn: list[str] = []
    while len(drawn) < count:
        if not state.deck:
            if not state.discard:
                break
            state = _reshuffle(state)
        take = min(count - len(drawn), len(state.deck))
        drawn.extend(state.deck[:take])
        state = replace(state, deck=state.deck[take:])
    return state, tuple(drawn)


def draw_to_hand(state: GameState, player_id: int, count: int) -> GameState:
    """Draw `count` cards for a player. Cards beyond the hand limit stay in the deck, as in the
    desktop game; with `state.discard_overdraw` they are drawn and discarded, as in the web game (A54)."""
    player = state.player(player_id)
    room = max(0, HAND_LIMIT - len(player.hand))
    if not state.discard_overdraw:
        count = min(count, room)
    if count <= 0:
        return state
    state, drawn = draw_from_deck(state, count)
    state = discard_cards(state, drawn[room:])
    return state.with_player(replace(state.player(player_id), hand=player.hand + drawn[:room]))


def discard_cards(state: GameState, cards: tuple[str, ...]) -> GameState:
    return replace(state, discard=state.discard + tuple(cards))


def remove_from_meadow(state: GameState, card_ids: tuple[str, ...]) -> GameState:
    """Remove cards from the meadow without replenishing; call `replenish_meadow` after."""
    meadow = list(state.meadow)
    for card_id in card_ids:
        if card_id not in meadow:
            raise IllegalActionError(f"{card_id} is not in the meadow")
        meadow.remove(card_id)
    return replace(state, meadow=tuple(meadow))


def replenish_meadow(state: GameState) -> GameState:
    """Refill the meadow to 8 cards, as far as the deck and discard allow."""
    missing = MEADOW_SIZE - len(state.meadow)
    if missing <= 0:
        return state
    state, drawn = draw_from_deck(state, missing)
    return replace(state, meadow=state.meadow + drawn)
