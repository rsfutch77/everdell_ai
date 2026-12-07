"""Import games recorded from the web Everdell (tools/web_recorder.js) as `GameRecord`s.

One log per seat is needed, because a page only shows its own player's hand. The logs are merged by
the web game's state id. Each web input is matched to the engine action it stands for by looking at
the engine's legal actions, so an input the engine does not allow is reported, not guessed.

The web game never shows the deck order. The cards that left the deck at each step are read from
changes in the hands and the meadow, and the order inside one step is found by trying each order
against the engine, so the record carries a deck that replays exactly."""
import itertools
import json
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from src.game.actions import Action, CardSource, ClaimEvent, PaymentKind, PlaceWorker, PlayCard, PrepareForSeason
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.errors import IllegalActionError
from src.game.record import GameRecord, PlayerLabel, Step
from src.game.replay import differences
from src.game.state import GameState, PlayerState, Resources
from src.game.types import LocationKind, Season

SEASONS = {"Winter": Season.WINTER, "Spring": Season.SPRING, "Summer": Season.SUMMER, "Autumn": Season.AUTUMN}
NUMBER_WORDS = {"3": "three", "4": "four"}
MAX_ORDERINGS = 5040
PAYMENT_CARD_KINDS = {"Crane": PaymentKind.CRANE, "Innkeeper": PaymentKind.INNKEEPER, "Judge": PaymentKind.JUDGE}


class WebImportError(Exception):
    """The logs cannot be turned into a faithful record. The message says where and why."""


@dataclass
class _Seat:
    path: str
    player_id: str
    games: dict[int, dict] = field(default_factory=dict)  # state id -> public game state
    hands: dict[int, list[str]] = field(default_factory=dict)  # state id -> this seat's hand
    actions: list[tuple[int, dict]] = field(default_factory=list)  # (state id when sent, game input)


class _Names:
    """Web names to engine ids."""

    def __init__(self, data: GameDataLoader):
        self.card = {c.name: c.card_id for c in data.cards}
        self.location = {}
        for loc in data.locations:
            web = loc.location_id.split("_", 1)[1] if loc.kind in (LocationKind.BASIC, LocationKind.FOREST) else loc.location_id
            self.location[web] = loc.location_id
        self.event = {e.name.lower(): e.event_id for e in data.events}

    def card_id(self, name: str) -> str:
        if name not in self.card:
            raise WebImportError(f"unknown card name {name!r}")
        return self.card[name]

    def location_id(self, name: str) -> str:
        if name not in self.location:
            raise WebImportError(f"unknown location {name!r}")
        return self.location[name]

    def event_id(self, name: str) -> str:
        count, _, rest = name.partition(" ")
        key = f"{NUMBER_WORDS[count]} {rest}".lower() if count in NUMBER_WORDS else name.lower()
        if key not in self.event:
            raise WebImportError(f"unknown event {name!r}")
        return self.event[key]


def read_seat_log(path: Path | str) -> _Seat:
    """One seat's recorder log: its states, its hands, and the inputs it sent."""
    entries = json.loads(Path(path).read_text(encoding="utf-8"))
    seat: _Seat | None = None
    current = None
    for entry in entries:
        if entry["kind"] == "action":
            if current is not None:
                seat.actions.append((current, entry["gameInput"]))
            continue
        if entry["kind"] in ("initial", "load"):
            game, me = entry["pageProps"]["gameJSON"]["gameState"], entry["pageProps"]["viewingPlayerJSON"]
        else:
            game, me = entry["response"]["game"]["gameState"], entry["response"]["viewingPlayer"]
        if me is None:
            raise WebImportError(f"{path}: a spectator log has no hands")
        seat = seat or _Seat(str(path), me["playerId"])
        current = game["gameStateId"]
        seat.games[current] = game
        if me.get("cardsInHand") is not None:
            seat.hands[current] = list(me["cardsInHand"])
    if seat is None:
        raise WebImportError(f"{path}: no states in the log")
    return seat


def _resources(web: dict) -> Resources:
    return Resources(twig=web.get("TWIG", 0), resin=web.get("RESIN", 0), pebble=web.get("PEBBLE", 0), berry=web.get("BERRY", 0))


def _city_ids(player: dict, names: _Names) -> list[str]:
    ids = []
    for name, copies in player["playedCards"].items():
        ids.extend([names.card_id(name)] * len(copies))
    return sorted(ids)


