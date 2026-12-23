"""Visiting Destination cards, and the Ranger who moves a worker to a new place."""
from dataclasses import replace
from typing import Callable

from src.game.board import discard_cards, draw_from_deck, draw_to_hand
from src.game.data_loader import GameDataLoader
from src.game.effects.common import (
    RESOURCE_NAMES, discard_city_card, edit, give_card, give_resource, gain, gain_points, spend,
)
from src.game.effects.core import on_play, replace_city_card
from src.game.effects.events import claim_event
from src.game.events import can_claim, events_in_play
from src.game.effects.locations import visit
from src.game.effects.playing import HAND, HELD, MEADOW, do_play, play_options, without_card
from src.game.state import HAND_LIMIT, GameState, Pending, Resources
from src.game.locations import (
    OPEN_DESTINATIONS, available_places, card_place, parse_card_place, university_targets,
)
from src.game.payment import discount_options, free_payment
from src.game.pending import handler, push
from src.game.types import LocationKind

NONE = ("none",)
CEMETERY_REVEAL = 4
INN_DISCOUNT = 3
QUEEN_MAX_POINTS = 3
CHAPEL_DRAW_PER_TOKEN = 2
MONASTERY_GIVE = 2
MONASTERY_POINTS = 4
POST_OFFICE_GIVE = 2
OWNER_VISIT_POINTS = 1

DestinationFn = Callable[[GameState, int, int, GameDataLoader], GameState]
DESTINATION: dict[str, DestinationFn] = {}


def visit_place(state: GameState, player: int, place_id: str, data: GameDataLoader) -> GameState:
    """Put a worker on a location or a Destination card and queue what it gives."""
    parsed = parse_card_place(place_id)
    if parsed is None:
        return visit(state, player, place_id, data)
    owner, card_id = parsed
    if owner != player and card_id in OPEN_DESTINATIONS:
        state = gain_points(state, owner, OWNER_VISIT_POINTS)
    if card_id in ("CEMETERY", "MONASTERY"):
        index = next(i for i, c in enumerate(state.player(owner).city) if c.card_id == card_id)
        state = replace_city_card(state, owner, index, workers=state.player(owner).city[index].workers + 1)
    else:
        state = edit(state, player, deployed=state.player(player).deployed + (place_id,))
    return push(state, Pending("DESTINATION", player, (owner, card_id)))


@handler("DESTINATION")
def _destination(state, step, option, data):
    owner, card_id = step.args
    return DESTINATION[card_id](state, step.player, owner, data)


def destination(card_id: str):
    def register(fn: DestinationFn) -> DestinationFn:
        DESTINATION[card_id] = fn
        return fn
    return register


# Cemetery: reveal four cards from the deck or the discard pile, play one free, discard the rest.
@destination("CEMETERY")
def _cemetery(state, player, owner, data):
    return push(state, Pending("CEMETERY_SOURCE", player))


def _cemetery_source_options(state, step, data):
    return [name for name, pile in (("deck", state.deck), ("discard", state.discard)) if pile]


@handler("CEMETERY_SOURCE", options=_cemetery_source_options)
def _resolve_cemetery_source(state, step, option, data):
    if option == "deck":
        state, revealed = draw_from_deck(state, CEMETERY_REVEAL)
    else:
        revealed = state.discard[-CEMETERY_REVEAL:]
        state = replace(state, discard=state.discard[:len(state.discard) - len(revealed)])
    return push(state, Pending("CEMETERY_PLAY", step.player, tuple(revealed)))


def _cemetery_play_options(state, step, data):
    found = play_options(state, step.player, [(c, HELD) for c in step.args], lambda p, card: [free_payment()], data)
    return found + [NONE]


@handler("CEMETERY_PLAY", options=_cemetery_play_options)
def _resolve_cemetery_play(state, step, option, data):
    if option == NONE:
        return discard_cards(state, step.args)
    state = discard_cards(state, without_card(list(step.args), option[1]))
    return do_play(state, step.player, option, data)


# Chapel: add a point token, then draw two cards for every token on it.
@destination("CHAPEL")
def _chapel(state, player, owner, data):
    index = next(i for i, c in enumerate(state.player(owner).city) if c.card_id == "CHAPEL")
    tokens = state.player(owner).city[index].tokens + 1
    state = replace_city_card(state, owner, index, tokens=tokens)
    return draw_to_hand(state, player, CHAPEL_DRAW_PER_TOKEN * tokens)


# Inn: play a Meadow card for three resources less.
@destination("INN")
def _inn(state, player, owner, data):
    return push(state, Pending("INN_PLAY", player))


def _inn_options(state, step, data):
    return play_options(state, step.player, [(c, MEADOW) for c in state.meadow],
                        lambda p, card: discount_options(p, card, INN_DISCOUNT), data)


@handler("INN_PLAY", options=_inn_options)
def _resolve_inn(state, step, option, data):
    return do_play(state, step.player, option, data)


# Queen: play a card worth at most three base points from the hand or the Meadow for free.
@destination("QUEEN")
def _queen(state, player, owner, data):
    return push(state, Pending("QUEEN_PLAY", player))


def _queen_options(state, step, data):
    cards = [(c, HAND) for c in state.player(step.player).hand] + [(c, MEADOW) for c in state.meadow]
    cheap = [(c, src) for c, src in cards if data.card_by_id[c].base_points <= QUEEN_MAX_POINTS]
    return play_options(state, step.player, cheap, lambda p, card: [free_payment()], data)


