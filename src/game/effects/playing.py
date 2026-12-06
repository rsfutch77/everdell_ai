"""Playing a card as part of an effect: from the hand, the meadow or a set of cards already taken out."""
from typing import Callable

from src.game.actions import Payment
from src.game.board import discard_cards, remove_from_meadow, replenish_meadow
from src.game.city import can_add
from src.game.data_loader import CardDef, GameDataLoader
from src.game.effects.common import edit, give_resource, opponents
from src.game.effects.core import place_in_city
from src.game.payment import settle_payment
from src.game.rules import can_play
from src.game.state import GameState, PlayerState

HAND = "hand"
MEADOW = "meadow"
HELD = "held"  # already out of every pile, for example revealed by the Cemetery
FOOL = "FOOL"
SHEPHERD = "SHEPHERD"

PaymentsFn = Callable[[PlayerState, CardDef], list[Payment]]


def play_options(state: GameState, player_id: int, candidates: list[tuple[str, str]],
                 payments: PaymentsFn, data: GameDataLoader) -> list[tuple]:
    """Every ("play", card_id, payment, target, source) the player could do with `candidates`.

    `candidates` holds (card_id, source) pairs; `payments` lists the ways to pay for a card."""
    player = state.player(player_id)
    found: list[tuple] = []
    for card_id, source in dict.fromkeys(candidates):
        card = data.card_by_id[card_id]
        for payment in payments(player, card):
            after, _ = settle_payment(player, payment)
            if card_id == FOOL:
                found.extend(("play", card_id, payment, o.player_id, source)
                             for o in opponents(state, player_id) if can_add(o.city, card))
            elif can_play(after.city, card, data):
                found.append(("play", card_id, payment, player_id, source))
    return found


def pay_for_card(state: GameState, player_id: int, card_id: str, payment: Payment) -> GameState:
    """Spend `payment`. The berries paid for a Shepherd go to an opponent instead of the supply."""
    player, discarded = settle_payment(state.player(player_id), payment)
    state = discard_cards(state.with_player(player), discarded)
    if card_id == SHEPHERD and payment.cost.berry:
        state = give_resource(state, player_id, "berry", payment.cost.berry)
    return state


def do_play(state: GameState, player_id: int, option: tuple, data: GameDataLoader) -> GameState:
    """Pay for and place the card named by a `play_options` entry."""
    _, card_id, payment, target, source = option
    state = pay_for_card(state, player_id, card_id, payment)
    if source == HAND:
        hand = list(state.player(player_id).hand)
        hand.remove(card_id)
        state = edit(state, player_id, hand=tuple(hand))
    elif source == MEADOW:
        state = replenish_meadow(remove_from_meadow(state, (card_id,)))
    return place_in_city(state, player_id, target, card_id, data)


def without_card(cards: list[str], card_id: str) -> tuple[str, ...]:
    """`cards` with one copy of `card_id` removed."""
    rest = list(cards)
    rest.remove(card_id)
    return tuple(rest)


