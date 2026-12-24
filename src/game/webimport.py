"""Import games recorded from the web Everdell (tools/web_recorder.js) as `GameRecord`s.

One log per seat is needed, because a page only shows its own player's hand. The logs are merged by
the web game's state id (ids can skip, so each step runs from one known state to the next).

Each web input becomes the engine actions it stands for. A starting input (a worker, a card, an event,
a season) is matched against the engine's legal actions. A follow-up selection is matched by searching
the engine's `Choose` actions for the shortest sequence that reaches the web game's next state. An input
the engine does not allow, or a result that differs, stops the import with a message naming the step.

The web game never shows the deck order. The cards that left the deck during a step are read from the
cards that became visible (hands, meadow, cities); cards drawn and discarded unseen are filled from
cards never seen later. The order inside one step is found by trying each against the engine, so the
record carries a deck that replays exactly."""
import itertools
import json
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from src.game.actions import Action, Choose
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.errors import IllegalActionError
from src.game.record import GameRecord, PlayerLabel, Step
from src.game.replay import acting_player, differences
from src.game.scoring import final_score, winners
from src.game.state import GameState, PlayerState
from src.game.types import LocationKind
from src.game.webmap import (
    SEASONS, SIMPLE_INPUTS, Names, WebImportError, counter_gains, head_action, option_fits, resources_of,
)

MAX_ORDERINGS = 5040
MAX_CHOICES = 12
MAX_SPAN = 3
PADDING_CARD = "FARM"  # fills the deck below the cards that matter; drawing it shows up as a mismatch
PENDING_INPUTS = ("SELECT_", "DISCARD_CARDS")


@dataclass
class _Seat:
    path: str
    player_id: str
    games: dict[int, dict] = field(default_factory=dict)  # state id -> public game state
    hands: dict[int, list[str]] = field(default_factory=dict)  # state id -> this seat's hand
    inputs: dict[int, list[str]] = field(default_factory=dict)  # state id -> input types offered to this seat
    actions: list[tuple[int, dict]] = field(default_factory=list)  # (state id when sent, game input)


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
            props = entry["pageProps"]
            game, me, offered = props["gameJSON"]["gameState"], props["viewingPlayerJSON"], props["gameInputs"]
        else:
            res = entry["response"]
            game, me, offered = res["game"]["gameState"], res["viewingPlayer"], res["gameInputs"]
        if me is None:
            raise WebImportError(f"{path}: a spectator log has no hands")
        seat = seat or _Seat(str(path), me["playerId"])
        current = game["gameStateId"]
        seat.games[current] = game
        seat.inputs[current] = [i["inputType"] for i in offered]
        if me.get("cardsInHand") is not None:
            seat.hands[current] = list(me["cardsInHand"])
    if seat is None:
        raise WebImportError(f"{path}: no states in the log")
    return seat


def _city_ids(player: dict, names: Names) -> list[str]:
    ids = []
    for name, copies in player["playedCards"].items():
        ids.extend([names.card_id(name)] * len(copies))
    return sorted(ids)


def _expected(game: dict, hands: dict[str, list[str]], names: Names) -> dict:
    """The comparable facts of a web state, as `replay.snapshot` fields."""
    players = []
    for player in game["players"]:
        res = resources_of(player["resources"])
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


def _visible(game: dict, hands: dict[str, list[str]], names: Names) -> Counter:
    """Every card id that can be seen: known hands, the meadow and every city."""
    seen = Counter(names.card_id(c) for c in game["meadowCards"])
    for player in game["players"]:
        seen.update(_city_ids(player, names))
    for hand in hands.values():
        seen.update(names.card_id(c) for c in hand)
    return seen


def _initial_state(game: dict, hands: dict[str, list[str]], names: Names, data: GameDataLoader) -> GameState:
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
        forest=tuple(forest), special_events=tuple(specials), current_player=ids.index(game["activePlayerId"]),
        discard_overdraw=True)


