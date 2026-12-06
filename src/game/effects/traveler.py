"""Traveler cards. Each takes effect once, when played."""
from dataclasses import replace

from src.game.board import discard_cards, draw_from_deck, remove_from_meadow, replenish_meadow
from src.game.city import can_add
from src.game.effects.common import (
    add_to_hand_or_discard, discard_city_card, draw, gain, gain_points, opponents,
)
from src.game.effects.core import activation, place_in_city
from src.game.effects.discard import discard_for
from src.game.locations import card_place
from src.game.pending import handler, push
from src.game.rules import can_play
from src.game.state import HAND_LIMIT, Pending
from src.game.types import CardKind

PIGEON_MAX_POINTS = 3
UNDERTAKER_DISCARDS = 3
BARD_MAX = 5
NONE = ("none",)


@activation("WANDERER")
def _wanderer(state, actor, source, depth, data):
    return draw(state, actor, 3)


@activation("SHEPHERD")
def _shepherd(state, actor, source, depth, data):
    state = gain(state, actor, "berry", 3)
    chapel_tokens = sum(c.tokens for c in state.player(actor).city if c.card_id == "CHAPEL")
    return gain_points(state, actor, chapel_tokens)


@activation("BARD")
def _bard(state, actor, source, depth, data):
    return discard_for(state, actor, "vp", BARD_MAX)


@activation("POSTAL_PIGEON")
def _pigeon(state, actor, source, depth, data):
    state, cards = draw_from_deck(state, 2)
    return push(state, Pending("PIGEON_PLAY", actor, cards)) if cards else state


def _pigeon_options(state, step, data):
    found: list = []
    for card_id in dict.fromkeys(step.args):
        card = data.card_by_id[card_id]
        if card.base_points > PIGEON_MAX_POINTS:
            continue
        if card_id == "FOOL":
            found.extend(("play", card_id, o.player_id) for o in opponents(state, step.player)
                         if can_add(o.city, card))
        elif can_play(state.player(step.player).city, card, data):
            found.append(("play", card_id, step.player))
    return found + [NONE]


@handler("PIGEON_PLAY", options=_pigeon_options)
def _resolve_pigeon(state, step, option, data):
    revealed = list(step.args)
    if option == NONE:
        return discard_cards(state, tuple(revealed))
    _, card_id, target = option
    revealed.remove(card_id)
    state = discard_cards(state, tuple(revealed))
    return place_in_city(state, step.player, target, card_id, data)


@activation("UNDERTAKER")
def _undertaker(state, actor, source, depth, data):
    count = min(UNDERTAKER_DISCARDS, len(state.meadow))
    return push(state, Pending("UNDERTAKER_DISCARD", actor, (count, -1)))


def _undertaker_options(state, step, data):
    remaining, last = step.args[0], step.args[1]
    if remaining == 0:
        return []
    latest = len(state.meadow) - remaining
    seen: set[str] = set()
    found = []
    for index in range(last + 1, latest + 1):
        if state.meadow[index] not in seen:
            seen.add(state.meadow[index])
            found.append(index)
    return found


@handler("UNDERTAKER_DISCARD", options=_undertaker_options)
def _resolve_undertaker_discard(state, step, option, data):
    remaining, _last, *picked = step.args
    picked.append(option)
    if remaining > 1:
        return push(state, Pending("UNDERTAKER_DISCARD", step.player, (remaining - 1, option, *picked)))
    cards = tuple(state.meadow[i] for i in picked)
    state = replace(state, meadow=tuple(c for i, c in enumerate(state.meadow) if i not in picked))
    state = replenish_meadow(discard_cards(state, cards))
    return push(state, Pending("UNDERTAKER_TAKE", step.player))


def _undertaker_take_options(state, step, data):
    if len(state.player(step.player).hand) >= HAND_LIMIT:
        return []
    return list(dict.fromkeys(state.meadow))


@handler("UNDERTAKER_TAKE", options=_undertaker_take_options)
def _resolve_undertaker_take(state, step, option, data):
    state = replenish_meadow(remove_from_meadow(state, (option,)))
    return add_to_hand_or_discard(state, step.player, option)


@activation("RUINS")
def _ruins(state, actor, source, depth, data):
    return push(state, Pending("RUINS_DISCARD", actor))


def _ruins_options(state, step, data):
    city = state.player(step.player).city
    found = []
    for card_id in dict.fromkeys(c.card_id for c in city):
        if data.card_by_id[card_id].kind is not CardKind.CONSTRUCTION:
            continue
        if card_id == "RUINS" and sum(1 for c in city if c.card_id == "RUINS") < 2:
            continue  # the Ruins just played cannot discard itself
        found.append(card_id)
    return found


@handler("RUINS_DISCARD", options=_ruins_options)
def _resolve_ruins(state, step, option, data):
    card = data.card_by_id[option]
    state = discard_city_card(state, step.player, option, card_place(step.player, "RUINS"))
    player = state.player(step.player)
    for resource, amount in card.cost:
        player = replace(player, resources=player.resources.add(resource, amount))
    return draw(state.with_player(player), step.player, 2)
