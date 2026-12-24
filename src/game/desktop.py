"""Turn a game recorded from the desktop Everdell into records that replay through the engine.

The engine starts from the first save. For each later save, the importer searches the engine's legal
moves, limited to the cards and places the game's log names for that stretch, for the moves that turn
one save into the next. A save taken in the middle of an action (a card chosen but not yet paid for)
has no engine state; its decisions are carried to the next save.

The desktop game does not check its own AI's Peddler trades: the AI can give one resource and take
two, or give four and take two. No legal engine move reproduces that, so the game is cut there: the
record ends, and a new record starts from the engine state with the resource counts of the save."""
import logging
import time
from dataclasses import replace

from src.game.actions import Action, Choose, ClaimEvent, Pass, PlaceWorker, PlayCard, PrepareForSeason
from src.game.data_loader import GameDataLoader
from src.game.desktopsave import ANYTHING, DesktopImportError, DesktopNames, Recording, Table
from src.game.engine import apply_action, legal_actions
from src.game.locations import parse_card_place
from src.game.record import GameRecord, PlayerLabel, Step
from src.game.replay import acting_player, differences
from src.game.scoring import final_score, winners
from src.game.state import CityCard, GameState, PlayerState, Resources
from src.game.types import Season
from src.game.webmap import option_fits

logger = logging.getLogger(__name__)

MAX_DEPTH = 18
MAX_FRONTIER = 1000  # states carried from one depth to the next
MAX_VISITED = 20_000  # states one search may look at while a game is being played
DEEP_VISITED = 200_000  # the same for the import of a finished recording
DEEP_FRONTIER = 400  # states carried from one depth to the next in that import
PASS_PROMPT = "leaf.turn.select.pass"  # the human can only pass
TURN_PROMPT = "leaf.turn.select."
TRACK_SECONDS = 8.0  # the longest one search may take while a live game waits  # the desktop game asks the human for a turn
CLOSING_WINDOW, CLOSING_DEPTH, CLOSING_FRONTIER = 3, 150, 3000  # the search of `_finish_to_scores`
MAX_SKIP = 4  # saves in a row that may fall in the middle of one action


def initial_state(table: Table, current: int) -> GameState:
    """The engine state of the first save. Cities must still be empty, since card state is not read."""
    if any(p["city"] for p in table.players):
        raise DesktopImportError("the recording starts after cards were played; record from the start of a game")
    players = []
    for index, p in enumerate(table.players):
        players.append(PlayerState(
            player_id=index, hand=tuple(p["hand"]), resources=Resources(*p["resources"]),
            point_tokens=p["tokens"], season=Season(p["season"]),
            workers_total=p["reserve"] + len(p["deployed"]), deployed=tuple(p["deployed"])))
    return GameState(players=tuple(players), deck=table.deck, discard=table.discard, meadow=table.meadow,
                     forest=table.forest, special_events=table.special_events, current_player=current)


def _allowed(action: Action, atoms: set[str], text: str, vocabulary: set[str]) -> bool:
    """Whether the log of this stretch names what the action touches. ANYTHING in the text allows
    every action: a live save lists no changes for the human's own move."""
    if ANYTHING in text:
        return True
    if isinstance(action, Choose):
        return option_fits(action.option, atoms, vocabulary)
    if isinstance(action, PlayCard):
        return action.card_id in atoms
    if isinstance(action, PlaceWorker):
        place = parse_card_place(action.location_id)
        return (place[1] if place else action.location_id) in atoms
    if isinstance(action, ClaimEvent):
        return action.event_id in atoms
    if isinstance(action, PrepareForSeason):
        return "PrepareForSeason" in text
    return isinstance(action, Pass) and "EndGame" in text


def search(state: GameState, expected: dict, atoms: set[str], text: str, vocabulary: set[str],
           data: GameDataLoader, accept=None, free: int | None = None,
           visited: int = MAX_VISITED, carried: int = MAX_FRONTIER,
           seconds: float | None = None) -> list[Action] | None:
    """The shortest run of legal engine moves, naming only what the log names, that reaches
    `expected` in a state `accept` allows. A move of the `free` seat needs no mention in the log,
    and neither does a seat's only legal move. A depth with more than `carried` states keeps those
    nearest the save, and the search gives up after `visited` states, or after `seconds` when given."""
    frontier, seen = [(state, [])], {state}
    deadline = None if seconds is None else time.monotonic() + seconds
    for _ in range(MAX_DEPTH + 1):
        for current, path in frontier:
            if not differences(expected, current) and (accept is None or accept(current)):
                return path
        following = []
        for current, path in frontier:
            if len(seen) > visited or (deadline is not None and time.monotonic() > deadline):
                return None
            actions = legal_actions(current, data)
            unnamed = acting_player(current) == free or len(actions) == 1
            for action in actions:
                if not unnamed and not _allowed(action, atoms, text, vocabulary):
                    continue
                after = apply_action(current, action, data)
                if after not in seen:
                    seen.add(after)
                    following.append((after, path + [action]))
        if not following or len(seen) > visited:
            return None
        if len(following) > carried:
            following = sorted(following, key=lambda item: len(differences(expected, item[0])))[:carried]
        frontier = following
    return None


