"""A recorded game: how it started, every action in order, and what the state should be after each.

Records are stored as JSON lines, one game per line, so that a game replays exactly."""
import json
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Iterable

from src.game.actions import Choose, ClaimEvent, Pass, PlaceWorker, Payment, PlayCard, PrepareForSeason, Action
from src.game.actions import CardSource, PaymentKind
from src.game.board import setup_game
from src.game.data_loader import GameDataLoader
from src.game.errors import IllegalActionError
from src.game.state import GameState, Resources

SCHEMA_VERSION = 1
_CLASSES = {c.__name__: c for c in (
    PlayCard, PlaceWorker, ClaimEvent, PrepareForSeason, Pass, Choose, Payment, Resources)}
_ENUMS = {c.__name__: c for c in (CardSource, PaymentKind)}


def encode(value: Any) -> Any:
    """Turn an action, or anything inside one, into JSON types. Tuples, enums and the action
    dataclasses are tagged so that `decode` returns exactly what was encoded."""
    if is_dataclass(value) and not isinstance(value, type):
        body = {f.name: encode(getattr(value, f.name)) for f in fields(value)}
        return {"__dc": type(value).__name__, **body}
    if isinstance(value, Enum):
        return {"__enum": type(value).__name__, "value": value.value}
    if isinstance(value, tuple):
        return {"__tuple": [encode(v) for v in value]}
    if isinstance(value, (list,)):
        return [encode(v) for v in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    raise TypeError(f"cannot encode {type(value).__name__}")


def decode(value: Any) -> Any:
    if isinstance(value, list):
        return [decode(v) for v in value]
    if not isinstance(value, dict):
        return value
    if "__tuple" in value:
        return tuple(decode(v) for v in value["__tuple"])
    if "__enum" in value:
        return _ENUMS[value["__enum"]](value["value"])
    if "__dc" in value:
        cls = _CLASSES[value["__dc"]]
        return cls(**{k: decode(v) for k, v in value.items() if k != "__dc"})
    raise ValueError(f"unrecognised encoded value: {value!r}")


@dataclass(frozen=True)
class Step:
    """One action. `expected` is what the state must look like afterwards: a full
    `digest`, or any subset of the snapshot fields, or None when nothing was recorded."""

    actor: int
    action: Action
    expected: dict | None = None


@dataclass(frozen=True)
class PlayerLabel:
    name: str  # bot style or the human's name
    kind: str  # "bot" or "human"
    strength: str = ""  # free text, for example "beginner", "experienced"


@dataclass(frozen=True)
class GameRecord:
    record_id: str
    source: str  # "bot", "web" or "desktop"
    players: tuple[PlayerLabel, ...]
    seed: int | None  # the engine deal; None when `initial_state` is given
    steps: tuple[Step, ...]
    initial_state: str | None = None  # GameState JSON for games dealt elsewhere (web games)
    result: dict = field(default_factory=dict)  # {"scores": [...], "winners": [...]}
    notes: str = ""
    complete: bool = True  # False for a game recorded only up to some point

    @property
    def num_players(self) -> int:
        return len(self.players)

    def start(self, data: GameDataLoader) -> GameState:
        if self.initial_state is not None:
            return GameState.from_json(self.initial_state)
        if self.seed is None:
            raise IllegalActionError(f"record {self.record_id} has neither a seed nor an initial state")
        return setup_game(data, num_players=self.num_players, seed=self.seed)

    def to_dict(self) -> dict:
        return {
            "schema": SCHEMA_VERSION, "record_id": self.record_id, "source": self.source,
            "players": [asdict(p) for p in self.players], "seed": self.seed,
            "initial_state": self.initial_state, "result": self.result, "notes": self.notes,
            "complete": self.complete,
            "steps": [{"actor": s.actor, "action": encode(s.action), "expected": s.expected} for s in self.steps],
        }

    @classmethod
    def from_dict(cls, raw: dict) -> "GameRecord":
        if raw.get("schema") != SCHEMA_VERSION:
            raise ValueError(f"unsupported record schema: {raw.get('schema')!r}")
        return cls(
            record_id=raw["record_id"], source=raw["source"],
            players=tuple(PlayerLabel(**p) for p in raw["players"]), seed=raw["seed"],
            steps=tuple(Step(s["actor"], decode(s["action"]), s.get("expected")) for s in raw["steps"]),
            initial_state=raw.get("initial_state"), result=raw.get("result", {}), notes=raw.get("notes", ""),
            complete=raw.get("complete", True),
        )


def save_records(path: Path | str, records: Iterable[GameRecord]) -> int:
    """Write one record per line. Returns how many were written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record.to_dict(), sort_keys=True) + "\n")
            count += 1
    return count


def load_records(path: Path | str) -> list[GameRecord]:
    with Path(path).open(encoding="utf-8") as handle:
        return [GameRecord.from_dict(json.loads(line)) for line in handle if line.strip()]
