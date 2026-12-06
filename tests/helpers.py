"""Builders for test states."""
from dataclasses import replace

from src.game.board import setup_game
from src.game.data_loader import GameDataLoader
from src.game.state import CityCard, GameState, PlayerState, Resources


def city_of(*card_ids: str, **flags) -> tuple[CityCard, ...]:
    return tuple(CityCard(c, **flags) for c in card_ids)


def make_player(player_id: int = 0, **fields) -> PlayerState:
    """A bare player: no cards, no resources, unless given."""
    return PlayerState(player_id=player_id, **fields)


def rich() -> Resources:
    return Resources(twig=9, resin=9, pebble=9, berry=9)


def make_state(data: GameDataLoader, p0: dict | None = None, p1: dict | None = None,
               seed: int = 1, **state_fields) -> GameState:
    """A fresh 2-player game with the given fields overridden on each player.

    The meadow is empty unless given, so only the cards a test sets up are playable."""
    state_fields.setdefault("meadow", ())
    state = setup_game(data, seed=seed)
    players = (
        replace(state.player(0), **{"hand": (), **(p0 or {})}),
        replace(state.player(1), **{"hand": (), **(p1 or {})}),
    )
    return replace(state, players=players, **state_fields)


def play_base(state: GameState, data: GameDataLoader, card_id: str, source=None, payment_kind=None) -> GameState:
    """Play `card_id` by paying its printed cost (or the first payment of `payment_kind`)."""
    from src.game.actions import CardSource, PaymentKind, PlayCard
    from src.game.engine import apply_action, legal_actions

    source = source or CardSource.HAND
    kind = payment_kind or PaymentKind.BASE
    for action in legal_actions(state, data):
        if isinstance(action, PlayCard) and action.card_id == card_id and action.source is source \
                and action.payment.kind is kind:
            return apply_action(state, action, data)
    raise AssertionError(f"no legal {kind} play of {card_id} from {source}")


def choose(state: GameState, data: GameDataLoader, option) -> GameState:
    from src.game.actions import Choose
    from src.game.engine import apply_action

    return apply_action(state, Choose(option), data)


def options_now(state: GameState, data: GameDataLoader) -> list:
    from src.game.actions import Choose
    from src.game.engine import legal_actions

    return [a.option for a in legal_actions(state, data) if isinstance(a, Choose)]
