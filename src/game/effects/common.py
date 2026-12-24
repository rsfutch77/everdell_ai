"""Small state changes shared by the card effects."""
from dataclasses import replace

from src.game.board import discard_cards, draw_to_hand
from src.game.city import remove_from_city
from src.game.locations import card_place
from src.game.pending import handler, push
from src.game.state import HAND_LIMIT, CityCard, GameState, PlayerState, Pending
from src.game.types import Resource

RESOURCE_NAMES = tuple(r.value for r in Resource)
GONE = "GONE"  # stand-in place for a worker whose card was discarded


def edit(state: GameState, player_id: int, **changes) -> GameState:
    """Return `state` with fields of one player replaced."""
    return state.with_player(replace(state.player(player_id), **changes))


def gain(state: GameState, player_id: int, resource: Resource | str, amount: int = 1) -> GameState:
    res = Resource(resource)
    return edit(state, player_id, resources=state.player(player_id).resources.add(res, amount))


def spend(state: GameState, player_id: int, resource: Resource | str, amount: int = 1) -> GameState:
    res = Resource(resource)
    return edit(state, player_id, resources=state.player(player_id).resources.pay(res, amount))


def gain_points(state: GameState, player_id: int, amount: int) -> GameState:
    return edit(state, player_id, point_tokens=state.player(player_id).point_tokens + amount)


def draw(state: GameState, player_id: int, amount: int) -> GameState:
    return draw_to_hand(state, player_id, amount)


def opponents(state: GameState, player_id: int, active_only: bool = False) -> list[PlayerState]:
    """Other players in seat order starting after `player_id`; optionally only those who have not passed."""
    order = [state.player((player_id + i) % state.num_players) for i in range(1, state.num_players)]
    return [p for p in order if not (active_only and p.passed)]


def give_card(state: GameState, from_player: int, card_id: str) -> GameState:
    """Hand `card_id` to the next opponent who has not passed and has room, else discard it."""
    for opp in opponents(state, from_player, active_only=True):
        if len(opp.hand) < HAND_LIMIT:
            return edit(state, opp.player_id, hand=opp.hand + (card_id,))
    return discard_cards(state, (card_id,))


def give_resource(state: GameState, from_player: int, resource: Resource | str, amount: int = 1) -> GameState:
    """Give resources to the next opponent who has not passed; they are lost if every opponent has."""
    for opp in opponents(state, from_player, active_only=True):
        return gain(state, opp.player_id, resource, amount)
    return state


def add_to_hand_or_discard(state: GameState, player_id: int, card_id: str) -> GameState:
    player = state.player(player_id)
    if len(player.hand) < HAND_LIMIT:
        return edit(state, player_id, hand=player.hand + (card_id,))
    return discard_cards(state, (card_id,))


def take_city_card(state: GameState, player_id: int, card_id: str,
                   successor_place: str = "") -> tuple[GameState, CityCard]:
    """Remove a card from a city and return it, so the caller decides where it goes.

    Tokens on the card are lost. A worker kept permanently on it (Cemetery, Monastery) is lost
    too. A worker standing on it for the season, the owner's or a visitor's, moves to
    `successor_place` and still comes home at the next Prepare for Season. Each copy of the card
    that stays in the city keeps one worker."""
    player = state.player(player_id)
    copies = [c for c in player.city if c.card_id == card_id]
    card = next((c for c in copies if not c.occupied), copies[0])  # the copy remove_from_city takes
    place = card_place(player_id, card_id)
    moved_to = successor_place or card_place(player_id, GONE)
    excess = len(state.workers_on(place)) - (len(copies) - 1)
    for seat in [player_id] + [p.player_id for p in state.players if p.player_id != player_id]:
        deployed = list(state.player(seat).deployed)
        while excess > 0 and place in deployed:
            deployed[deployed.index(place)] = moved_to
            excess -= 1
        state = state.with_player(replace(state.player(seat), deployed=tuple(deployed)))
    player = state.player(player_id)
    player = replace(player, workers_total=player.workers_total - card.workers)
    return state.with_player(remove_from_city(player, card_id)), card


def discard_city_card(state: GameState, player_id: int, card_id: str,
                      successor_place: str = "") -> GameState:
    """Take a card out of a city into the discard pile, along with any Critters under it."""
    state, card = take_city_card(state, player_id, card_id, successor_place)
    return discard_cards(state, (card_id,) + card.prisoners)


def _gain_any_options(state, step, data):
    return list(RESOURCE_NAMES)


@handler("GAIN_ANY", options=_gain_any_options)
def _resolve_gain_any(state, step, option, data):
    """Gain one resource of the player's choice. args: (how many are still to gain,)."""
    state = gain(state, step.player, option)
    remaining = step.args[0] - 1
    return push(state, Pending("GAIN_ANY", step.player, (remaining,))) if remaining > 0 else state