def _without_resources(expected: dict) -> dict:
    return dict(expected, players=[{f: v for f, v in p.items() if f != "resources"} for p in expected["players"]])


def _without_piles(expected: dict) -> dict:
    return {f: v for f, v in expected.items() if f not in ("deck_size", "discard_size")}


class _Importer:
    """Walks the saves of one recording, collecting steps and cutting a record where the desktop
    game's resource counts cannot be reached by legal moves."""

    def __init__(self, data: GameDataLoader, recording: Recording,
                 visited: int = MAX_VISITED, carried: int = MAX_FRONTIER):
        self.data = data
        self.recording = recording
        self.names = DesktopNames(data)
        self.vocabulary = (set(self.names.card.values()) | set(self.names.location.values())
                           | set(self.names.event.values()))
        self.free = recording.human if recording.free_human else None
        self.limits = {"visited": visited, "carried": carried}
        self.first = 0  # the save the engine state stands at when `run` starts
        self.synced: tuple[int, GameState] | None = None  # the last save the engine state is known to match
        self.state = initial_state(recording.tables[0], recording.human)
        self.start = self.state
        self.steps: list[Step] = []
        self.parts: list[tuple[GameState, list[Step], str]] = []  # start, steps, why the part ended

    def _text(self, k: int, carried: str) -> str:
        group = self.recording.decisions[k] if k < len(self.recording.decisions) else ()
        return carried + " ".join(response for _, response in group)

    def _accept(self, k: int):
        """What the engine state must be at save k besides its table: where the save shows the
        human a turn, the engine waits on that seat with no decision left open."""
        prompts = self.recording.prompts
        if k >= len(prompts) or not prompts[k].startswith(TURN_PROMPT):
            return None
        human = self.recording.human
        return lambda state: not state.pending and state.current_player == human and not state.game_over

    def _play(self, path: list[Action]) -> None:
        for action in path:
            self.steps.append(Step(acting_player(self.state), action))
            self.state = apply_action(self.state, action, self.data)

    def _failure(self, k: int, text: str, expected: dict) -> str:
        waits = [(s.kind, s.player) for s in self.state.pending[:3]] or f"a turn of player {self.state.current_player}"
        return (f"save {k}: the engine cannot reach it from the save before; decisions: {text[:400]!r}; "
                f"differs in {differences(expected, self.state)}; the engine waits on {waits}")

    def _cut(self, k: int, carried: str) -> int:
        """Reach save k without its resource counts, or without its pile sizes (A54), or without
        both; end the record, and start a new one from the engine state with those of the save."""
        text = self._text(k, carried)
        table = self.recording.tables[k]
        expected = table.expected()
        for loosen in (_without_resources, _without_piles, lambda e: _without_piles(_without_resources(e))):
            path = search(self.state, loosen(expected), self.names.atoms(text), text, self.vocabulary, self.data, self._accept(k), free=self.free, **self.limits)
            if path is not None:
                break
        else:
            return self._reset(k, self._failure(k, text, expected))
        self._play(path)
        got = [[p.resources.twig, p.resources.resin, p.resources.pebble, p.resources.berry]
               for p in self.state.players]
        want = [p["resources"] for p in expected["players"]]
        why = []
        if got != want:
            why.append(f"the desktop game holds resources {want}, legal moves give {got}")
        piles = (len(self.state.deck), len(self.state.discard))
        if piles != (len(table.deck), len(table.discard)):
            why.append(f"the desktop game holds a deck and a discard pile of {(len(table.deck), len(table.discard))}, "
                       f"legal moves give {piles}")
            self.state = replace(self.state, deck=table.deck, discard=table.discard)
        self.parts.append((self.start, self.steps, f"ends before save {k}: " + "; ".join(why)))
        for index, counts in enumerate(want):
            self.state = self.state.with_player(replace(self.state.player(index), resources=Resources(*counts)))
        self.start, self.steps = self.state, []
        return k

    def _reset(self, k: int, why: str) -> int:
        """End the record before save k, which legal moves do not reach, and start a new one from
        the first save at or after k that shows the human a turn: the engine state is set from
        that save (`resync`). Returns that save's index. Needs the recording's prompts."""
        prompts = self.recording.prompts
        turn = next((i for i in range(k, len(prompts)) if prompts[i].startswith(TURN_PROMPT)), None)
        if turn is None:
            raise DesktopImportError(why)
        self.parts.append((self.start, self.steps, "the engine could not follow: " + why))
        self.state = resync(self.state, self.recording.tables[turn], self.recording.human)
        self.start, self.steps = self.state, []
        return turn

    def run(self, finish: bool = True) -> None:
        tables = self.recording.tables
        carried = ""  # decisions of earlier saves that the engine has not acted on yet
        failed: tuple[int, str, str] | None = None  # the first save of a run the engine could not reach
        k = self.first + 1
        while k < len(tables):
            text = self._text(k, carried)
            expected = tables[k].expected()
            path = search(self.state, expected, self.names.atoms(text), text, self.vocabulary, self.data, self._accept(k), free=self.free, **self.limits)
            if path is None:
                if failed is None:
                    failed = (k, carried, self._failure(k, text, expected))
                if k - failed[0] < MAX_SKIP and k + 1 < len(tables):
                    carried = text + " "
                else:
                    settled = k - failed[0] >= MAX_SKIP  # not just the newest save of a game in progress
                    k = self._cut(failed[0], failed[1])
                    failed, carried = None, ""
                    if settled:
                        self.synced = (k, self.state)
                k += 1
                continue
            failed = None
            self._play(path)
            if path:
                self.steps[-1] = Step(self.steps[-1].actor, self.steps[-1].action, expected)
            carried = "" if path else text + " "
            if path:
                self.synced = (k, self.state)
            k += 1
        if finish and not (self.recording.finals and self._finish_to_scores()):
            self._finish(carried)
        self.parts.append((self.start, self.steps, ""))

    def _finish_to_scores(self) -> bool:
        """Play the moves made after the last save, which no save checks: the log's responses in
        their order, to an end of the game with the desktop game's final scores. Each move must be
        named by a response at or just after the last one used, be a seat's only legal move, or be
        the free seat's pass. True when such a run of moves exists; it is then played."""
        groups = self.recording.decisions[len(self.recording.tables):]
        responses = [response for group in groups for _, response in group]
        named = [self.names.atoms(response) for response in responses]
        finals = list(self.recording.finals)

        def fits(action: Action, at: int) -> int | None:
            for j in range(max(at - 1, 0), min(at + CLOSING_WINDOW, len(responses))):
                if _allowed(action, named[j], responses[j], self.vocabulary):
                    return max(at, j + 1)
            return None

        frontier, seen = [(self.state, 0, [])], {(self.state, 0)}
        for _ in range(CLOSING_DEPTH):
            following = []
            for state, at, path in frontier:
                if state.game_over:
                    if [final_score(state, p, self.data) for p in range(state.num_players)] == finals:
                        self._play(path)
                        return True
                    continue
                actions = legal_actions(state, self.data)
                for action in actions:
                    if acting_player(state) == self.free:
                        after = at if isinstance(action, Pass) or state.pending else None
                    else:
                        after = at if len(actions) == 1 else fits(action, at)
                    if after is None:
                        continue
                    reached = apply_action(state, action, self.data)
                    if (reached, after) not in seen:
                        seen.add((reached, after))
                        following.append((reached, after, path + [action]))
            if not following:
                return False
            frontier = sorted(following, key=lambda item: -item[1])[:CLOSING_FRONTIER]
        return False

    def _finish(self, carried: str) -> None:
        """Play what the log holds after the last save. There is no save to check these moves against,
        so a move is played only while the log allows exactly one legal move."""
        groups = self.recording.decisions[len(self.recording.tables):]
        text = carried + " ".join(response for group in groups for _, response in group)
        atoms = self.names.atoms(text)
        prompts = self.recording.prompts
        if (prompts and prompts[-1] == PASS_PROMPT and not self.state.pending and not self.state.game_over
                and self.state.current_player == self.recording.human):
            self._play([Pass()])  # the last save offers the human nothing but the pass
        while not self.state.game_over:
            fitting = [a for a in legal_actions(self.state, self.data) if _allowed(a, atoms, text, self.vocabulary)]
            if len(fitting) != 1:
                break
            self._play(fitting)