def _is_complete(web_input: dict) -> bool:
    """False for the empty probes the web page sends while a player is still choosing."""
    options = web_input.get("clientOptions")
    key = {"PLAY_CARD": "card", "PLACE_WORKER": "location", "CLAIM_EVENT": "event",
           "VISIT_DESTINATION_CARD": "playedCard"}.get(web_input["inputType"])
    return bool(options and options.get(key)) if key else True


class _Game:
    """The merged logs of one game, and the engine run that follows them."""

    def __init__(self, data: GameDataLoader, seat_paths, labels):
        self.data = data
        self.names = Names(data)
        # Names from answered prompts that changed nothing visible, so no engine choice is matched yet
        # (declining a Monk or a Peddler). They stay allowed until a later answer accounts for them.
        self.carried: set[str] = set()
        self.seats = [read_seat_log(p) for p in seat_paths]
        self.games: dict[int, dict] = {}
        for seat in self.seats:
            self.games.update(seat.games)
        self.player_ids = [p["playerId"] for p in next(iter(self.games.values()))["players"]]
        if sorted(s.player_id for s in self.seats) != sorted(self.player_ids):
            raise WebImportError("there must be exactly one log for every seat")
        if len(labels) != len(self.player_ids):
            raise WebImportError("one label is needed for every seat")
        self.seat_of = {s.player_id: s for s in self.seats}
        self.ids = sorted(self.games)

    def hands_at(self, state_id: int) -> dict[str, list[str]]:
        return {s.player_id: s.hands[state_id] for s in self.seats if state_id in s.hands}

    def start_hands(self) -> dict[str, list[str]]:
        first, hands = self.ids[0], {}
        for seat in self.seats:
            known = sorted(i for i in seat.hands if i >= first)
            if not known:
                raise WebImportError(f"{seat.path}: no hand was recorded")
            hands[seat.player_id] = seat.hands[known[0]]
            for later in self.ids[:self.ids.index(known[0]) + 1]:
                count = next(p for p in self.games[later]["players"] if p["playerId"] == seat.player_id)["numCardsInHand"]
                if count != len(hands[seat.player_id]):
                    raise WebImportError(f"{seat.path}: hand changed before it was first recorded")
        return hands

    def web_action(self, state_id: int) -> dict | None:
        actor = self.games[state_id]["activePlayerId"]
        sent = [a for sid, a in self.seat_of[actor].actions if sid == state_id and _is_complete(a)]
        return sent[-1] if sent else None

    def span_inputs(self, i: int, span: int) -> list[dict] | None:
        """The web inputs for steps i .. i+span-1 when they are one player's start and follow-ups."""
        if i + span >= len(self.ids):
            return None
        inputs = []
        for k in range(i, i + span):
            sent = self.web_action(self.ids[k])
            first = k == i
            if sent is None or (not first and not sent["inputType"].startswith(PENDING_INPUTS)):
                return None
            if self.games[self.ids[k]]["activePlayerId"] != self.games[self.ids[i]]["activePlayerId"]:
                return None
            inputs.append(sent)
        return inputs

    def still_pending(self, state_id: int) -> bool | None:
        """Whether the acting seat is still being asked to choose, from its own log; None if unknown."""
        offered = self.seat_of[self.games[state_id]["activePlayerId"]].inputs.get(state_id)
        return None if offered is None else any(i.startswith(PENDING_INPUTS) for i in offered)


