"""Read a game recorded from the desktop Everdell (tools/desktop_recorder.py).

A recording is a folder of numbered saves and the game's log. Every save is the whole table at a
moment the human was asked something: all hands, the deck in order, the discard pile. The log names
each decision made between two saves, by either player. `read_recording` reduces the folder to a
`Recording`: one `Table` per save in engine ids, and the decisions that led up to each save."""
import difflib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from src.game.data_loader import GameDataLoader
from src.game.locations import card_place
from src.game.types import Season

LOG_NAME = "output_log_fresh.txt"
LABEL, OWNER, SEASON, POINT_TOKENS, PENDING = 10140, 900090, 900030, 900004, 500054
PERMANENT = ("CEMETERY", "MONASTERY")  # a worker placed there never comes home
NEAR_NAME = 0.85  # how alike an unlisted event name must be to an engine event name
JOURNEY = "Journey"  # a save's change list names the Journey without saying which of its places
EXACT = "="  # in hint text, `=ID` names an engine id as it is
ANYTHING = "*"  # hint text of a save that lists no changes: any legal move may have led to it
LOG_WORDS = {"log.prepare.season": "PrepareForSeason", "log.pass": "EndGame"}  # the game's log ids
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
    "L2Berries1Card": "FOREST_TWO_BERRY_ONE_CARD",
    "L2Any": "FOREST_TWO_WILD", "L2Resin1Twig": "FOREST_TWO_RESIN_ONE_TWIG",
    "DiscardAndDraw": "FOREST_DISCARD_ANY_THEN_DRAW_TWO_PER_CARD", "CopyAndDraw": "FOREST_COPY_BASIC_ONE_CARD",
    "Draw2Meadow": "FOREST_DRAW_TWO_MEADOW_PLAY_ONE_FOR_ONE_LESS",
    "DiscardAndGainAny": "FOREST_DISCARD_UP_TO_THREE_CARDS_TO_GAIN_WILD_PER_CARD",
}
# The desktop game uses the names of a later printing for these.
CARD_ALIASES = {"gatherer": "WIFE", "harvester": "HUSBAND", "theater": "THEATRE"}
EVENT_ALIASES = {
    "harvestfestival": "BASIC_FOUR_PRODUCTION", "grandtour": "BASIC_THREE_DESTINATION",
    "citymonument": "BASIC_THREE_GOVERNANCE", "cartographersexpedition": "BASIC_THREE_TRAVELER",
    "awellruncity": "SPECIAL_A_WEE_RUN_CITY", "graduationofthescholars": "SPECIAL_GRADUATION_OF_SCHOLARS",
    "ministeringstomiscreants": "SPECIAL_MINISTERING_TO_MISCREANTS",
}
RESPONSE = re.compile(r"\[HasExecutionStack\] selectingPlayer: Player (\S+) response: (.*?) pendingSelection:")
SAVED = re.compile(r"Save complete version: (\d+)")
FINAL = re.compile(r"Final score for Player (\S+): Score\[(\d+)")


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
        self.places = {place.location_id for place in data.locations}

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
            near = difflib.get_close_matches(key, list(self.event), 1, NEAR_NAME)  # the game words a few differently
            if not near:
                raise DesktopImportError(f"unknown event {label!r}")
            key = near[0]
        return self.event[key]

    def location_id(self, name: str) -> str:
        if name not in self.location:
            unnamed = self.places - set(self.location.values())
            if len(unnamed) != 1:
                raise DesktopImportError(f"unknown location {name!r}")
            self.location[name] = unnamed.pop()  # the one place no desktop name is listed for
        return self.location[name]

    def atoms(self, text: str) -> set[str]:
        """Engine ids of every card, place and event named in a piece of log text."""
        found: set[str] = set()
        for token in re.split(r"[,\[\]:()]", text):
            token = token.strip()
            for prefix in ("EntityListTargetResponse", "Source", "Targets"):
                token = token.removeprefix(prefix).strip()
            if token.startswith(EXACT):
                found.add(token[len(EXACT):])
                continue
            if token == JOURNEY:
                found.update(v for k, v in self.location.items() if k.startswith(JOURNEY))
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


def _city(city: dict, names: DesktopNames) -> list[str]:
    """A city's cards. A card that shares another's space (a Wife with a Husband) is held under
    that card and is in the city; a Critter under the Dungeon is not."""
    found = []
    for card in city["children"]:
        card_id = names.card_id(_label(card))
        found.append(card_id)
        if card_id != "DUNGEON":
            found += [names.card_id(_label(c)) for held in card["children"] if held["entityName"] == "Attached"
                      for c in held["children"] if c["entityName"] == "Playable"]  # a worker is held there too
    return found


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
            "city": _city(_child(entity, "City"), names),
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
        if place and place.rsplit(":", 1)[-1] not in PERMANENT:  # the engine counts those on the card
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
        if kind == "ForestLocation":
            return names.location_id(label)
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



