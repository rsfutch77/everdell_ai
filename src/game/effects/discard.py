"""Discarding cards from hand in return for a reward: Bard, Haven and some forest locations."""
from dataclasses import replace

from src.game.effects.common import draw, edit, gain_points
from src.game.pending import handler, push
from src.game.state import GameState, Pending

DONE = ("done",)


def discard_for(state: GameState, player: int, reward: str, max_cards: int) -> GameState:
    """Queue a decision to discard up to `max_cards` cards for `reward`.

    Rewards: "none" (nothing), "vp" (a point token each), "draw2" (two cards each), "any" (one resource of
    choice each), "any_half" (one resource of choice for every two cards)."""
    return push(state, Pending("DISCARD_FOR", player, (reward, max_cards, 0)))


def _options(state, step, data):
    hand = state.player(step.player).hand
    return list(dict.fromkeys(hand)) + [DONE]


def _finish(state: GameState, player: int, reward: str, count: int) -> GameState:
    if count == 0:
        return state
    if reward == "none":
        return state
    if reward == "vp":
        return gain_points(state, player, count)
    if reward == "draw2":
        return draw(state, player, 2 * count)
    amount = count // 2 if reward == "any_half" else count
    return push(state, Pending("GAIN_ANY", player, (amount,))) if amount else state


@handler("DISCARD_FOR", options=_options)
def _resolve(state, step, option, data):
    reward, max_cards, taken = step.args
    if option == DONE:
        return _finish(state, step.player, reward, taken)
    hand = list(state.player(step.player).hand)
    hand.remove(option)
    state = edit(state, step.player, hand=tuple(hand))
    state = replace(state, discard=state.discard + (option,))
    taken += 1
    if taken >= max_cards or not hand:
        return _finish(state, step.player, reward, taken)
    return push(state, Pending("DISCARD_FOR", step.player, (reward, max_cards, taken)))