def resync(state: GameState, table: Table, human: int) -> GameState:
    """The engine state set to a save the engine could not reach, with the human to move. What a
    save does not give (a card's own tokens, stored resources and prisoners, points on events) is
    kept from `state` where the card is still in the city, so the result is an approximation."""
    players = []
    for index, seat in enumerate(table.players):
        before = state.player(index)
        old = list(before.city)
        city = []
        for card_id in seat["city"]:
            kept = next((c for c in old if c.card_id == card_id), None)
            if kept:
                old.remove(kept)
            city.append(kept or CityCard(card_id))
        players.append(replace(
            before, hand=tuple(seat["hand"]), city=tuple(city), resources=Resources(*seat["resources"]),
            point_tokens=seat["tokens"], season=Season(seat["season"]), deployed=tuple(seat["deployed"]),
            workers_total=seat["reserve"] + len(seat["deployed"]), events=tuple(seat["events"])))
    claimed = tuple((event, index) for index, seat in enumerate(table.players) for event in seat["events"])
    return replace(state, players=tuple(players), deck=table.deck, discard=table.discard, meadow=table.meadow,
                   claimed_events=claimed, current_player=human, pending=())


def track(data: GameDataLoader, recording: Recording, memo: dict | None = None) -> GameState:
    """The engine state at the last save of a game still in progress. `memo`, kept by the caller
    between calls on the same game, lets a call start from the last save an earlier call matched.
    When the engine cannot follow the game to the last save, the state is `resync`ed to it and
    `memo["lost"]` lists the saves where that happened."""
    importer = _Importer(data, recording)
    importer.limits["seconds"] = TRACK_SECONDS  # live play waits on this: a slow search gives way to a resync
    if memo and "synced" in memo:
        importer.first, importer.state = memo["synced"]
    human, last = recording.human, len(recording.tables) - 1
    try:
        importer.run(finish=False)  # the moves after the last save are still to be made
    except DesktopImportError as error:
        logger.warning("engine state set from save %d: %s", last, str(error)[:300])
        state = resync(importer.state, recording.tables[last], human)
        if memo is not None:
            memo["synced"] = (last, state)
            memo.setdefault("lost", []).append(last)
        return state
    if memo is not None and importer.synced:
        memo["synced"] = importer.synced
    state = importer.state

    def humans_move(candidate: GameState) -> bool:
        return candidate.game_over or acting_player(candidate) == human

    if not humans_move(state):  # a save is written when the human is asked: finish the opponent's choices
        text = importer._text(last, "")
        path = search(state, recording.tables[last].expected(), importer.names.atoms(text), text,
                      importer.vocabulary, data, accept=humans_move, seconds=TRACK_SECONDS)
        for action in path or []:
            state = apply_action(state, action, data)
    if not humans_move(state) or state.pending:
        logger.warning("engine state set from save %d: the engine does not wait on the human there", last)
        state = resync(state, recording.tables[last], human)
        if memo is not None:
            memo["synced"] = (last, state)
            memo.setdefault("lost", []).append(last)
    return state


def import_recording(data: GameDataLoader, recording: Recording, record_id: str,
                     labels: tuple[PlayerLabel, ...]) -> list[GameRecord]:
    """The records of one recorded desktop game, in order. One record when every save is reached by
    legal moves; otherwise one per stretch between cuts, named `<record_id>-partN`. Only the last
    one can be complete and carry the result."""
    if len(recording.seats) != len(labels):
        raise DesktopImportError("one label is needed for every seat")
    importer = _Importer(data, recording, DEEP_VISITED, DEEP_FRONTIER)
    importer.run()
    final = importer.state
    result = {}
    if final.game_over:
        result = {"scores": [final_score(final, p, data) for p in range(final.num_players)],
                  "winners": winners(final, data)}
    records = []
    count = len(importer.parts)
    for index, (start, steps, why) in enumerate(importer.parts):
        last = index == count - 1
        name = record_id if count == 1 else f"{record_id}-part{index + 1}"
        notes = f"desktop game {recording.game_id}" + (f", part {index + 1} of {count}" if count > 1 else "")
        records.append(GameRecord(name, "desktop", labels, None, tuple(steps), start.to_json(),
                                  result if last else {}, notes + (f"; {why}" if why else ""),
                                  complete=last and final.game_over))
    return records