def save_prompt(save: dict) -> tuple[str, int] | None:
    """What the save shows the human being asked: the prompt's name and its counter. The name is
    the prompt key (`leaf.turn.confirmOrUndo`) or, for a prompt with no key, its message name."""
    for entity in save["currentState"]["value"]["entities"]["children"]:
        if entity["entityName"] != "Player":
            continue
        for pending in _attrs(entity).get(PENDING) or []:
            selection = pending["Selection"]
            value = selection["value"]
            key = (value.get("prompt") or {}).get("id") or value.get("kind") or selection["name"]
            return key, int(value.get("counter", -1))
    return None


def save_targets(save: dict) -> tuple[str, ...]:
    """Entity ids the showing prompt accepts as its answer."""
    for entity in save["currentState"]["value"]["entities"]["children"]:
        if entity["entityName"] != "Player":
            continue
        for pending in _attrs(entity).get(PENDING) or []:
            groups = (pending["Selection"]["value"].get("targetMap") or {}).values()
            return tuple(t for group in groups for item in group for t in item.get("validTargets", []))
    return ()


def save_ask(save: dict) -> dict:
    """How the showing prompt is answered: `kind` (the game's own word, such as SelectCardInMeadow
    or DiscardCard), and how many targets it takes at least (`minimum`) and at most (`number`)."""
    for entity in save["currentState"]["value"]["entities"]["children"]:
        if entity["entityName"] != "Player":
            continue
        for pending in _attrs(entity).get(PENDING) or []:
            value = pending["Selection"]["value"]
            groups = (value.get("targetMap") or {}).values()
            for item in (i for group in groups for i in group):
                return {"kind": item.get("overrideKind", ""), "number": item.get("numberToSelect", 0),
                        "minimum": item.get("minimumToSelect", 0)}
            return {"kind": str(value.get("kind", "")), "number": value.get("numberToSelect", 0),
                    "minimum": value.get("minimumToSelect", 0)}
    return {}


def save_hints(save: dict, names: DesktopNames, known: dict[str, str], shown: list[str]) -> str:
    """The cards, places and events the save's change list touches since the save before, as text
    for `DesktopNames.atoms`, with `PrepareForSeason` and `EndGame` where the game's own log names
    them. `known` maps entity ids to labels and is extended from this save, so a card that has
    left the table since is still named. The game keeps its change list across some saves, so
    `shown` holds the list of the save before and the changes it already listed are left out."""
    for entity, _path in _walk(save["currentState"]["value"]["entities"]):
        known[entity["entityID"]] = names.key(_label(entity))
    items = [item for state in save["playerStates"].values() for item in state["displayActions"]]
    keys = [json.dumps(item, sort_keys=True) for item in items]
    before = set(shown)
    fresh = [item for item, key in zip(items, keys) if key not in before]
    shown[:] = keys
    words: list[str] = []
    for item in fresh:
        message = item["value"]["msg"]
        value = message["value"]
        if message["name"] == "EntityMoved":
            words += [known.get(value.get(f, ""), "") for f in ("entityID", "sourceID", "destinationID")]
        elif message["name"] == "EffectPlayed" and value["effectMessage"]["name"] == "GameLogEffect":
            text = value["effectMessage"]["value"]["log"]["logText"]
            words.append(LOG_WORDS.get(text.get("id", ""), ""))
            words += [str(v) for v in (text.get("textVars") or {}).get("stringMap", {}).values()]
    return ",".join(w for w in words if w) or ANYTHING


@dataclass(frozen=True)
class Recording:
    """One recorded game: a Table per save, and for each save the decisions made since the one before.
    `decisions` may hold further entries after the last save: the game deletes its save when the game
    ends, so the closing moves are in the log only."""

    game_id: str
    seats: tuple[dict, ...]  # name, human, ai_level; in seat order
    tables: tuple[Table, ...]
    decisions: tuple[tuple[tuple[str, str], ...], ...]  # (player name, response) per decision
    free_human: bool = False  # the decisions name the opponents' moves only
    prompts: tuple[str, ...] = ()  # per save, what the human is asked there; empty when not recorded
    finals: tuple[int, ...] = ()  # the desktop game's final score per seat; empty when the log lacks it

    @property
    def human(self) -> int:
        return next(i for i, seat in enumerate(self.seats) if seat["human"])

    def to_json(self) -> dict:
        return {"game_id": self.game_id, "seats": list(self.seats), "tables": [t.to_json() for t in self.tables],
                "decisions": [[list(d) for d in group] for group in self.decisions], "free_human": self.free_human,
                "prompts": list(self.prompts), "finals": list(self.finals)}

    @staticmethod
    def from_json(raw: dict) -> "Recording":
        return Recording(raw["game_id"], tuple(raw["seats"]), tuple(Table.from_json(t) for t in raw["tables"]),
                         tuple(tuple((d[0], d[1]) for d in group) for group in raw["decisions"]),
                         raw.get("free_human", False), tuple(raw.get("prompts", ())),
                         tuple(raw.get("finals", ())))


def read_closing(log_text: str) -> list[tuple[str, str]]:
    """The decisions between the last save and the end of the last finished game in the log."""
    end = log_text.rfind("Final score for Player")
    if end < 0:
        return []
    saved = [m.end() for m in SAVED.finditer(log_text, 0, end)]
    return [(m.group(1), m.group(2)) for m in RESPONSE.finditer(log_text, saved[-1] if saved else 0, end)]


