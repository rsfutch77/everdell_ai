"""Claiming an event and the reward it gives."""
from dataclasses import replace
from typing import Callable

from src.game.board import discard_cards, draw_from_deck
from src.game.data_loader import GameDataLoader
from src.game.effects.common import (
    RESOURCE_NAMES, discard_city_card, draw, edit, give_resource, spend, take_city_card,
)
from src.game.effects.core import production_pendings
from src.game.events import CROAK_WART_BERRIES, CROAK_WART_DISCARDS
from src.game.pending import handler, push
from src.game.state import HAND_LIMIT, GameState, Pending
from src.game.types import CardKind

DONE = ("done",)

MARKETING = "SPECIAL_A_BRILLIANT_MARKETING_PLAN"
FIREWORKS = "SPECIAL_AN_EVENING_OF_FIREWORKS"
PERFORMER = "SPECIAL_PERFORMER_IN_RESIDENCE"
NEW_MANAGEMENT = "SPECIAL_UNDER_NEW_MANAGEMENT"
SCROLLS = "SPECIAL_ANCIENT_SCROLLS_DISCOVERED"
ACORN = "SPECIAL_CAPTURE_OF_THE_ACORN_THIEVES"
GRADUATION = "SPECIAL_GRADUATION_OF_SCHOLARS"
WEE_RUN = "SPECIAL_A_WEE_RUN_CITY"
CEILING = "SPECIAL_PRISTINE_CHAPEL_CEILING"
TAX_RELIEF = "SPECIAL_TAX_RELIEF"
CROAK = "SPECIAL_CROAK_WART_CURE"

# Resources placed on an event are spent: event id -> (most items, {resource: points each}).
STOCK = {
    FIREWORKS: (3, {"twig": 2}),
    PERFORMER: (3, {"berry": 2}),
    NEW_MANAGEMENT: (5, {"twig": 1, "berry": 1, "resin": 2, "pebble": 2}),
}
MARKETING_GIFTS = 3
MARKETING_POINTS = 2
SCROLLS_REVEALED = 5
SCROLLS_POINTS = 1
# Critters put under an event: event id -> (where they come from, most cards, points each).
TUCK = {ACORN: ("city", 2, 3), GRADUATION: ("hand", 3, 2)}

RewardFn = Callable[[GameState, int, GameDataLoader], GameState]
REWARDS: dict[str, RewardFn] = {}


def reward(event_id: str):
    def register(fn: RewardFn) -> RewardFn:
        REWARDS[event_id] = fn
        return fn
    return register


def claim_event(state: GameState, player_id: int, event_id: str, data: GameDataLoader) -> GameState:
    """Put a worker on the event, take it, and queue its reward."""
    player = state.player(player_id)
    state = edit(state, player_id, deployed=player.deployed + (event_id,), events=player.events + (event_id,))
    state = replace(state, claimed_events=state.claimed_events + ((event_id, player_id),))
    fn = REWARDS.get(event_id)
    return fn(state, player_id, data) if fn else state


def tuck_under_event(state: GameState, player_id: int, card_id: str, points: int) -> GameState:
    """Keep a card under the player's events for the rest of the game; it scores `points`."""
    player = state.player(player_id)
    return edit(state, player_id, tucked=player.tucked + (card_id,), event_points=player.event_points + points)


def add_event_points(state: GameState, player_id: int, amount: int) -> GameState:
    return edit(state, player_id, event_points=state.player(player_id).event_points + amount)


@reward(CROAK)
def _croak(state, player, data):
    state = spend(state, player, "berry", CROAK_WART_BERRIES)
    return push(state, Pending("EVENT_DISCARD_CITY", player, (CROAK_WART_DISCARDS,)))


@handler("EVENT_DISCARD_CITY", options=lambda state, step, data: list(dict.fromkeys(
    c.card_id for c in state.player(step.player).city)))
def _resolve_discard_city(state, step, option, data):
    state = discard_city_card(state, step.player, option)
    remaining = step.args[0] - 1
    return push(state, Pending("EVENT_DISCARD_CITY", step.player, (remaining,))) if remaining else state


@reward(TAX_RELIEF)
def _tax_relief(state, player, data):
    return push(state, *production_pendings(state, player, data))


@reward(CEILING)
def _ceiling(state, player, data):
    tokens = sum(c.tokens for c in state.player(player).city if c.card_id == "CHAPEL")
    state = draw(state, player, tokens)
    return push(state, Pending("GAIN_ANY", player, (tokens,))) if tokens else state