def import_game(data: GameDataLoader, seat_paths: list[Path | str], record_id: str,
                labels: tuple[PlayerLabel, ...]) -> GameRecord:
    """Merge the seat logs of one game into a record that replays through the engine."""
    web = _Game(data, seat_paths, labels)
    names, ids = web.names, web.ids
    start_hands = web.start_hands()
    state = _initial_state(web.games[ids[0]], start_hands, names, data)
    pool = Counter(data.deck_card_ids()) - Counter(state.meadow)
    for hand in start_hands.values():
        pool -= Counter(names.card_id(c) for c in hand)
    deck_total = web.games[ids[0]]["deck"]["numCards"]
    if sum(pool.values()) != deck_total:
        raise WebImportError(f"{sum(pool.values())} unseen cards but the web deck holds {deck_total}")

    plan = _plan_draws(web, start_hands, pool)
    unseen = list(plan.free.elements())
    steps: list[Step] = []
    prefix: list[str] = []
    note = ""
    i = 0
    while i < len(ids) - 1:
        here = ids[i]
        if web.web_action(here) is None:
            note = f"stopped at web state {here}: no input from the acting seat"
            break
        try:
            state, new_steps, chosen, span, unseen = _follow(web, plan, state, i, unseen)
        except WebImportError as error:
            raise WebImportError(f"web state {here}: {error}") from error
        steps.extend(new_steps)
        prefix.extend(chosen)
        i += span
    if not steps:
        raise WebImportError("no complete step was found in the logs")
    start = _initial_state(web.games[ids[0]], start_hands, names, data)
    tail = pool - Counter(prefix)
    if any(n < 0 for n in tail.values()):
        raise WebImportError("a card was drawn more often than it exists")
    start = replace(start, deck=tuple(prefix) + tuple(tail.elements()))
    result = {}
    if state.game_over:  # every seat ended its game: the engine's totals become the record's result
        result = {"scores": [final_score(state, p, data) for p in range(state.num_players)],
                  "winners": winners(state, data)}
    return GameRecord(record_id, "web", labels, None, tuple(steps), start.to_json(), result, note,
                      complete=state.game_over)


@dataclass
class _Plan:
    observed: list[list[str]]  # per step: cards that became visible
    hidden: list[int]  # per step: cards drawn that were never seen
    free: Counter  # cards never seen in any step, available to fill hidden draws


def _plan_draws(web: _Game, start_hands: dict, pool: Counter) -> _Plan:
    names, observed, hidden = web.names, [], []
    for here, after_id in zip(web.ids, web.ids[1:]):
        game, after = web.games[here], web.games[after_id]
        hands_after = web.hands_at(after_id)
        hands_before = start_hands if here == web.ids[0] else web.hands_at(here)
        known = set(hands_after) & set(hands_before)
        seen_after = _visible(after, {p: hands_after[p] for p in known}, names)
        seen_prev = _visible(game, {p: hands_before[p] for p in known}, names)
        gained = counter_gains(seen_prev, seen_after)
        count = game["deck"]["numCards"] - after["deck"]["numCards"]
        # A card revealed by an effect (Postal Pigeon) leaves the deck one step before it is seen.
        for card in gained[count:] if count < len(gained) else []:
            earlier = next((k for k in range(len(hidden) - 1, -1, -1) if hidden[k] > 0), None)
            if earlier is None:
                raise WebImportError(f"web state {here}: {card} appeared but no earlier draw was unseen")
            observed[earlier].append(card)
            hidden[earlier] -= 1
        gained = gained[:count]
        observed.append(gained)
        hidden.append(count - len(gained))
    taken = Counter(card for cards in observed for card in cards)
    return _Plan(observed, hidden, pool - taken)


def _follow(web: _Game, plan, state: GameState, i: int, unseen: list[str]):
    """Run the web input at step `i`. When one engine decision stands for several web inputs (a payment
    followed by a gain), the next inputs of the same player are merged in, up to MAX_SPAN."""
    failure = ""
    for span in range(1, MAX_SPAN + 1):
        sents = web.span_inputs(i, span)
        if sents is None:
            break
        after_id = web.ids[i + span]
        expected = _expected(web.games[after_id], web.hands_at(after_id), web.names)
        observed = [c for k in range(i, i + span) for c in plan.observed[k]]
        hidden = sum(plan.hidden[i:i + span])
        extra, rest = unseen[:hidden], unseen[hidden:]
        try:
            result, steps, chosen = _apply_web_action(web, state, sents, expected, observed, extra, rest, after_id)
        except WebImportError as error:
            failure = str(error)
            continue
        return result, steps, chosen, span, rest
    raise WebImportError(failure or "no engine action matched")


