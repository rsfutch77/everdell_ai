"""Turn a game recorded from the desktop Everdell into records that replay through the engine.

The engine starts from the first save. For each later save, the importer searches the engine's legal
moves, limited to the cards and places the game's log names for that stretch, for the moves that turn
one save into the next. A save taken in the middle of an action (a card chosen but not yet paid for)
has no engine state; its decisions are carried to the next save.

The desktop game does not check its own AI's Peddler trades: the AI can give one resource and take
two, or give four and take two. No legal engine move reproduces that, so the game is cut there: the
record ends, and a new record starts from the engine state with the resource counts of the save."""
from dataclasses import replace

from src.game.actions import Action, Choose, ClaimEvent, Pass, PlaceWorker, PlayCard, PrepareForSeason
from src.game.data_loader import GameDataLoader
from src.game.desktopsave import DesktopImportError, DesktopNames, Recording, Table
from src.game.engine import apply_action, legal_actions
from src.game.locations import parse_card_place
from src.game.record import GameRecord, PlayerLabel, Step
from src.game.replay import acting_player, differences
from src.game.scoring import final_score, winners
from src.game.state import GameState, PlayerState, Resources
from src.game.types import Season
from src.game.webmap import option_fits

MAX_DEPTH = 18
MAX_FRONTIER = 4000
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
    """Whether the log of this stretch names what the action touches."""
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
           data: GameDataLoader) -> list[Action] | None:
    """The shortest run of legal engine moves, naming only what the log names, that reaches `expected`."""
    frontier, seen = [(state, [])], {state}
    for _ in range(MAX_DEPTH + 1):
        for current, path in frontier:
            if not differences(expected, current):
                return path
        following = []
        for current, path in frontier:
            for action in legal_actions(current, data):
                if not _allowed(action, atoms, text, vocabulary):
                    continue
                after = apply_action(current, action, data)
                if after not in seen:
                    seen.add(after)
                    following.append((after, path + [action]))
        if not following or len(following) > MAX_FRONTIER:
            return None
        frontier = following
    return None


def _without_resources(expected: dict) -> dict:
    return dict(expected, players=[{f: v for f, v in p.items() if f != "resources"} for p in expected["players"]])


class _Importer:
    """Walks the saves of one recording, collecting steps and cutting a record where the desktop
    game's resource counts cannot be reached by legal moves."""

    def __init__(self, data: GameDataLoader, recording: Recording):
        self.data = data
        self.recording = recording
        self.names = DesktopNames(data)
        self.vocabulary = (set(self.names.card.values()) | set(self.names.location.values())
                           | set(self.names.event.values()))
        self.state = initial_state(recording.tables[0], recording.human)
        self.start = self.state
        self.steps: list[Step] = []
        self.parts: list[tuple[GameState, list[Step], str]] = []  # start, steps, why the part ended

    def _text(self, k: int, carried: str) -> str:
        group = self.recording.decisions[k] if k < len(self.recording.decisions) else ()
        return carried + " ".join(response for _, response in group)

    def _play(self, path: list[Action]) -> None:
        for action in path:
            self.steps.append(Step(acting_player(self.state), action))
            self.state = apply_action(self.state, action, self.data)

    def _failure(self, k: int, text: str, expected: dict) -> str:
        waits = [(s.kind, s.player) for s in self.state.pending[:3]] or f"a turn of player {self.state.current_player}"
        return (f"save {k}: the engine cannot reach it from the save before; decisions: {text[:400]!r}; "
                f"differs in {differences(expected, self.state)}; the engine waits on {waits}")

    def _cut(self, k: int, carried: str) -> None:
        """Reach save k without its resource counts, end the record, and start a new one from the
        engine state with the resource counts of the save."""
        text = self._text(k, carried)
        expected = self.recording.tables[k].expected()
        path = search(self.state, _without_resources(expected), self.names.atoms(text), text,
                      self.vocabulary, self.data)
        if path is None:
            raise DesktopImportError(self._failure(k, text, expected))
        self._play(path)
        got = [[p.resources.twig, p.resources.resin, p.resources.pebble, p.resources.berry]
               for p in self.state.players]
        want = [p["resources"] for p in expected["players"]]
        self.parts.append((self.start, self.steps,
                           f"ends before save {k}: the desktop game holds resources {want}, legal moves give {got}"))
        for index, counts in enumerate(want):
            self.state = self.state.with_player(replace(self.state.player(index), resources=Resources(*counts)))
        self.start, self.steps = self.state, []

    def run(self) -> None:
        tables = self.recording.tables
        carried = ""  # decisions of earlier saves that the engine has not acted on yet
        failed: tuple[int, str, str] | None = None  # the first save of a run the engine could not reach
        k = 1
        while k < len(tables):
            text = self._text(k, carried)
            expected = tables[k].expected()
            path = search(self.state, expected, self.names.atoms(text), text, self.vocabulary, self.data)
            if path is None:
                if failed is None:
                    failed = (k, carried, self._failure(k, text, expected))
                if k - failed[0] < MAX_SKIP and k + 1 < len(tables):
                    carried = text + " "
                else:
                    k = failed[0]
                    self._cut(k, failed[1])
                    failed, carried = None, ""
                k += 1
                continue
            failed = None
            self._play(path)
            if path:
                self.steps[-1] = Step(self.steps[-1].actor, self.steps[-1].action, expected)
            carried = "" if path else text + " "
            k += 1
        self._finish(carried)
        self.parts.append((self.start, self.steps, ""))

    def _finish(self, carried: str) -> None:
        """Play what the log holds after the last save. There is no save to check these moves against,
        so a move is played only while the log allows exactly one legal move."""
        groups = self.recording.decisions[len(self.recording.tables):]
        text = carried + " ".join(response for group in groups for _, response in group)
        atoms = self.names.atoms(text)
        while not self.state.game_over:
            fitting = [a for a in legal_actions(self.state, self.data) if _allowed(a, atoms, text, self.vocabulary)]
            if len(fitting) != 1:
                break
            self._play(fitting)


def import_recording(data: GameDataLoader, recording: Recording, record_id: str,
                     labels: tuple[PlayerLabel, ...]) -> list[GameRecord]:
    """The records of one recorded desktop game, in order. One record when every save is reached by
    legal moves; otherwise one per stretch between cuts, named `<record_id>-partN`. Only the last
    one can be complete and carry the result."""
    if len(recording.seats) != len(labels):
        raise DesktopImportError("one label is needed for every seat")
    importer = _Importer(data, recording)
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
