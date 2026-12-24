"""Immutable game state. Every function that changes a state returns a new one."""
import json
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from src.game.types import Resource, Season

HAND_LIMIT = 8
CITY_LIMIT = 15


@dataclass(frozen=True)
class Resources:
    twig: int = 0
    resin: int = 0
    pebble: int = 0
    berry: int = 0

    def get(self, resource: "Resource | str") -> int:
        return getattr(self, Resource(resource).value)

    def add(self, resource: Resource, amount: int = 1) -> "Resources":
        return replace(self, **{resource.value: self.get(resource) + amount})

    def pay(self, resource: Resource, amount: int = 1) -> "Resources":
        if self.get(resource) < amount:
            raise ValueError(f"cannot pay {amount} {resource.value}, have {self.get(resource)}")
        return self.add(resource, -amount)

    @property
    def total(self) -> int:
        return self.twig + self.resin + self.pebble + self.berry

    def covers(self, other: "Resources") -> bool:
        """True when this holds at least as much of every resource as `other`."""
        return (self.twig >= other.twig and self.resin >= other.resin
                and self.pebble >= other.pebble and self.berry >= other.berry)

    def plus(self, other: "Resources") -> "Resources":
        return Resources(self.twig + other.twig, self.resin + other.resin,
                         self.pebble + other.pebble, self.berry + other.berry)

    def minus(self, other: "Resources") -> "Resources":
        if not self.covers(other):
            raise ValueError(f"cannot pay {other}, have {self}")
        return Resources(self.twig - other.twig, self.resin - other.resin,
                         self.pebble - other.pebble, self.berry - other.berry)


@dataclass(frozen=True)
class CityCard:
    """A card in a city plus anything sitting on it.

    `occupied` marks a Construction already used to play its paired Critter free.
    `tokens` holds point tokens (Chapel, Clock Tower). `stored` holds resources
    (Storehouse). `prisoners` holds Critters under a Dungeon. `workers` counts
    permanent workers (Cemetery, Monastery)."""

    card_id: str
    occupied: bool = False
    tokens: int = 0
    stored: Resources = field(default_factory=Resources)
    prisoners: tuple[str, ...] = ()
    workers: int = 0


@dataclass(frozen=True)
class PlayerState:
    player_id: int
    hand: tuple[str, ...] = ()
    city: tuple[CityCard, ...] = ()
    resources: Resources = field(default_factory=Resources)
    point_tokens: int = 0
    season: Season = Season.WINTER
    workers_total: int = 2
    deployed: tuple[str, ...] = ()  # location, event or card ids with a worker on them
    events: tuple[str, ...] = ()  # events this player achieved
    event_points: int = 0  # points on achieved events that do not depend on the city
    tucked: tuple[str, ...] = ()  # cards under achieved events, out of the game
    passed: bool = False

    @property
    def workers_available(self) -> int:
        permanent = sum(c.workers for c in self.city)  # Cemetery and Monastery workers never come back
        return self.workers_total - len(self.deployed) - permanent

    def find_card(self, card_id: str) -> CityCard | None:
        return next((c for c in self.city if c.card_id == card_id), None)

    def count_in_city(self, card_id: str) -> int:
        return sum(1 for c in self.city if c.card_id == card_id)


@dataclass(frozen=True)
class Pending:
    """A step of an effect that is waiting to run, or waiting for `player` to choose.

    `kind` names the handler in `src.game.pending`; `args` holds plain values only
    (str, int, or nested tuples of them) so the state stays JSON serialisable."""

    kind: str
    player: int
    args: tuple = ()


@dataclass(frozen=True)
class GameState:
    players: tuple[PlayerState, ...]
    deck: tuple[str, ...]
    discard: tuple[str, ...]
    meadow: tuple[str, ...]
    forest: tuple[str, ...]  # forest location ids in play
    special_events: tuple[str, ...]  # special events in play
    claimed_events: tuple[tuple[str, int], ...] = ()  # (event_id, player_id)
    current_player: int = 0
    turn: int = 0
    seed: int = 0
    reshuffles: int = 0
    pending: tuple[Pending, ...] = ()  # index 0 resolves first
    discard_overdraw: bool = False  # a card drawn past the hand limit is drawn and discarded (the web game)

    @property
    def num_players(self) -> int:
        return len(self.players)

    @property
    def game_over(self) -> bool:
        return all(p.passed for p in self.players)

    def player(self, player_id: int) -> PlayerState:
        return self.players[player_id]

    def with_player(self, player: PlayerState) -> "GameState":
        players = tuple(player if p.player_id == player.player_id else p for p in self.players)
        return replace(self, players=players)

    def event_owner(self, event_id: str) -> int | None:
        return dict(self.claimed_events).get(event_id)

    def workers_on(self, place_id: str) -> tuple[int, ...]:
        """Player ids with a worker on `place_id`, one entry per worker."""
        return tuple(p.player_id for p in self.players for d in p.deployed if d == place_id)

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)

    @classmethod
    def from_json(cls, data: str) -> "GameState":
        try:
            raw = json.loads(data)
            return cls._from_dict(raw)
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"malformed game state: {exc}") from exc

    @classmethod
    def _from_dict(cls, raw: dict[str, Any]) -> "GameState":
        players = tuple(_player_from_dict(p) for p in raw["players"])
        return cls(
            players=players, deck=tuple(raw["deck"]), discard=tuple(raw["discard"]),
            meadow=tuple(raw["meadow"]), forest=tuple(raw["forest"]),
            special_events=tuple(raw["special_events"]),
            claimed_events=tuple((e, int(p)) for e, p in raw["claimed_events"]),
            current_player=raw["current_player"], turn=raw["turn"],
            seed=raw["seed"], reshuffles=raw["reshuffles"],
            pending=tuple(Pending(p["kind"], p["player"], _tuplify(p["args"])) for p in raw["pending"]),
            discard_overdraw=raw.get("discard_overdraw", False),
        )


def _tuplify(value: Any) -> Any:
    """Turn the lists JSON produces back into the tuples the state uses."""
    return tuple(_tuplify(v) for v in value) if isinstance(value, list) else value


def _city_card_from_dict(raw: dict[str, Any]) -> CityCard:
    return CityCard(
        card_id=raw["card_id"], occupied=raw["occupied"], tokens=raw["tokens"],
        stored=Resources(**raw["stored"]), prisoners=tuple(raw["prisoners"]),
        workers=raw["workers"],
    )


def _player_from_dict(raw: dict[str, Any]) -> PlayerState:
    return PlayerState(
        player_id=raw["player_id"], hand=tuple(raw["hand"]),
        city=tuple(_city_card_from_dict(c) for c in raw["city"]),
        resources=Resources(**raw["resources"]), point_tokens=raw["point_tokens"],
        season=Season(raw["season"]), workers_total=raw["workers_total"],
        deployed=tuple(raw["deployed"]), events=tuple(raw["events"]), event_points=raw["event_points"], tucked=tuple(raw["tucked"]), passed=raw["passed"],
    )