@reward(WEE_RUN)
def _wee_run(state, player, data):
    return push(state, Pending("EVENT_RECALL", player))


@handler("EVENT_RECALL", options=lambda state, step, data: list(dict.fromkeys(state.player(step.player).deployed)))
def _resolve_recall(state, step, option, data):
    deployed = list(state.player(step.player).deployed)
    deployed.remove(option)
    return edit(state, step.player, deployed=tuple(deployed))


def _stock_reward(event_id: str) -> RewardFn:
    limit = STOCK[event_id][0]
    return lambda state, player, data: push(state, Pending("EVENT_STOCK", player, (event_id, limit)))


for _event_id in STOCK:
    REWARDS[_event_id] = _stock_reward(_event_id)


def _stock_options(state, step, data):
    held = state.player(step.player).resources
    return [r for r in RESOURCE_NAMES if r in STOCK[step.args[0]][1] and held.get(r) > 0] + [DONE]


@handler("EVENT_STOCK", options=_stock_options)
def _resolve_stock(state, step, option, data):
    """args: (event id, items still allowed). Each resource placed is spent and scores on the event."""
    if option == DONE:
        return state
    event_id, remaining = step.args
    state = add_event_points(spend(state, step.player, option), step.player, STOCK[event_id][1][option])
    return push(state, Pending("EVENT_STOCK", step.player, (event_id, remaining - 1))) if remaining > 1 else state


@reward(MARKETING)
def _marketing(state, player, data):
    return push(state, Pending("EVENT_GIFT", player, (MARKETING_GIFTS,)))


def _gift_options(state, step, data):
    held = state.player(step.player).resources
    return [r for r in RESOURCE_NAMES if held.get(r) > 0] + [DONE]


@handler("EVENT_GIFT", options=_gift_options)
def _resolve_gift(state, step, option, data):
    if option == DONE:
        return state
    state = give_resource(spend(state, step.player, option), step.player, option)
    state = add_event_points(state, step.player, MARKETING_POINTS)
    remaining = step.args[0] - 1
    return push(state, Pending("EVENT_GIFT", step.player, (remaining,))) if remaining else state


def _tuck_reward(event_id: str) -> RewardFn:
    limit = TUCK[event_id][1]
    return lambda state, player, data: push(state, Pending("EVENT_TUCK", player, (event_id, limit)))


for _event_id in TUCK:
    REWARDS[_event_id] = _tuck_reward(_event_id)


def _tuck_options(state, step, data):
    source = TUCK[step.args[0]][0]
    player = state.player(step.player)
    ids = [c.card_id for c in player.city] if source == "city" else list(player.hand)
    return [c for c in dict.fromkeys(ids) if data.card_by_id[c].kind is CardKind.CRITTER] + [DONE]


@handler("EVENT_TUCK", options=_tuck_options)
def _resolve_tuck(state, step, option, data):
    """args: (event id, cards still allowed). The card leaves play and scores on the event."""
    if option == DONE:
        return state
    event_id, remaining = step.args
    source, _, points = TUCK[event_id]
    if source == "city":
        state, card = take_city_card(state, step.player, option)
        state = discard_cards(state, card.prisoners)
    else:
        hand = list(state.player(step.player).hand)
        hand.remove(option)
        state = edit(state, step.player, hand=tuple(hand))
    state = tuck_under_event(state, step.player, option, points)
    return push(state, Pending("EVENT_TUCK", step.player, (event_id, remaining - 1))) if remaining > 1 else state


@reward(SCROLLS)
def _scrolls(state, player, data):
    state, revealed = draw_from_deck(state, SCROLLS_REVEALED)
    return push(state, Pending("EVENT_SCROLLS", player, tuple(revealed))) if revealed else state


def _scrolls_options(state, step, data):
    room = len(state.player(step.player).hand) < HAND_LIMIT
    cards = list(dict.fromkeys(step.args))
    return ([("keep", c) for c in cards] if room else []) + [("tuck", c) for c in cards]


@handler("EVENT_SCROLLS", options=_scrolls_options)
def _resolve_scrolls(state, step, option, data):
    """args: the revealed cards still to place. Each is kept in hand or put under the event for a point."""
    action, card_id = option
    rest = list(step.args)
    rest.remove(card_id)
    if action == "keep":
        state = edit(state, step.player, hand=state.player(step.player).hand + (card_id,))
    else:
        state = tuck_under_event(state, step.player, card_id, SCROLLS_POINTS)
    return push(state, Pending("EVENT_SCROLLS", step.player, tuple(rest))) if rest else state
