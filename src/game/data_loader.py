"""Loads card, location and event data from the CSV files in `data/`."""
import csv
import logging
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from pathlib import Path
from typing import Callable, TypeVar

from src.game.types import (
    CardCategory, CardKind, EventKind, LocationKind, Occupancy, Resource,
)

logger = logging.getLogger(__name__)

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
E = TypeVar("E", bound=Enum)


@dataclass(frozen=True)
class CardDef:
    card_id: str
    name: str
    category: CardCategory
    kind: CardKind
    unique: bool
    copies: int
    cost: tuple[tuple[Resource, int], ...]
    base_points: int
    pair: str  # card_id of the paired card, "HUSBAND_WIFE" for Farm, or ""

    def cost_of(self, resource: Resource) -> int:
        return dict(self.cost).get(resource, 0)

    @property
    def total_cost(self) -> int:
        return sum(n for _, n in self.cost)


@dataclass(frozen=True)
class LocationDef:
    location_id: str
    name: str
    kind: LocationKind
    occupancy: Occupancy
    gains: tuple[tuple[Resource, int], ...]
    gain_card: int
    gain_vp: int
    gain_any: int
    journey_cost: int
    autumn_only: bool
    effect: str  # key into the effects module, "" when the gains are the whole effect


@dataclass(frozen=True)
class EventDef:
    event_id: str
    name: str
    kind: EventKind
    points: int
    req_cards: tuple[str, ...]
    req_categories: tuple[tuple[CardCategory, int], ...]


class GameDataLoader:
    """Typed access to the game data. Raises FileNotFoundError for a missing CSV
    and ValueError for an unrecognised value or malformed row."""

    def __init__(self, data_dir: Path | str = DEFAULT_DATA_DIR):
        self.data_dir = Path(data_dir)

    def _rows(self, filename: str) -> list[dict[str, str]]:
        path = self.data_dir / filename
        if not path.is_file():
            raise FileNotFoundError(f"Missing data file: {path}")
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        if not rows:
            raise ValueError(f"Data file is empty: {path}")
        return rows

    @staticmethod
    def _enum(cls: type[E], value: str, where: str) -> E:
        try:
            return cls(value)
        except ValueError:
            raise ValueError(f"{where}: unrecognised {cls.__name__} value {value!r}") from None

    @staticmethod
    def _int(value: str, where: str) -> int:
        try:
            return int(value)
        except ValueError:
            raise ValueError(f"{where}: expected an integer, got {value!r}") from None

    def _build(self, filename: str, make: Callable[[dict[str, str], str], object]) -> tuple:
        out = []
        for i, row in enumerate(self._rows(filename), start=2):
            out.append(make(row, f"{filename} line {i}"))
        return tuple(out)

    @cached_property
    def cards(self) -> tuple[CardDef, ...]:
        def make(r: dict[str, str], where: str) -> CardDef:
            cost = tuple(
                (res, self._int(r[f"cost_{res.value}"], where)) for res in Resource
                if self._int(r[f"cost_{res.value}"], where) > 0
            )
            return CardDef(
                card_id=r["card_id"], name=r["name"],
                category=self._enum(CardCategory, r["category"], where),
                kind=self._enum(CardKind, r["kind"], where),
                unique=r["unique"] == "1", copies=self._int(r["copies"], where),
                cost=cost, base_points=self._int(r["base_points"], where), pair=r["pair"],
            )
        cards = self._build("cards.csv", make)
        ids = [c.card_id for c in cards]
        if len(set(ids)) != len(ids):
            raise ValueError("cards.csv: duplicate card_id")
        known = set(ids) | {"HUSBAND_WIFE", ""}
        for c in cards:
            if c.pair not in known:
                raise ValueError(f"cards.csv: {c.card_id} pairs with unknown card {c.pair!r}")
        return cards

    @cached_property
    def card_by_id(self) -> dict[str, CardDef]:
        return {c.card_id: c for c in self.cards}

    @cached_property
    def locations(self) -> tuple[LocationDef, ...]:
        def make(r: dict[str, str], where: str) -> LocationDef:
            gains = tuple(
                (res, self._int(r[f"gain_{res.value}"], where)) for res in Resource
                if self._int(r[f"gain_{res.value}"], where) > 0
            )
            return LocationDef(
                location_id=r["location_id"], name=r["name"],
                kind=self._enum(LocationKind, r["kind"], where),
                occupancy=self._enum(Occupancy, r["occupancy"], where),
                gains=gains, gain_card=self._int(r["gain_card"], where),
                gain_vp=self._int(r["gain_vp"], where), gain_any=self._int(r["gain_any"], where),
                journey_cost=self._int(r["journey_cost"], where),
                autumn_only=r["season"] == "autumn", effect=r["effect"],
            )
        return self._build("locations.csv", make)

    def locations_of(self, kind: LocationKind) -> tuple[LocationDef, ...]:
        return tuple(loc for loc in self.locations if loc.kind is kind)

    @cached_property
    def events(self) -> tuple[EventDef, ...]:
        def make(r: dict[str, str], where: str) -> EventDef:
            cats = []
            for part in filter(None, r["req_categories"].split("|")):
                name, _, num = part.partition(":")
                cats.append((self._enum(CardCategory, name, where), self._int(num, where)))
            cards = tuple(filter(None, r["req_cards"].split("|")))
            for card_id in cards:
                if card_id not in self.card_by_id:
                    raise ValueError(f"{where}: unknown required card {card_id!r}")
            return EventDef(
                event_id=r["event_id"], name=r["name"],
                kind=self._enum(EventKind, r["kind"], where),
                points=self._int(r["points"], where), req_cards=cards,
                req_categories=tuple(cats),
            )
        return self._build("events.csv", make)

    @cached_property
    def location_by_id(self) -> dict[str, LocationDef]:
        return {loc.location_id: loc for loc in self.locations}

    @cached_property
    def event_by_id(self) -> dict[str, EventDef]:
        return {e.event_id: e for e in self.events}

    def events_of(self, kind: EventKind) -> tuple[EventDef, ...]:
        return tuple(e for e in self.events if e.kind is kind)

    def deck_card_ids(self) -> list[str]:
        """Every card id repeated by its number of copies (128 entries)."""
        return [c.card_id for c in self.cards for _ in range(c.copies)]
