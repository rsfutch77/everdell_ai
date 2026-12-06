"""Production cards. Each activates when played and again during Prepare for Season.

`actor` receives the benefit; conditions (a Farm in the city) are read from the city the
card is in, which differs from the actor's only for a Miner Mole copy."""
from src.game.board import draw_from_deck
from src.game.effects.common import (
    RESOURCE_NAMES, add_to_hand_or_discard, draw, gain, gain_points, give_card, opponents, spend,
)
from src.game.effects.core import activation, can_activate, production_cards, replace_city_card
from src.game.pending import handler, push
from src.game.state import GameState, Pending
from src.game.types import Resource

MAX_DEPTH = 1  # Chip Sweep and Miner Mole may not chain more than this deep through each other
STORE_AMOUNT = {"twig": 3, "resin": 2, "pebble": 1, "berry": 2}


def _farms(state: GameState, source: int) -> int:
    return state.player(source).count_in_city("FARM")


def _simple(resource: str, amount: int):
    def fn(state, actor, source, depth, data):
        return gain(state, actor, resource, amount)
    return fn


for _card, (_res, _n) in {
    "FARM": ("berry", 1), "MINE": ("pebble", 1), "RESIN_REFINERY": ("resin", 1), "TWIG_BARGE": ("twig", 2),
}.items():
    activation(_card)(_simple(_res, _n))


@activation("GENERAL_STORE")
def _general_store(state, actor, source, depth, data):
    return gain(state, actor, "berry", 2 if _farms(state, source) else 1)


@activation("FAIRGROUNDS")
def _fairgrounds(state, actor, source, depth, data):
    return draw(state, actor, 2)


@activation("BARGE_TOAD")
def _barge_toad(state, actor, source, depth, data):
    return gain(state, actor, "twig", 2 * _farms(state, source))


@activation("HUSBAND")
def _husband(state, actor, source, depth, data):
    if not can_activate(state, source, "HUSBAND"):
        return state
    return push(state, Pending("GAIN_ANY", actor, (1,)))


@activation("CHIP_SWEEP")
def _chip_sweep(state, actor, source, depth, data):
    return push(state, Pending("CHIP_SWEEP", actor, (depth,)))


def _chip_sweep_options(state, step, data):
    depth = step.args[0]
    found = []
    for card_id in dict.fromkeys(production_cards(state, step.player, data)):
        if card_id == "CHIP_SWEEP" or (card_id == "MINER_MOLE" and depth >= MAX_DEPTH):
            continue
        if can_activate(state, step.player, card_id):
            found.append(card_id)
    return found


@handler("CHIP_SWEEP", options=_chip_sweep_options)
def _resolve_chip_sweep(state, step, option, data):
    return push(state, Pending("ACTIVATE", step.player, (step.player, option, step.args[0] + 1)))


@activation("MINER_MOLE")
def _miner_mole(state, actor, source, depth, data):
    return push(state, Pending("MINER_MOLE", actor, (depth,)))


def _miner_mole_options(state, step, data):
    depth = step.args[0]
    found = []
    for opp in opponents(state, step.player):
        for card_id in dict.fromkeys(production_cards(state, opp.player_id, data)):
            if card_id in ("MINER_MOLE", "STOREHOUSE") or (card_id == "CHIP_SWEEP" and depth >= MAX_DEPTH):
                continue
            if can_activate(state, opp.player_id, card_id):
                found.append((opp.player_id, card_id))
    return found


@handler("MINER_MOLE", options=_miner_mole_options)
def _resolve_miner_mole(state, step, option, data):
    source, card_id = option
    return push(state, Pending("ACTIVATE", step.player, (source, card_id, step.args[0] + 1)))


def _pay_for_points(card_id: str, resource: str, limit: int, kind: str):
    """Doctor and Woodcarver: pay up to `limit` of a resource for 1 point token each."""
    def options(state, step, data):
        return list(range(min(limit, state.player(step.player).resources.get(resource)) + 1))

    @handler(kind, options=options)
    def resolve(state, step, option, data):
        if option == 0:
            return state
        return gain_points(spend(state, step.player, resource, option), step.player, option)

    @activation(card_id)
    def activate(state, actor, source, depth, data):
        return push(state, Pending(kind, actor))


_pay_for_points("DOCTOR", "berry", 3, "DOCTOR_PAY")
_pay_for_points("WOODCARVER", "twig", 3, "WOODCARVER_PAY")


@activation("PEDDLER")
def _peddler(state, actor, source, depth, data):
    return push(state, Pending("PEDDLER_TRADE", actor, (2,)))


def _peddler_options(state, step, data):
    res = state.player(step.player).resources
    found: list = [("skip",)]
    for pay in RESOURCE_NAMES:
        if res.get(pay) > 0:
            found.extend(("trade", pay, get) for get in RESOURCE_NAMES if get != pay)
    return found


@handler("PEDDLER_TRADE", options=_peddler_options)
def _resolve_peddler(state, step, option, data):
    if option[0] == "skip":
        return state
    _, pay, get = option
    state = gain(spend(state, step.player, pay), step.player, get)
    left = step.args[0] - 1
    return push(state, Pending("PEDDLER_TRADE", step.player, (left,))) if left > 0 else state


@activation("MONK")
def _monk(state, actor, source, depth, data):
    return push(state, Pending("MONK_GIVE", actor))


def _monk_options(state, step, data):
    berries = state.player(step.player).resources.berry
    found: list = [(0, -1)]
    for opp in opponents(state, step.player, active_only=True):
        found.extend((n, opp.player_id) for n in range(1, min(2, berries) + 1))
    return found


@handler("MONK_GIVE", options=_monk_options)
def _resolve_monk(state, step, option, data):
    berries, opp = option
    if berries == 0:
        return state
    state = gain(spend(state, step.player, "berry", berries), opp, "berry", berries)
    return gain_points(state, step.player, 2 * berries)


@activation("TEACHER")
def _teacher(state, actor, source, depth, data):
    state, cards = draw_from_deck(state, 2)
    return push(state, Pending("TEACHER_KEEP", actor, cards)) if cards else state


def _teacher_options(state, step, data):
    return [("keep", i) for i, c in enumerate(step.args) if c not in step.args[:i]]


@handler("TEACHER_KEEP", options=_teacher_options)
def _resolve_teacher(state, step, option, data):
    _, index = option
    state = add_to_hand_or_discard(state, step.player, step.args[index])
    for i, card_id in enumerate(step.args):
        if i != index:
            state = give_card(state, step.player, card_id)
    return state


@activation("STOREHOUSE")
def _storehouse(state, actor, source, depth, data):
    return push(state, Pending("STOREHOUSE_STORE", actor))


@handler("STOREHOUSE_STORE", options=lambda state, step, data: list(RESOURCE_NAMES))
def _resolve_storehouse(state, step, option, data):
    player = state.player(step.player)
    index = next(i for i, c in enumerate(player.city) if c.card_id == "STOREHOUSE")
    stored = player.city[index].stored.add(Resource(option), STORE_AMOUNT[option])
    return replace_city_card(state, step.player, index, stored=stored)
