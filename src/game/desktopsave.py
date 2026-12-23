"""Read a game recorded from the desktop Everdell (tools/desktop_recorder.py).

A recording is a folder of numbered saves and the game's log. Every save is the whole table at a
moment the human was asked something: all hands, the deck in order, the discard pile. The log names
each decision made between two saves, by either player. `read_recording` reduces the folder to a
`Recording`: one `Table` per save in engine ids, and the decisions that led up to each save."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

from src.game.data_loader import GameDataLoader
from src.game.locations import card_place
from src.game.types import Season

LOG_NAME = "output_log_fresh.txt"
LABEL, OWNER, SEASON, POINT_TOKENS = 10140, 900090, 900030, 900004
RESOURCE_ATTRS = (900010, 900011, 900012, 900013)  # twig, resin, pebble, berry
SEASONS = {"Winter": Season.WINTER, "Spring": Season.SPRING, "Summer": Season.SUMMER, "Autumn": Season.AUTUMN}
LOCATIONS = {
    "BasicTwigs": "BASIC_THREE_TWIGS", "BasicTwigsCard": "BASIC_TWO_TWIGS_AND_ONE_CARD",
    "BasicResin": "BASIC_TWO_RESIN", "BasicResinCard": "BASIC_ONE_RESIN_AND_ONE_CARD",
    "BasicPointCards": "BASIC_TWO_CARDS_AND_ONE_VP", "BasicPebble": "BASIC_ONE_STONE",
    "BasicBerryCard": "BASIC_ONE_BERRY_AND_ONE_CARD", "BasicBerry": "BASIC_ONE_BERRY", "Haven": "HAVEN",
    "Journey2VP": "JOURNEY_TWO", "Journey3VP": "JOURNEY_THREE", "Journey4VP": "JOURNEY_FOUR",
    "Journey5VP": "JOURNEY_FIVE",
    "L1Twig1Resin1Berry": "FOREST_ONE_TWIG_RESIN_BERRY", "L2Cards1Any": "FOREST_TWO_CARDS_ONE_WILD",
    "L3Berries": "FOREST_THREE_BERRY", "L3Cards1Pebble": "FOREST_ONE_PEBBLE_THREE_CARD",
    "Draw2Meadow": "FOREST_DRAW_TWO_MEADOW_PLAY_ONE_FOR_ONE_LESS",
    "DiscardAndGainAny": "FOREST_DISCARD_UP_TO_THREE_CARDS_TO_GAIN_WILD_PER_CARD",
}
# The desktop game uses the names of a later printing for these.
CARD_ALIASES = {"gatherer": "WIFE", "harvester": "HUSBAND", "theater": "THEATRE"}
EVENT_ALIASES = {
    "harvestfestival": "BASIC_FOUR_PRODUCTION", "grandtour": "BASIC_THREE_DESTINATION",
    "citymonument": "BASIC_THREE_GOVERNANCE", "cartographersexpedition": "BASIC_THREE_TRAVELER",
}
RESPONSE = re.compile(r"\[HasExecutionStack\] selectingPlayer: Player (\S+) response: (.*?) pendingSelection:")
SAVED = re.compile(r"Save complete version: (\d+)")


class DesktopImportError(Exception):
    """The recording cannot be turned into a faithful record. The message says where and why."""


def compact(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


class DesktopNames:
    """Desktop names to engine ids."""

    def __init__(self, data: GameDataLoader):
        self.card = {compact(c.name): c.card_id for c in data.cards} | CARD_ALIASES
        self.event = {compact(e.name): e.event_id for e in data.events} | EVENT_ALIASES
        self.location = dict(LOCATIONS)

    def key(self, label: str) -> str:
        """`cards.base.judge.name` -> `judge`."""
        parts = label.split(".")
        return parts[-2] if len(parts) >= 3 and parts[-1] == "name" else label

    def card_id(self, label: str) -> str:
        key = compact(self.key(label))
        if key not in self.card:
            raise DesktopImportError(f"unknown card {label!r}")
        return self.card[key]

    def event_id(self, label: str) -> str:
        key = compact(self.key(label))
        if key not in self.event:
            raise DesktopImportError(f"unknown event {label!r}")
        return self.event[key]

    def location_id(self, name: str) -> str:
        if name not in self.location:
            raise DesktopImportError(f"unknown location {name!r}")
        return self.location[name]

    def atoms(self, text: str) -> set[str]:
        """Engine ids of every card, place and event named in a piece of log text."""
        found: set[str] = set()
        for token in re.split(r"[,\[\]:()]", text):
            token = token.strip()
            for prefix in ("EntityListTargetResponse", "Source", "Targets"):
                token = token.removeprefix(prefix).strip()
            if token in self.location:
                found.add(self.location[token])
            key = compact(token)
            for table in (self.card, self.event):
                if key in table:
                    found.add(table[key])
        return found


def _label(entity: dict) -> str:
    for attr in entity["attributes"]:
        if attr["name"] == LABEL and isinstance(attr["value"], dict):
            return attr["value"].get("id", entity["entityName"])
    return entity["entityName"]


def _attrs(entity: dict) -> dict:
    return {a["name"]: a["value"] for a in entity["attributes"]}


def _child(entity: dict, name: str) -> dict:
    for child in entity["children"]:
        if child["entityName"] == name:
            return child
    raise DesktopImportError(f"{entity['entityName']} has no {name}")


def _walk(entity: dict, path: tuple = ()):
    yield entity, path
    for child in entity.get("children", []):
        yield from _walk(child, path + (entity,))


@dataclass(frozen=True)
class Table:
    """One save, in engine terms."""

    players: tuple[dict, ...]  # hand, city, resources, tokens, season, deployed, events, reserve; in seat order
    meadow: tuple[str, ...]
    deck: tuple[str, ...]  # top card first
    discard: tuple[str, ...]
    forest: tuple[str, ...]
    special_events: tuple[str, ...]

    def expected(self) -> dict:
        """The facts a replayed engine state must match, as `replay.snapshot` fields."""
        players = [{"hand": sorted(p["hand"]), "city": sorted(p["city"]), "resources": list(p["resources"]),
                    "tokens": p["tokens"], "season": p["season"], "events": sorted(p["events"]),
                    "deployed": sorted(p["deployed"])} for p in self.players]
        return {"players": players, "meadow": sorted(self.meadow), "deck_size": len(self.deck),
                "discard_size": len(self.discard)}

    def to_json(self) -> dict:
        return {"players": list(self.players), "meadow": list(self.meadow), "deck": list(self.deck),
                "discard": list(self.discard), "forest": list(self.forest),
                "special_events": list(self.special_events)}

    @staticmethod
    def from_json(raw: dict) -> "Table":
        return Table(tuple(raw["players"]), tuple(raw["meadow"]), tuple(raw["deck"]), tuple(raw["discard"]),
                     tuple(raw["forest"]), tuple(raw["special_events"]))


def read_table(save: dict, names: DesktopNames) -> Table:
    """One save as a Table. Seats are in the order the save lists its Player entities, which is turn order."""
    root = save["currentState"]["value"]["entities"]
    board = _child(root, "Board")
    tree = _child(board, "EverTree")
    by_owner: dict[str, dict] = {}
    for entity in (e for e in root["children"] if e["entityName"] == "Player"):
        attrs = _attrs(entity)
        by_owner[attrs[OWNER]] = {
            "hand": [names.card_id(_label(c)) for c in _child(entity, "Hand")["children"]],
            "city": [names.card_id(_label(c)) for c in _child(entity, "City")["children"]],
            "resources": [int(attrs.get(a, 0)) for a in RESOURCE_ATTRS],
            "tokens": int(attrs.get(POINT_TOKENS, 0)), "season": int(SEASONS[attrs[SEASON]]),
            "events": [names.event_id(_label(c)) for c in _child(entity, "AchievedEvents")["children"]],
            "deployed": [], "reserve": len(_child(entity, "Reserve")["children"]),
        }
    order = list(by_owner)
    for entity, path in _walk(root):
        if entity["entityName"] != "Worker":
            continue
        place = _worker_place(path, order, names)
        if place:
            by_owner[_attrs(entity)[OWNER]]["deployed"].append(place)
    return Table(
        players=tuple(by_owner[o] for o in order),
        meadow=tuple(names.card_id(_label(c)) for c in _child(board, "Meadow")["children"]),
        deck=tuple(names.card_id(_label(c)) for c in _child(tree, "Deck")["children"]),
        discard=tuple(names.card_id(_label(c)) for c in _child(root, "Discard")["children"]),
        forest=tuple(names.location_id(_label(c)) for c in _child(board, "Forest")["children"]),
        special_events=tuple(names.event_id(_label(c)) for c in _child(tree, "LowerBranches")["children"]))


def _worker_place(path: tuple, order: list[str], names: DesktopNames) -> str | None:
    """Where a worker stands, as an engine place id; None for a worker at home or waiting on the tree."""
    kinds = [e["entityName"] for e in path]
    if "Reserve" in kinds or "UpperBranches" in kinds:
        return None
    for entity in reversed(path):
        kind, label = entity["entityName"], _label(entity)
        if kind in ("BasicEvent", "SpecialEvent"):
            return names.event_id(label)
        if kind == "Playable":
            owner = next(_attrs(e)[OWNER] for e in path if e["entityName"] == "Player")
            return card_place(order.index(owner), names.card_id(label))
        if label in names.location:
            return names.location[label]
        if kind in names.location:
            return names.location[kind]
    raise DesktopImportError(f"a worker stands somewhere unknown: {'/'.join(kinds)}")


def read_decisions(log_text: str) -> list[list[tuple[str, str]]]:
    """The decisions of the last match in the log, grouped by the save they led up to:
    entry k holds (player, response) for everything decided before the k-th save of the match."""
    start = log_text.rfind("StartNewMatch")
    groups, current = [], []
    for line in log_text[max(start, 0):].splitlines():
        found = RESPONSE.search(line)
        if found:
            current.append((found.group(1), found.group(2)))
        elif SAVED.search(line):
            groups.append(current)
            current = []
    groups.append(current)
    return groups


@dataclass(frozen=True)
class Recording:
    """One recorded game: a Table per save, and for each save the decisions made since the one before.
    `decisions` may hold further entries after the last save: the game deletes its save when the game
    ends, so the closing moves are in the log only."""

    game_id: str
    seats: tuple[dict, ...]  # name, human, ai_level; in seat order
    tables: tuple[Table, ...]
    decisions: tuple[tuple[tuple[str, str], ...], ...]  # (player name, response) per decision

    @property
    def human(self) -> int:
        return next(i for i, seat in enumerate(self.seats) if seat["human"])

    def to_json(self) -> dict:
        return {"game_id": self.game_id, "seats": list(self.seats), "tables": [t.to_json() for t in self.tables],
                "decisions": [[list(d) for d in group] for group in self.decisions]}

    @staticmethod
    def from_json(raw: dict) -> "Recording":
        return Recording(raw["game_id"], tuple(raw["seats"]), tuple(Table.from_json(t) for t in raw["tables"]),
                         tuple(tuple((d[0], d[1]) for d in group) for group in raw["decisions"]))


def read_recording(folder: Path | str, data: GameDataLoader) -> Recording:
    folder = Path(folder)
    names = DesktopNames(data)
    saves = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("save-*.json"))]
    if len(saves) < 2:
        raise DesktopImportError(f"{folder}: at least two saves are needed")
    seats = tuple({"name": p["screenName"], "human": bool(p["isHuman"]), "ai_level": p.get("aiLevel")}
                  for p in saves[0]["orderedPlayers"])
    decisions = read_decisions((folder / LOG_NAME).read_text(encoding="utf-8", errors="replace"))
    return Recording(saves[0].get("gameID", ""), seats, tuple(read_table(s, names) for s in saves),
                     tuple(tuple(group) for group in decisions))


def load_recording(path: Path | str) -> Recording:
    return Recording.from_json(json.loads(Path(path).read_text(encoding="utf-8")))


def save_recording(path: Path | str, recording: Recording) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(recording.to_json(), separators=(",", ":")), encoding="utf-8")
