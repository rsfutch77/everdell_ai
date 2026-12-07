"""Move previews that cannot see hidden information.

`sample_state` deals the cards the viewer cannot see (the deck, the face-down discard pile and
opponents' hands) at random from the pool of unseen cards. A preview applies a move to that
sampled world, so a move that draws cards never reveals what the real deck holds.

Only the decision on top of the pending stack is carried over, since deeper steps of an effect
are not part of an observation."""
import random
from collections import Counter
from dataclasses import replace

from src.game.actions import Action
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action
from src.game.errors import IllegalActionError
from src.game.observation import Observation
from src.game.state import GameState, Pending, PlayerState


# Decisions whose arguments name cards without revealing them (the cards are already in a city).
NAMES_ONLY = ("PRODUCTION_ORDER",)


def unseen_cards(obs: Observation, data: GameDataLoader) -> list[str]:
    """Every card the viewer cannot place: the full deck minus the hand, cities, meadow,
    prisoners, tucked cards and cards revealed to the viewer by the decision in progress."""
    seen = Counter(obs.hand) + Counter(obs.meadow)
    for player in obs.players:
        seen += Counter(c.card_id for c in player.city) + Counter(player.tucked)
        for card in player.city:
            seen += Counter(card.prisoners)
    if obs.pending_player == obs.viewer and obs.pending_kind not in NAMES_ONLY:
        seen += Counter(a for a in _flatten(obs.pending_args) if a in data.card_by_id)
    pool = Counter(data.deck_card_ids()) - seen
    return sorted(pool.elements())


def sample_state(obs: Observation, data: GameDataLoader, rng: random.Random) -> GameState:
    """A full state consistent with what the viewer can see, with the hidden cards dealt at random."""
    if obs.pending_kind and obs.pending_player != obs.viewer:
        raise IllegalActionError("cannot preview while another player is deciding")
    pool = unseen_cards(obs, data)
    hidden_total = obs.deck_size + obs.discard_size + sum(
        p.hand_size for p in obs.players if p.player_id != obs.viewer)
    if len(pool) != hidden_total:
        raise IllegalActionError(f"{len(pool)} unseen cards but {hidden_total} hidden slots")
    rng.shuffle(pool)
    players, at = [], 0
    for p in obs.players:
        if p.player_id == obs.viewer:
            hand = obs.hand
        else:
            hand, at = tuple(pool[at:at + p.hand_size]), at + p.hand_size
        players.append(PlayerState(
            player_id=p.player_id, hand=hand, city=p.city, resources=p.resources,
            point_tokens=p.point_tokens, season=p.season, workers_total=p.workers_total,
            deployed=p.deployed, events=p.events, event_points=p.event_points, tucked=p.tucked,
            passed=p.passed))
    discard = tuple(pool[at:at + obs.discard_size])
    deck = tuple(pool[at + obs.discard_size:])
    pending = (Pending(obs.pending_kind, obs.pending_player, obs.pending_args),) if obs.pending_kind else ()
    return GameState(
        players=tuple(players), deck=deck, discard=discard, meadow=obs.meadow, forest=obs.forest,
        special_events=obs.special_events, claimed_events=obs.claimed_events,
        current_player=obs.current_player, turn=obs.turn, seed=rng.randrange(1 << 30), pending=pending)


def preview(obs: Observation, action: Action, data: GameDataLoader, rng: random.Random) -> GameState:
    """The state after `action` in one sampled world."""
    return apply_action(sample_state(obs, data, rng), action, data)


def preview_many(obs: Observation, action: Action, data: GameDataLoader, rng: random.Random,
                 samples: int) -> list[GameState]:
    return [preview(obs, action, data, rng) for _ in range(samples)]


def _flatten(value):
    if isinstance(value, (tuple, list)):
        for item in value:
            yield from _flatten(item)
    else:
        yield value
