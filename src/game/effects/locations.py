"""What a worker gets from a basic, forest, Haven or Journey location."""
from dataclasses import replace

from src.game.board import remove_from_meadow, replenish_meadow
from src.game.data_loader import GameDataLoader
from src.game.effects.common import add_to_hand_or_discard, draw, edit, gain, gain_points
from src.game.effects.discard import discard_for
from src.game.effects.playing import HELD, do_play, play_options
from src.game.payment import discount_options
from src.game.pending import handler, push
from src.game.state import GameState, Pending
from src.game.types import LocationKind

HAVEN_MAX_DISCARD = 8
FOREST_DISCARD_ANY_MAX = 8


def visit(state: GameState, player: int, location_id: str, data: GameDataLoader) -> GameState:
    """Put a worker on `location_id` and queue everything it gives."""
    loc = data.location_by_id[location_id]
    state = edit(state, player, deployed=state.player(player).deployed + (location_id,))
    if loc.kind is LocationKind.JOURNEY:
        return push(state, Pending("JOURNEY", player, (loc.journey_cost, loc.journey_cost)))
    return push(state, Pending("LOCATION", player, (location_id,)))


def apply_gains(state: GameState, player: int, loc) -> GameState:
    for resource, amount in loc.gains:
        state = gain(state, player, resource, amount)
    if loc.gain_card:
        state = draw(state, player, loc.gain_card)
    if loc.gain_vp:
        state = gain_points(state, player, loc.gain_vp)
    if loc.gain_any:
        state = push(state, Pending("GAIN_ANY", player, (loc.gain_any,)))
    return state


@handler("LOCATION")
def _location(state, step, option, data):
    """args: (location id,). Fixed gains first, then the location's own effect."""
    loc = data.location_by_id[step.args[0]]
    state = apply_gains(state, step.player, loc)
    effect = _EFFECTS.get(loc.effect)
    return effect(state, step.player, data) if effect else state


def _haven(state, player, data):
    return discard_for(state, player, "any_half", HAVEN_MAX_DISCARD)


def _discard_any_draw_two(state, player, data):
    return discard_for(state, player, "draw2", FOREST_DISCARD_ANY_MAX)


def _discard_three_gain_any(state, player, data):
    return discard_for(state, player, "any", 3)


def _copy_basic(state, player, data):
    return push(state, Pending("COPY_BASIC", player))


def _meadow_two(state, player, data):
    return push(state, Pending("MEADOW_PICK", player))


_EFFECTS = {
    "discard_two_gain_any": _haven,
    "discard_any_draw_two_each": _discard_any_draw_two,
    "discard_up_to_three_gain_any_each": _discard_three_gain_any,
    "copy_basic": _copy_basic,
    "meadow_two_play_one_discount": _meadow_two,
}


def _basic_options(state, step, data):
    return [loc.location_id for loc in data.locations_of(LocationKind.BASIC)]


@handler("COPY_BASIC", options=_basic_options)
def _resolve_copy(state, step, option, data):
    return apply_gains(state, step.player, data.location_by_id[option])


def _journey_options(state, step, data):
    return list(dict.fromkeys(state.player(step.player).hand))


@handler("JOURNEY", options=_journey_options)
def _resolve_journey(state, step, option, data):
    """args: (cards still to discard, points). The worker stays on the Journey and its points
    are scored at the end of the game."""
    remaining, points = step.args
    hand = list(state.player(step.player).hand)
    hand.remove(option)
    state = edit(state, step.player, hand=tuple(hand))
    state = replace(state, discard=state.discard + (option,))
    if remaining > 1:
        return push(state, Pending("JOURNEY", step.player, (remaining - 1, points)))
    return state


def _meadow_pair_options(state, step, data):
    meadow = state.meadow
    pairs = {tuple(sorted((meadow[i], meadow[j]))) for i in range(len(meadow)) for j in range(i + 1, len(meadow))}
    return sorted(pairs)


@handler("MEADOW_PICK", options=_meadow_pair_options)
def _resolve_meadow_pick(state, step, option, data):
    """Take two meadow cards; the acting player then plays one for one resource less."""
    state = replenish_meadow(remove_from_meadow(state, option))
    return push(state, Pending("MEADOW_PLAY", step.player, tuple(option)))


NO_PLAY = ("none",)


def _meadow_play_options(state, step, data):
    """Each affordable way to play one of the two cards for one resource less, or keep both in hand."""
    candidates = [(c, HELD) for c in step.args]
    found = play_options(state, step.player, candidates, lambda p, card: discount_options(p, card, 1), data)
    return found + [NO_PLAY]


@handler("MEADOW_PLAY", options=_meadow_play_options)
def _resolve_meadow_play(state, step, option, data):
    """args: the two cards. One is played at a discount and the other goes to the hand."""
    cards = list(step.args)
    if option != NO_PLAY:
        cards.remove(option[1])
    for other in cards:
        state = add_to_hand_or_discard(state, step.player, other)
    return state if option == NO_PLAY else do_play(state, step.player, option, data)