def _apply_web_action(web: _Game, state: GameState, sents: list[dict], expected: dict, observed: list[str],
                      extra: list[str], tail: list[str], after_id: int):
    """Find the engine actions and deck order that turn `state` into the web state `after_id`."""
    data, sent = web.data, sents[0]
    kind = sent["inputType"]
    if kind not in SIMPLE_INPUTS and not kind.startswith(PENDING_INPUTS):
        raise WebImportError(f"unsupported web input {kind}")
    pending_after = web.still_pending(after_id)
    drawn = list(observed) + list(extra)
    room = expected["deck_size"]
    padding = tuple(tail[:room]) + (PADDING_CARD,) * max(0, room - len(tail))
    atoms = set().union(*(web.names.atoms([item.get("clientOptions") or {}, item.get("cardContext")]) for item in sents))
    atoms |= web.carried
    vocabulary = set(web.names.card.values()) | set(web.names.location.values()) | {"twig", "resin", "pebble", "berry"}
    last_error = "no engine action matched"
    for order in _orderings(drawn):
        trial = replace(state, deck=tuple(order) + padding)
        actions: list[Action] = []
        try:
            if kind in SIMPLE_INPUTS:
                action = head_action(sent, legal_actions(trial, data), web.names, web.player_ids)
                actions = [action]
                start = [apply_action(trial, action, data)]
            else:
                start = [trial]
        except IllegalActionError as error:
            last_error = str(error)
            continue
        found = _search(start[0], expected, pending_after, atoms, vocabulary, data)
        if found is None:
            last_error = f"engine state differs after {actions or kind}: {_why(start[0], expected)}"
            continue
        result, choices = found
        web.carried = set(atoms) if not actions and not choices and trial.pending else set()
        steps = _as_steps(state, trial, actions + choices, data)
        if steps:  # a web prompt the engine settles by itself adds no step
            steps[-1] = replace(steps[-1], expected=expected)
        return result, steps, list(order)
    raise WebImportError(f"engine disagrees with the web game: {last_error}")


def _why(state: GameState, expected: dict) -> str:
    parts = differences(expected, state)
    if state.pending:
        parts.append(f"engine waits on {state.pending[0].kind} for player {state.pending[0].player}")
    return ", ".join(parts) or "pending decision"


def _as_steps(before: GameState, trial: GameState, actions: list[Action], data: GameDataLoader) -> list[Step]:
    steps, state = [], trial
    for action in actions:
        steps.append(Step(acting_player(state), action))
        state = apply_action(state, action, data)
    return steps


def _search(state: GameState, expected: dict, pending_after: bool | None, atoms: set[str], vocabulary: set[str],
            data: GameDataLoader) -> tuple[GameState, list[Action]] | None:
    """The shortest run of `Choose` actions from `state` that matches the web state."""
    frontier = [(state, [])]
    for _ in range(MAX_CHOICES + 1):
        for current, chosen in frontier:
            if not differences(expected, current) and (pending_after is None or bool(current.pending) == pending_after):
                return current, chosen
        following = []
        for current, chosen in frontier:
            if not current.pending:
                continue
            for action in legal_actions(current, data):
                if isinstance(action, Choose) and option_fits(action.option, atoms, vocabulary):
                    following.append((apply_action(current, action, data), chosen + [action]))
        if not following:
            return None
        frontier = following
    return None


def _orderings(cards: list[str]):
    unique = list(dict.fromkeys(itertools.permutations(cards))) if len(cards) <= 7 else [tuple(cards)]
    return unique[:MAX_ORDERINGS]