def _expected(game: dict, hands: dict[str, list[str]], names: _Names) -> dict:
    """The comparable facts of a web state, as `replay.snapshot` fields."""
    players = []
    for player in game["players"]:
        res = _resources(player["resources"])
        fields = {
            "resources": [res.twig, res.resin, res.pebble, res.berry], "tokens": player["resources"].get("VP", 0),
            "city": _city_ids(player, names), "workers": player["numWorkers"],
            "season": int(SEASONS[player["currentSeason"]]),
        }
        if player["playerId"] in hands:
            fields["hand"] = sorted(names.card_id(c) for c in hands[player["playerId"]])
        players.append(fields)
    ids = [p["playerId"] for p in game["players"]]
    return {
        "players": players, "meadow": sorted(names.card_id(c) for c in game["meadowCards"]),
        "deck_size": game["deck"]["numCards"], "discard_size": game["discardPile"]["numCards"],
        "current": ids.index(game["activePlayerId"]),
    }


def _initial_state(game: dict, hands: dict[str, list[str]], names: _Names, data: GameDataLoader) -> GameState:
    players = []
    for index, player in enumerate(game["players"]):
        players.append(PlayerState(
            player_id=index, hand=tuple(names.card_id(c) for c in hands[player["playerId"]]),
            workers_total=player["numWorkers"], season=SEASONS[player["currentSeason"]]))
    forest = [names.location_id(k) for k in game["locationsMap"]
              if data.location_by_id[names.location_id(k)].kind is LocationKind.FOREST]
    specials = [names.event_id(k) for k in game["eventsMap"] if names.event_id(k).startswith("SPECIAL_")]
    ids = [p["playerId"] for p in game["players"]]
    return GameState(
        players=tuple(players), deck=(), discard=(), meadow=tuple(names.card_id(c) for c in game["meadowCards"]),
        forest=tuple(forest), special_events=tuple(specials), current_player=ids.index(game["activePlayerId"]))


def _resolve(state: GameState, web_input: dict, names: _Names, data: GameDataLoader) -> Action:
    """The engine action for one web input. It must be one of the engine's legal actions."""
    kind, options = web_input["inputType"], web_input.get("clientOptions") or {}
    legal = legal_actions(state, data)
    if kind == "PREPARE_FOR_SEASON":
        wanted: list[Action] = [PrepareForSeason()]
    elif kind == "PLACE_WORKER":
        wanted = [PlaceWorker(names.location_id(options["location"]))]
    elif kind == "CLAIM_EVENT":
        wanted = [ClaimEvent(names.event_id(options["event"]))]
    elif kind == "PLAY_CARD":
        wanted = _play_candidates(web_input, names, legal)
    else:
        raise WebImportError(f"unsupported web input {kind}")
    found = [a for a in legal if a in wanted]
    if not found:
        raise WebImportError(f"{kind} {json.dumps(options)[:160]} is not legal in the engine")
    if len(found) > 1:
        raise WebImportError(f"{kind} matches {len(found)} engine actions: {found[:3]}")
    return found[0]


def _play_candidates(web_input: dict, names: _Names, legal: list[Action]) -> list[Action]:
    options = web_input["clientOptions"]
    card_id = names.card_id(options["card"])
    source = CardSource.MEADOW if options.get("source") == "MEADOW" else CardSource.HAND
    pay = options["paymentOptions"]
    cost = _resources(pay.get("resources") or {})
    use_card = pay.get("cardToUse")
    matches = [a for a in legal if isinstance(a, PlayCard) and a.card_id == card_id and a.source is source
               and a.payment.cost == cost]
    if pay.get("useAssociatedCard"):
        return [a for a in matches if a.payment.kind is PaymentKind.PAIRED]
    if pay.get("cardToDungeon"):
        return [a for a in matches if a.payment.kind is PaymentKind.DUNGEON]
    if use_card:
        kind = PAYMENT_CARD_KINDS.get(use_card)
        return [a for a in matches if a.payment.kind is kind]
    return [a for a in matches if a.payment.kind is PaymentKind.BASE]


def _gains(before: list[str], after: list[str]) -> list[str]:
    return sorted((Counter(after) - Counter(before)).elements())


def _orderings(cards: list[str]):
    unique = list(dict.fromkeys(itertools.permutations(cards))) if len(cards) <= 7 else [tuple(cards)]
    return unique[:MAX_ORDERINGS]