def read_bot_recording(folder: Path | str, data: GameDataLoader) -> Recording:
    """A game the desktop bot played. The recorder's copy of the log may start or stop anywhere,
    so what led up to a save is taken from the save's own change list, which names the
    opponent's moves only: the human seat's moves are free (`free_human`). The closing moves,
    made after the last save, come from the end of the log."""
    folder = Path(folder)
    names = DesktopNames(data)
    saves = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("save-*.json"))]
    if len(saves) < 2:
        raise DesktopImportError(f"{folder}: at least two saves are needed")
    seats = tuple({"name": p["screenName"], "human": bool(p["isHuman"]), "ai_level": p.get("aiLevel")}
                  for p in saves[0]["orderedPlayers"])
    known: dict[str, str] = {}
    shown: list[str] = []
    decisions = [(("", "" if hint == ANYTHING else hint),) for hint in (save_hints(s, names, known, shown) for s in saves)]
    log = folder / LOG_NAME
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    scores = dict(FINAL.findall(text)[-len(seats):])
    finals = tuple(int(scores[s["name"]]) for s in seats) if all(s["name"] in scores for s in seats) else ()
    closing = read_closing(text) if finals or not scores else []  # a log that ends in another game's scores is not this game's
    return Recording(saves[0].get("gameID", ""), seats, tuple(read_table(s, names) for s in saves),
                     tuple(decisions) + (tuple(closing),), free_human=True,
                     prompts=tuple((save_prompt(s) or ("", 0))[0] for s in saves), finals=finals)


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


def meadow_slots(save: dict, names: DesktopNames, slots: list) -> tuple[str | None, ...]:
    """The Meadow as the game draws it: 8 slots, row by row. A card keeps its slot while it is in
    the Meadow, and a new card takes the first empty slot, which is not the order the save lists
    them in. `slots` holds (entity id, card id) per slot from the save before and is updated."""
    cards = _child(_child(save["currentState"]["value"]["entities"], "Board"), "Meadow")["children"]
    present = {c["entityID"]: names.card_id(_label(c)) for c in cards}
    if not slots:
        slots.extend(present.items())
    for index, slot in enumerate(slots):
        if slot is not None and slot[0] not in present:
            slots[index] = None
    shown = {slot[0] for slot in slots if slot is not None}
    for entity_id, card_id in present.items():
        if entity_id not in shown and None in slots:
            slots[slots.index(None)] = (entity_id, card_id)
    return tuple(slot[1] if slot else None for slot in slots)


@dataclass(frozen=True)
class Live:
    """A game in progress as of its newest save."""

    recording: Recording
    prompt: tuple[str, int] | None  # what the human is being asked: prompt name and counter
    meadow: tuple[str | None, ...]  # the Meadow by slot on screen; None for an empty slot
    targets: tuple[str, ...]  # card ids the showing prompt accepts, for a prompt that asks for a card
    ask: dict = field(default_factory=dict)  # see `save_ask`


def read_live(folder: Path | str, data: GameDataLoader, cache: dict, own: dict[int, str] | None = None) -> Live:
    """A game still in progress, from the recorder's folder alone: the game writes its log late, so
    what happened between two saves is taken from the later save's change list. `cache` is kept by
    the caller between calls, so each save is parsed once. A save lists no changes for the human's
    own input, so `own` gives the hint text for the saves, by index, that the caller's inputs made."""
    names = DesktopNames(data)
    known = cache.setdefault("known", {})
    rows = cache.setdefault("rows", {})
    slots = cache.setdefault("slots", [])
    paths = sorted(Path(folder).glob("save-*.json"))
    if not paths:
        raise DesktopImportError(f"{folder}: no saves")
    for path in paths:
        if path.name not in rows:
            save = json.loads(path.read_text(encoding="utf-8"))
            hints = save_hints(save, names, known, cache.setdefault("shown", []))
            targets = tuple(names.card[compact(known[t])] for t in save_targets(save)
                            if compact(known.get(t, "")) in names.card)
            rows[path.name] = (read_table(save, names), hints, save_prompt(save), save.get("gameID", ""),
                               save["orderedPlayers"], meadow_slots(save, names, slots), targets, save_ask(save))
    first, last = rows[paths[0].name], rows[paths[-1].name]
    seats = tuple({"name": p["screenName"], "human": bool(p["isHuman"]), "ai_level": p.get("aiLevel")}
                  for p in first[4])
    hints = [rows[p.name][1] for p in paths]
    for index, text in (own or {}).items():
        if index < len(hints):
            hints[index] = hints[index].replace(ANYTHING, "") + "," + text
    recording = Recording(first[3], seats, tuple(rows[p.name][0] for p in paths),
                          tuple((("", text),) for text in hints))
    return Live(recording, last[2], last[5], last[6], last[7])


def load_recording(path: Path | str) -> Recording:
    return Recording.from_json(json.loads(Path(path).read_text(encoding="utf-8")))


def save_recording(path: Path | str, recording: Recording) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(recording.to_json(), separators=(",", ":")), encoding="utf-8")
