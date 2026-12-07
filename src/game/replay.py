"""Replay a recorded game through the engine and report the first place it diverges."""
import hashlib
import json
from dataclasses import dataclass

from src.game.actions import Action
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.errors import IllegalActionError
from src.game.record import GameRecord, PlayerLabel, Step, encode
from src.game.scoring import final_score, winners
from src.game.state import GameState


def acting_player(state: GameState) -> int:
    """Who must act now: the player a pending decision waits on, else the current player."""
    return state.pending[0].player if state.pending else state.current_player


def snapshot(state: GameState) -> dict:
    """The comparable facts of a state, with hidden cards included. Order inside a pile that
    players cannot see is left out, so a record from a web game can match it."""
    players = []
    for p in state.players:
        players.append({
            "hand": sorted(p.hand), "city": sorted(c.card_id for c in p.city),
            "resources": [p.resources.twig, p.resources.resin, p.resources.pebble, p.resources.berry],
            "tokens": p.point_tokens, "workers": p.workers_total, "deployed": sorted(p.deployed),
            "events": sorted(p.events), "event_points": p.event_points, "season": int(p.season),
            "passed": p.passed,
        })
    return {
        "players": players, "meadow": sorted(state.meadow), "deck_size": len(state.deck),
        "discard_size": len(state.discard), "current": state.current_player,
        "pending": state.pending[0].kind if state.pending else "",
    }


def digest(state: GameState) -> str:
    return hashlib.sha1(json.dumps(snapshot(state), sort_keys=True).encode()).hexdigest()[:16]


def differences(expected: dict, state: GameState) -> list[str]:
    """Names of the snapshot fields where `state` does not match `expected`."""
    if "digest" in expected:
        return [] if expected["digest"] == digest(state) else ["digest"]
    actual = snapshot(state)
    bad = []
    for key, want in expected.items():
        if key == "players":
            for i, fields in enumerate(want):
                bad.extend(f"players[{i}].{k}" for k, v in (fields or {}).items() if actual["players"][i].get(k) != v)
        elif actual.get(key) != want:
            bad.append(key)
    return bad


@dataclass(frozen=True)
class Divergence:
    step: int  # index of the step that failed, or the step count for a result mismatch
    kind: str  # "wrong_actor", "illegal_action", "state_mismatch", "result_mismatch", "unfinished"
    detail: str


@dataclass(frozen=True)
class ReplayReport:
    record_id: str
    steps_replayed: int
    divergence: Divergence | None
    final_state: GameState | None

    @property
    def ok(self) -> bool:
        return self.divergence is None


def replay(record: GameRecord, data: GameDataLoader) -> ReplayReport:
    """Apply every step in order. Stops at the first step that does not match the engine."""
    state = record.start(data)
    for index, step in enumerate(record.steps):
        problem = _check_step(state, step, data)
        if problem:
            return ReplayReport(record.record_id, index, Divergence(index, *problem), state)
        state = apply_action(state, step.action, data)
        if step.expected:
            bad = differences(step.expected, state)
            if bad:
                return ReplayReport(record.record_id, index + 1,
                                    Divergence(index, "state_mismatch", "after step: " + ", ".join(bad)), state)
    count = len(record.steps)
    if not state.game_over and not record.complete:
        return ReplayReport(record.record_id, count, None, state)
    if not state.game_over:
        return ReplayReport(record.record_id, count, Divergence(count, "unfinished", "game is not over"), state)
    wanted = record.result
    if wanted:
        got = {"scores": [final_score(state, p, data) for p in range(state.num_players)],
               "winners": winners(state, data)}
        if any(got[k] != list(wanted[k]) for k in wanted if k in got):
            return ReplayReport(record.record_id, count,
                                Divergence(count, "result_mismatch", f"expected {wanted}, engine {got}"), state)
    return ReplayReport(record.record_id, count, None, state)


def _check_step(state: GameState, step: Step, data: GameDataLoader) -> tuple[str, str] | None:
    if state.game_over:
        return "illegal_action", "the engine says the game is over"
    actor = acting_player(state)
    if step.actor != actor:
        return "wrong_actor", f"record has player {step.actor}, engine expects player {actor}"
    legal = legal_actions(state, data)
    if step.action not in legal:
        same = [a for a in legal if type(a) is type(step.action)]
        return "illegal_action", (f"{type(step.action).__name__} {encode(step.action)} is not legal; "
                                  f"{len(legal)} legal actions, {len(same)} of that type")
    return None


def build_record(data: GameDataLoader, record_id: str, source: str, players: tuple[PlayerLabel, ...],
                 seed: int, actions: list[tuple[int, Action]], notes: str = "") -> GameRecord:
    """Make a record from a played game, filling each step's digest and the final result."""
    start = GameRecord(record_id, source, players, seed, ())
    state = start.start(data)
    steps = []
    for actor, action in actions:
        try:
            state = apply_action(state, action, data)
        except IllegalActionError as error:
            raise IllegalActionError(f"cannot record {record_id}: {error}") from error
        steps.append(Step(actor, action, {"digest": digest(state)}))
    result = {"scores": [final_score(state, p, data) for p in range(state.num_players)],
              "winners": winners(state, data)}
    return GameRecord(record_id, source, players, seed, tuple(steps), None, result, notes)