@handler("QUEEN_PLAY", options=_queen_options)
def _resolve_queen(state, step, option, data):
    return do_play(state, step.player, option, data)


# Lookout: copy a Basic or Forest location.
@destination("LOOKOUT")
def _lookout(state, player, owner, data):
    return push(state, Pending("COPY_LOCATION", player))


def copyable_locations(state: GameState, data: GameDataLoader) -> list[str]:
    return ([loc.location_id for loc in data.locations_of(LocationKind.BASIC)] + list(state.forest))


@handler("COPY_LOCATION", options=lambda state, step, data: copyable_locations(state, data))
def _resolve_copy_location(state, step, option, data):
    return push(state, Pending("LOCATION", step.player, (option,)))


# Monastery: give two resources to an opponent for four points.
@destination("MONASTERY")
def _monastery(state, player, owner, data):
    return push(state, Pending("MONASTERY_GIVE", player, (MONASTERY_GIVE,)))


def _held_resources(state, step, data):
    return [r for r in RESOURCE_NAMES if state.player(step.player).resources.get(r) > 0]


@handler("MONASTERY_GIVE", options=_held_resources)
def _resolve_monastery_give(state, step, option, data):
    state = give_resource(spend(state, step.player, option), step.player, option)
    remaining = step.args[0] - 1
    if remaining:
        return push(state, Pending("MONASTERY_GIVE", step.player, (remaining,)))
    return gain_points(state, step.player, MONASTERY_POINTS)


# Post Office: give an opponent two cards, discard any number, then draw up to the hand limit.
@destination("POST_OFFICE")
def _post_office(state, player, owner, data):
    return push(state, Pending("POST_GIVE", player, (POST_OFFICE_GIVE,)))


def _hand_options(state, step, data):
    return list(dict.fromkeys(state.player(step.player).hand))


@handler("POST_GIVE", options=_hand_options)
def _resolve_post_give(state, step, option, data):
    hand = without_card(list(state.player(step.player).hand), option)
    state = give_card(edit(state, step.player, hand=hand), step.player, option)
    remaining = step.args[0] - 1
    if remaining:
        return push(state, Pending("POST_GIVE", step.player, (remaining,)))
    return push(state, Pending("DISCARD_FOR", step.player, ("none", HAND_LIMIT, 0)), Pending("POST_DRAW", step.player))


@handler("POST_DRAW")
def _resolve_post_draw(state, step, option, data):
    return draw_to_hand(state, step.player, HAND_LIMIT - len(state.player(step.player).hand))


# Storehouse: take everything stored on it.
@destination("STOREHOUSE")
def _storehouse(state, player, owner, data):
    index = next(i for i, c in enumerate(state.player(owner).city) if c.card_id == "STOREHOUSE")
    stored = state.player(owner).city[index].stored
    state = replace_city_card(state, owner, index, stored=Resources())
    return edit(state, player, resources=state.player(player).resources.plus(stored))


# University: discard a Construction or Critter for its cost back, one resource of choice and one point.
@destination("UNIVERSITY")
def _university(state, player, owner, data):
    return push(state, Pending("UNIVERSITY_DISCARD", player, (owner,)))


@handler("UNIVERSITY_DISCARD", options=lambda state, step, data: university_targets(state.player(step.player).city, data))
def _resolve_university(state, step, option, data):
    player_id = step.player
    refund = data.card_by_id[option].cost
    state = discard_city_card(state, player_id, option, card_place(player_id, "UNIVERSITY"))
    for resource, amount in refund:
        state = gain(state, player_id, resource, amount)
    state = gain_points(state, player_id, 1)
    return push(state, Pending("GAIN_ANY", player_id, (1,)))


# Ranger: move one deployed worker to a new place.
@on_play("RANGER")
def _ranger(state, actor, data):
    return push(state, Pending("RANGER_PICK", actor))


def _without_worker(state: GameState, player_id: int, place: str) -> GameState:
    deployed = list(state.player(player_id).deployed)
    deployed.remove(place)
    return edit(state, player_id, deployed=tuple(deployed))


def _ranger_places(state: GameState, player_id: int, data: GameDataLoader) -> list[str]:
    """Where a moved worker may go: every open place, and every event the player can claim."""
    events = [e.event_id for e in events_in_play(state, data) if can_claim(state, player_id, e, data)]
    return available_places(state, player_id, data) + events


def _ranger_pick_options(state, step, data):
    """Deployed workers that have somewhere new to go. A worker may leave an event; the event stays claimed."""
    found = []
    for place in dict.fromkeys(state.player(step.player).deployed):
        after = _without_worker(state, step.player, place)
        if any(p != place for p in _ranger_places(after, step.player, data)):
            found.append(place)
    return found


@handler("RANGER_PICK", options=_ranger_pick_options)
def _resolve_ranger_pick(state, step, option, data):
    return push(state, Pending("RANGER_PLACE", step.player, (option,)))


def _ranger_place_options(state, step, data):
    """args: (the place the worker leaves,). The worker stands there until its new place is chosen."""
    lifted = _without_worker(state, step.player, step.args[0])
    return [p for p in _ranger_places(lifted, step.player, data) if p != step.args[0]]


@handler("RANGER_PLACE", options=_ranger_place_options)
def _resolve_ranger_place(state, step, option, data):
    state = _without_worker(state, step.player, step.args[0])
    if option in data.event_by_id:
        return claim_event(state, step.player, option, data)
    return visit_place(state, step.player, option, data)
