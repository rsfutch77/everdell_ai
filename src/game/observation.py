"""What one player can see. The agent receives only this, never a `GameState`."""
from dataclasses import dataclass

from src.game.state import CityCard, GameState, Resources
from src.game.types import Season


@dataclass(frozen=True)
class PublicPlayer:
    """Everything about a player that anyone at the table can see."""

    player_id: int
    hand_size: int
    city: tuple[CityCard, ...]
    resources: Resources
    point_tokens: int
    season: Season
    workers_total: int
    deployed: tuple[str, ...]
    events: tuple[str, ...]
    event_points: int
    tucked: tuple[str, ...]
    passed: bool


@dataclass(frozen=True)
class Observation:
    viewer: int
    hand: tuple[str, ...]  # the viewer's own hand
    players: tuple[PublicPlayer, ...]
    meadow: tuple[str, ...]
    forest: tuple[str, ...]
    special_events: tuple[str, ...]
    claimed_events: tuple[tuple[str, int], ...]
    deck_size: int  # the order and contents of the deck are hidden
    discard_size: int  # the discard pile is face down
    current_player: int
    turn: int
    pending_kind: str  # the decision being made, "" when none
    pending_player: int  # who is deciding, -1 when none
    pending_args: tuple  # visible only to the player deciding, since it can hold hidden cards


def observe(state: GameState, viewer: int) -> Observation:
    """Build the view of `state` for player `viewer`, leaving out hidden information."""
    players = tuple(
        PublicPlayer(
            player_id=p.player_id, hand_size=len(p.hand), city=p.city, resources=p.resources,
            point_tokens=p.point_tokens, season=p.season, workers_total=p.workers_total,
            deployed=p.deployed, events=p.events,
            event_points=p.event_points, tucked=p.tucked, passed=p.passed,
        )
        for p in state.players
    )
    top = state.pending[0] if state.pending else None
    return Observation(
        viewer=viewer, hand=state.player(viewer).hand, players=players, meadow=state.meadow,
        forest=state.forest, special_events=state.special_events,
        claimed_events=state.claimed_events, deck_size=len(state.deck),
        discard_size=len(state.discard), current_player=state.current_player, turn=state.turn,
        pending_kind=top.kind if top else "", pending_player=top.player if top else -1,
        pending_args=top.args if top and top.player == viewer else (),
    )
