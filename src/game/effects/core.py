"""Putting a card into a city and queueing everything it sets off."""
from dataclasses import replace
from typing import Callable

from src.game.city import HUSBAND, add_to_city, pairs
from src.game.data_loader import GameDataLoader
from src.game.pending import handler, push
from src.game.state import GameState, Pending
from src.game.types import CardCategory, CardKind

# fn(state, actor, source_player, depth, data) -> state. `actor` gains the benefit;
# `source_player` is the city the card sits in (they differ for Miner Mole copies).
ActivateFn = Callable[[GameState, int, int, int, GameDataLoader], GameState]
ACTIVATE: dict[str, ActivateFn] = {}
ON_PLAY: dict[str, Callable[[GameState, int, GameDataLoader], GameState]] = {}

# Governance cards that react to another card being played: card_id -> kinds that set them off.
TRIGGER_CARDS: dict[str, tuple[CardKind, ...]] = {
    "HISTORIAN": (CardKind.CRITTER, CardKind.CONSTRUCTION),
    "SHOPKEEPER": (CardKind.CRITTER,),
    "COURTHOUSE": (CardKind.CONSTRUCTION,),
}


def activation(card_id: str) -> Callable[[ActivateFn], ActivateFn]:
    def register(fn: ActivateFn) -> ActivateFn:
        ACTIVATE[card_id] = fn
        return fn
    return register


def on_play(card_id: str):
    def register(fn):
        ON_PLAY[card_id] = fn
        return fn
    return register


def can_activate(state: GameState, source: int, card_id: str) -> bool:
    """Whether the copy of `card_id` in `source`'s city would do anything (Husband needs a pair and a Farm)."""
    city = state.player(source).city
    if card_id == HUSBAND:
        return pairs(city) >= 1 and any(c.card_id == "FARM" for c in city)
    return True


def production_cards(state: GameState, player_id: int, data: GameDataLoader) -> list[str]:
    """Card ids of the green Production cards in a city, in city order."""
    return [c.card_id for c in state.player(player_id).city
            if data.card_by_id[c.card_id].category is CardCategory.PRODUCTION]


def production_pendings(state: GameState, player_id: int, data: GameDataLoader) -> tuple[Pending, ...]:
    """The steps that activate every Production card in a city (Prepare for Season in spring and autumn).

    Only as many Husbands as there are Husband and Wife pairs activate."""
    steps: list[Pending] = []
    husbands_left = pairs(state.player(player_id).city)
    for card_id in production_cards(state, player_id, data):
        if card_id == HUSBAND:
            if husbands_left == 0:
                continue
            husbands_left -= 1
        steps.append(Pending("ACTIVATE", player_id, (player_id, card_id, 0)))
    return tuple(steps)


@handler("ACTIVATE")
def _run_activation(state, step, option, data):
    source, card_id, depth = step.args
    return ACTIVATE[card_id](state, step.player, source, depth, data)


@handler("ON_PLAY")
def _run_on_play(state, step, option, data):
    return ON_PLAY[step.args[0]](state, step.player, data)


def place_in_city(state: GameState, actor: int, target: int, card_id: str,
                  data: GameDataLoader) -> GameState:
    """Add `card_id` to `target`'s city and queue the card's own effect and then the triggers.

    A card never sets off its own trigger."""
    before = state.player(target).city
    state = state.with_player(add_to_city(state.player(target), card_id))
    played = data.card_by_id[card_id]
    steps: list[Pending] = []
    if actor == target:
        steps.extend(_own_effect(card_id, before, state.player(target).city, played.category, actor))
    actor_city = state.player(actor).city
    for trigger_id, kinds in TRIGGER_CARDS.items():
        copies = sum(1 for c in actor_city if c.card_id == trigger_id) - (1 if card_id == trigger_id else 0)
        if copies > 0 and played.kind in kinds:
            steps.append(Pending("TRIGGER", actor, (trigger_id,)))
    return push(state, *steps)


def _own_effect(card_id, before, after, category, actor) -> list[Pending]:
    steps: list[Pending] = []
    if card_id in ON_PLAY:
        steps.append(Pending("ON_PLAY", actor, (card_id,)))
    if card_id in ACTIVATE and category in (CardCategory.PRODUCTION, CardCategory.TRAVELER):
        if card_id == HUSBAND and pairs(after) <= pairs(before):
            return steps  # an unpaired Husband does nothing
        steps.append(Pending("ACTIVATE", actor, (actor, card_id, 0)))
    return steps


def replace_city_card(state: GameState, player_id: int, index: int, **changes) -> GameState:
    """Change fields of the city card at `index`."""
    player = state.player(player_id)
    city = list(player.city)
    city[index] = replace(city[index], **changes)
    return state.with_player(replace(player, city=tuple(city)))