def import_game(data: GameDataLoader, seat_paths: list[Path | str], record_id: str,
                labels: tuple[PlayerLabel, ...]) -> GameRecord:
    """Merge the seat logs of one game into a record that replays through the engine."""
    names = _Names(data)
    seats = [read_seat_log(p) for p in seat_paths]
    games: dict[int, dict] = {}
    for seat in seats:
        games.update(seat.games)
    player_ids = [p["playerId"] for p in next(iter(games.values()))["players"]]
    if sorted(s.player_id for s in seats) != sorted(player_ids):
        raise WebImportError("there must be exactly one log for every seat")
    if len(labels) != len(player_ids):
        raise WebImportError("one label is needed for every seat")
    seat_of = {s.player_id: s for s in seats}

    def hands_at(state_id: int) -> dict[str, list[str]]:
        return {s.player_id: s.hands[state_id] for s in seats if state_id in s.hands}

    first = min(games)
    start_hands = {}
    for seat in seats:
        known = sorted(i for i in seat.hands if i >= first)
        if not known:
            raise WebImportError(f"{seat.path}: no hand was recorded")
        start_hands[seat.player_id] = seat.hands[first] if first in seat.hands else seat.hands[known[0]]
        if first not in seat.hands:
            for later in range(first, known[0] + 1):
                count = next(p for p in games[later]["players"] if p["playerId"] == seat.player_id)["numCardsInHand"]
                if count != len(start_hands[seat.player_id]):
                    raise WebImportError(f"{seat.path}: hand changed before it was first recorded")
    state = _initial_state(games[first], start_hands, names, data)
    first_game = games[first]
    pool = Counter(data.deck_card_ids()) - Counter(state.meadow)
    for hand in start_hands.values():
        pool -= Counter(names.card_id(c) for c in hand)
    deck_total = first_game["deck"]["numCards"]
    if sum(pool.values()) != deck_total:
        raise WebImportError(f"{sum(pool.values())} unseen cards but the web deck holds {deck_total}")
    filler = list(pool.elements())

    steps: list[Step] = []
    prefix: list[str] = []
    current = first
    note = ""
    while current + 1 in games:
        game, after = games[current], games[current + 1]
        actor = game["activePlayerId"]
        sent = [a for sid, a in seat_of[actor].actions if sid == current and _is_complete(a)]
        if not sent:
            note = f"stopped at web state {current}: no input from the acting seat"
            break
        try:
            action = _resolve(state, sent[-1], names, data)
        except WebImportError as error:
            raise WebImportError(f"web state {current}: {error}") from error
        expected = _expected(after, hands_at(current + 1), names)
        hands_before = start_hands if current == first else hands_at(current)
        drawn = _drawn(game, after, hands_before, hands_at(current + 1), names)
        state, chosen = _apply_with_deck(state, action, expected, drawn, filler, after["deck"]["numCards"], data)
        prefix.extend(chosen)
        steps.append(Step(player_ids.index(actor), action, expected))
        current += 1
    if not steps:
        raise WebImportError("no complete step was found in the logs")
    start = _initial_state(games[first], start_hands, names, data)
    tail = Counter(data.deck_card_ids()) - Counter(start.meadow) - Counter(prefix)
    for hand in start_hands.values():
        tail -= Counter(names.card_id(c) for c in hand)
    deck = tuple(prefix) + tuple(tail.elements())
    start = replace(start, deck=deck)
    return GameRecord(record_id, "web", labels, None, tuple(steps), start.to_json(), {}, note, complete=False)


def _is_complete(web_input: dict) -> bool:
    """False for the empty probes the web page sends while a player is still choosing."""
    options = web_input.get("clientOptions")
    if web_input["inputType"] in ("PLAY_CARD",):
        return bool(options and options.get("card"))
    if web_input["inputType"] == "PLACE_WORKER":
        return bool(options and options.get("location"))
    if web_input["inputType"] == "CLAIM_EVENT":
        return bool(options and options.get("event"))
    return True


def _drawn(before: dict, after: dict, hands_before: dict, hands_after: dict, names: _Names) -> list[str]:
    """Card ids that left the deck during one step: gains in every known hand, and in the meadow."""
    cards = _gains([names.card_id(c) for c in before["meadowCards"]], [names.card_id(c) for c in after["meadowCards"]])
    for player_id, hand in hands_after.items():
        if player_id not in hands_before:
            raise WebImportError("a hand is missing for a step: both seats' logs must cover it")
        cards += _gains([names.card_id(c) for c in hands_before[player_id]], [names.card_id(c) for c in hand])
    return cards


def _apply_with_deck(state: GameState, action: Action, expected: dict, drawn: list[str], filler: list[str],
                     deck_after: int, data: GameDataLoader) -> tuple[GameState, list[str]]:
    """Apply `action` with each order of the drawn cards on top of the deck until the engine agrees."""
    padding = tuple(filler[:deck_after])
    last_error = ""
    for order in _orderings(drawn):
        trial = replace(state, deck=tuple(order) + padding)
        try:
            result = apply_action(trial, action, data)
        except IllegalActionError as error:
            last_error = str(error)
            continue
        bad = differences(expected, result)
        if not bad:
            return result, list(order)
        last_error = "differs in " + ", ".join(bad)
    raise WebImportError(f"engine disagrees with the web game after {action}: {last_error}")
