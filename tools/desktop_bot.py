"""Play the desktop Everdell with a scripted bot, through the mouse.

    python -m tools.desktop_recorder          # in another terminal, before the game starts
    python -m tools.desktop_bot --bot engine  # with a game open at the human's first prompt

Each turn the bot rebuilds the engine state from the recorder's saves, asks the scripted bot for a
move among those it knows how to make on screen, makes it, and waits for the next save. The newest
save says which prompt is showing. It stops, with a
capture of the window, at a prompt or a position it does not know, when the engine cannot follow
the game, when the banner is clicked, and when the game ends. The bot sees only what a player sees:
moves are chosen from an `Observation`, although the tracked engine state holds every card."""
import argparse
import json
import logging
import shutil
import time
from pathlib import Path

from src.ai.bots import STYLES, make_bot
from src.game.actions import Action, CardSource, ClaimEvent, Pass, PaymentKind, PlaceWorker, PlayCard, PrepareForSeason
from src.game.data_loader import GameDataLoader
from src.game.desktop import track
from src.game.desktopsave import ANYTHING, EXACT, DesktopImportError, Live, read_live
from src.game.engine import apply_action, legal_actions
from src.game.locations import parse_card_place
from src.game.observation import observe
from src.game.replay import acting_player
from src.game.state import GameState
from tools import desktop_marks, desktop_screen as screen
from tools.desktop_driver import DriverError, Session
from tools.desktop_recorder import GAME_DIR, LOG_FILE
from tools.desktop_watch import Stuck, Watch

logger = logging.getLogger(__name__)
CONFIRMS = ("leaf.turn.confirmOrUndo", "leaf.production.confirmOrUndo")  # answered with the tick
TURN_PROMPT = "leaf.turn.select."  # workerorcard, cardorprepare, worker, prepare, cardorpass
OCCUPY = "leaf.play.occupy.select"  # "Choose a Construction to Occupy to play for free?"
RESOURCES = "leaf.resources.any"  # "Choose N resources to gain"
NOTHING = ".none"  # a prompt that only reports nothing to choose ("no Production cards to activate"): the tick
QUIET = 1.0  # seconds without a newer save before the bot acts on the newest one
ANSWER_TIMEOUT = 20.0
INPUT_WAIT = 6.0  # seconds to wait for the save an input causes
ATTEMPTS = 3
MARK_ROUNDS = 6  # marker clicks tried for one prompt
TICK_WAIT, BRIGHT = 2.0, 600  # seconds to wait for the tick; summed colour of its white mark
WARNING_WAIT = 4.0  # seconds a warning may take to show after the button is clicked
STONE_CHANGE = 60  # summed colour difference that counts as the button having changed
START_TIMEOUT, END_TIMEOUT = 90.0, 900.0  # seconds for a game to start, and to end after the bot's pass
EXPLORED = Path("output/desktop/explored.json")  # kinds of move the explore mode has made
LOG_LAG = 30.0  # seconds the game's log may trail the game


class BotStop(Exception):
    """The bot cannot go on. The message says why."""


def turn_gesture(action: Action, state: GameState, live: Live, data: GameDataLoader, strict: bool = True):
    """The mouse moves that make a turn's first action, as a list of (kind, positions), or None
    when the bot does not know how to make it or how to answer what the game would ask next."""
    human, table = live.recording.human, live.recording.tables[-1]
    after = apply_action(state, action, data)
    if strict and after.pending and (after.pending[0].kind not in ANSWERS or after.pending[0].player != human):
        return None  # with `strict` off the move is made anyway and the bot stops at the prompt it leads to
    if isinstance(action, PlaceWorker):
        spot = screen.place(table, action.location_id)
        card = parse_card_place(action.location_id)
        if card and card[0] == human:  # a Destination card of the bot's own city
            shown = screen.city_order(table.players[human]["city"], data)
            first = shown.index(card[1])
            # The card's place on screen is a guess (A58, and a second row is not measured):
            # the paw under the guessed card first, then the paw under every other card.
            others = [i for i in range(len(shown)) if i != first]
            def visit(index: int) -> list:
                row, column = divmod(index, screen.MY_CITY_WIDTH)
                scoot = [("drag", screen.SCOOT_DOWN), ("pause", 1.0)] * row  # a lower row is off screen at Home
                return [("click", screen.HOME), ("pause", 1.0)] + scoot + [("drag", screen.WORKER + screen.my_city_paw(column))]
            return [("tries", [visit(i) for i in [first] + others])]
        return [("drag", screen.WORKER + spot)] if spot else None
    if isinstance(action, ClaimEvent):
        if action.event_id in screen.BASIC_EVENTS:
            spots = [screen.BASIC_EVENTS[action.event_id]]
        else:
            first = table.special_events.index(action.event_id) % len(screen.SPECIAL_EVENTS)
            spots = [screen.SPECIAL_EVENTS[first]] + [s for i, s in enumerate(screen.SPECIAL_EVENTS) if i != first]
        return [("click", screen.TREE), ("pause", 2.5), ("tries", [("drag", screen.WORKER + spot) for spot in spots])]
    if isinstance(action, (PrepareForSeason, Pass)):  # the same button; it reads Pass in autumn
        if table.players[human]["reserve"]:
            return None  # the game shows the button only when no worker is left to place
        return [("prepare", screen.PREPARE)]
    if isinstance(action, PlayCard):
        ways = [a for a in legal_actions(state, data) if isinstance(a, PlayCard)
                and a.card_id == action.card_id and a.source is action.source]
        # The drag is the same however the card is paid for; the game then asks (occupy a
        # Construction, use an ability) and those dialogs have their own answers. One way per
        # card is kept, the plain payment where there is one.
        plain = (PaymentKind.BASE, PaymentKind.PAIRED)
        if action.target is not None or (strict and action.payment.kind not in plain):
            return None  # the game would ask where to put the card, or for a payment not seen yet
        if action != min(ways, key=lambda a: plain.index(a.payment.kind) if a.payment.kind in plain else len(plain)):
            return None
        hand = table.players[human]["hand"]
        if action.source is CardSource.MEADOW:
            first = live.meadow.index(action.card_id)  # a first guess: see A59
            slots = [first] + [s for s in range(screen.MEADOW_SIZE) if s != first]
            return [("tries", [("drag", screen.meadow_card(slot) + screen.DROP) for slot in slots])]
        spot = screen.hand_card(hand.index(action.card_id), len(hand))
        return [("drag", spot + screen.DROP)]
    return None


def _meadow_take(option, live: Live, data: GameDataLoader):
    """Summer's "choose up to 2 Meadow cards": a click draws the card, the tick ends the choosing."""
    if option == ("done",):
        return [("tick", None)]
    return [("click", screen.meadow_card(live.meadow.index(option)))]


def _miner_mole(option, live: Live, data: GameDataLoader):
    """"Choose an opponent's Production card to copy": a click on the card in the opponent's city."""
    seat, _card_id = option
    # Where the game draws each card of an opponent's city is not known, so every place is
    # clicked in turn until one is accepted: the card copied is the first Production card
    # on screen, whichever the option names.
    count = len(live.recording.tables[-1].players[seat]["city"])
    return [("seek", [screen.their_city_card(index) for index in range(count)])]


def _miner_mole_forced(live: Live):
    """The engine's options when the game asks although the engine saw one choice and took it."""
    return [(1 - live.recording.human, card_id) for card_id in live.targets]


def _teacher(option, live: Live, data: GameDataLoader):
    """"Teacher: choose the card to discard" (the card the opponent gets): the two drawn cards are
    in the hand, and the one not kept is dragged to the box."""
    hand = list(live.recording.tables[-1].players[live.recording.human]["hand"])
    if len(live.targets) != 2:
        return None
    gone = live.targets[1 - option[1]]
    if gone not in hand:
        return None
    index = len(hand) - 1 - hand[::-1].index(gone)
    return [("drag", screen.hand_card(index, len(hand)) + screen.DISCARD_BOX), ("pause", 0.8),
            ("discarded", None)]


def _teacher_forced(live: Live):
    return [("keep", 0)]


def _my_city_card(option, live: Live, data: GameDataLoader):
    """A prompt that asks for a card of the bot's own city: a click on the card."""
    shown = screen.city_order(live.recording.tables[-1].players[live.recording.human]["city"], data)
    # Where a card sits is a guess (A58): the guessed card first, then every card of the city.
    first = shown.index(option)
    order = [first] + [i for i in range(len(shown)) if i != first]
    return [("click", screen.HOME), ("pause", 2.0),
            ("tries", [("click", screen.my_city_card(i)) for i in order])]


def _first_target(live: Live):
    return list(live.targets[:1])


def _pay_amount(option, live: Live, data: GameDataLoader):
    """"Pay Resources" of the Woodcarver and the Doctor: arrows set the amount, then Confirm; Skip pays nothing."""
    if option == 0:
        return [("pay", "skip")]
    steps = []
    for _ in range(option):
        steps += [("click", screen.PAY_MORE), ("pause", 0.4)]
    return steps + [("pay", "confirm")]


def _monk(option, live: Live, data: GameDataLoader):
    """"Select Opponent" of the Monk. The bot only knows Skip, which gives nothing."""
    return [("pay", "skip")] if option[0] == 0 else None


def _monk_nothing(live: Live):
    return [(0, -1)]


def _pay_nothing(live: Live):
    return [0]


# engine decision -> (the game's prompt for it, how to answer one option on screen, the options
# when the engine is not waiting on the decision)
ANSWERS = {
    "MEADOW_TAKE": ("leaf.season.summer.draw.two", _meadow_take, None),
    "MINER_MOLE": ("leaf.card.base.minermole", _miner_mole, _miner_mole_forced),
    "CHIP_SWEEP": ("leaf.card.base.chipsweep", _my_city_card, _first_target),
    "MONK_GIVE": ("leaf.card.base.monk.selectplayer", _monk, _monk_nothing),
    "TEACHER_KEEP": ("leaf.card.base.teacher.discard", _teacher, _teacher_forced),
    "RUINS_DISCARD": ("leaf.card.base.ruins", _my_city_card, _first_target),
    "WOODCARVER_PAY": ("leaf.card.base.woodcarver", _pay_amount, _pay_nothing),
    "DOCTOR_PAY": ("leaf.card.base.doctor", _pay_amount, _pay_nothing),
}
PROMPT_DECISIONS = {entry[0]: kind for kind, entry in ANSWERS.items()}
PROMPT_DECISIONS["leaf.season.summer.draw.one"] = "MEADOW_TAKE"  # the same choosing with room for one card


def _production_order(live: Live, data: GameDataLoader):
    """"Choose a Production card to activate": the order is the player's, and the bot takes the
    first card offered."""
    if not live.targets:
        return None
    shown = screen.city_order(live.recording.tables[-1].players[live.recording.human]["city"], data)
    # A city can hold several copies and only one of them may be offered: every copy is tried.
    copies = [i for i, card_id in enumerate(shown) if card_id == live.targets[0]]
    return [("click", screen.HOME), ("pause", 1.0),
            ("tries", [("click", screen.my_city_card(i)) for i in copies])]


# prompts the engine has no decision for: the game's prompt -> how to answer it
ORDER_PROMPTS = {"prompt.select.production": _production_order}


def hint(action: Action) -> str:
    """Hint text naming what one of the bot's own moves touches, for `read_live`."""
    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, (tuple, list)):
            for item in value:
                yield from strings(item)
    if isinstance(action, PrepareForSeason):
        return "PrepareForSeason"
    if isinstance(action, Pass):
        return "EndGame"
    if isinstance(action, PlaceWorker):
        place = parse_card_place(action.location_id)
        return EXACT + (place[1] if place else action.location_id)
    if isinstance(action, PlayCard):
        return EXACT + action.card_id
    if isinstance(action, ClaimEvent):
        return EXACT + action.event_id
    return ",".join(EXACT + s for s in strings(getattr(action, "option", ())))


def novelty(action: Action, state: GameState, data: GameDataLoader) -> str:
    """What kind of move this is for the explore mode: the prompt it leads to, or the kind of
    place or card it uses. A kind is explored once a move of it went through on screen."""
    after = apply_action(state, action, data)
    if after.pending and after.pending[0].player == acting_player(state):
        return "prompt:" + after.pending[0].kind
    if isinstance(action, ClaimEvent):
        return "event:" + ("basic" if action.event_id in screen.BASIC_EVENTS else action.event_id)
    if isinstance(action, PlaceWorker):
        card = parse_card_place(action.location_id)
        return "visit:" + card[1] if card else "place:" + action.location_id.split("_")[0]
    if isinstance(action, PlayCard):
        return "play:" + action.payment.kind.value
    return "turn:" + type(action).__name__


def pick(*spots) -> list:
    """Select cards on the board and confirm the selection with the tick, if the game shows one."""
    steps = []
    for spot in spots:
        steps += [("click", spot), ("pause", 0.8)]
    return steps + [("tick", None)]


class DesktopBot:
    def __init__(self, data: GameDataLoader, folder: Path, style: str, session: Session, seed: int = 0):
        self.watch = Watch(folder)
        self.data, self.folder, self.session = data, folder, session
        self.bot = make_bot(style, data, seed)
        self.cache: dict = {}
        self.memo: dict = {}
        self.explored: set[str] | None = None  # kinds of move made so far, when exploring
        self.refused: set = set()  # (save count, action) the game did not accept
        self.strayed = False  # the last input took another Meadow card than the one chosen
        self.expected: GameState | None = None  # the engine state after the bot's last move
        self.own: dict[int, str] = {}  # save index -> what the bot's input that made it touched

    def saves(self) -> int:
        return len(list(self.folder.glob("save-*.json")))

    def settled(self) -> Live:
        """The game as of its newest save, once no newer save has come for QUIET seconds."""
        deadline, count, since = time.time() + ANSWER_TIMEOUT * 3, -1, time.time()
        while time.time() < deadline:
            if not game_running():
                raise BotStop("the game is over: its save is gone")
            now = self.saves()
            if now != count:
                count, since = now, time.time()
            elif time.time() - since >= QUIET:
                live = read_live(self.folder, self.data, self.cache, self.own)
                if live.prompt is not None:
                    return live
            time.sleep(0.2)
        raise BotStop("the game did not ask for anything in time")

    def wait_for_save(self, count: int) -> bool:
        deadline = time.time() + INPUT_WAIT
        while time.time() < deadline:
            if self.saves() > count:
                return True
            time.sleep(0.2)
        return False

    def perform(self, steps: list, count: int, expect_save: bool = True) -> None:
        """Make the input and wait for the save it causes. The game ignores input while it is
        still animating, so an input that causes no save is made again."""
        for attempt in range(ATTEMPTS):
            if self.session.is_green(*screen.NOTICE_BUTTON):  # a notice covers the board until confirmed
                self.session.click(*screen.NOTICE_CONFIRM)
                time.sleep(1.5)
            for kind, where in steps:
                if kind == "drag":
                    self.session.drag(*where)
                elif kind == "click":
                    self.session.click(*where)
                elif kind == "pause":
                    time.sleep(where)
                elif kind == "tick":
                    self.tick()
                elif kind == "discarded":  # Confirm of "Discard Cards", which may also show Cancel
                    red, green, blue = self.session.colour(*screen.DISCARD_CANCEL)
                    two = (red > green + 50 and red > blue + 50) or blue > red + 50  # a red Cancel or a blue Skip on the left
                    skip = self.session.colour(*screen.PAY_SKIP_OF_THREE)  # a blue Skip sits in the middle of three
                    three = skip[2] > skip[0] + 50
                    self.session.click(*(screen.PAY_CONFIRM_OF_THREE if three else
                                         screen.DISCARD_CONFIRM_OF_TWO if two else screen.DISCARD_CONFIRM))
                elif kind == "tries":  # the first of several ways; the others follow below
                    self.way(where[0])
                elif kind == "marks":  # click the game's own markers, one a round, until a save comes
                    for turn in range(where):
                        spots = desktop_marks.find(self.session.shot("marks"))
                        if not spots:
                            break
                        self.session.click(*spots[turn % len(spots)])
                        if self.wait_for_save(count):
                            break
                elif kind == "seek":
                    for spot in where:
                        self.session.click(*spot)
                        if self.wait_for_save(count):
                            break
                elif kind == "pay":  # Skip or Confirm of "Pay Resources", which may also show Cancel
                    red, green, blue = self.session.colour(*screen.PAY_CANCEL)
                    three = red > green + 50 and red > blue + 50
                    spots = {"skip": (screen.PAY_SKIP, screen.PAY_SKIP_OF_THREE),
                             "confirm": (screen.PAY_CONFIRM, screen.PAY_CONFIRM_OF_THREE)}
                    self.session.click(*spots[where][three])
                elif kind == "prepare":
                    self.press_stone(where)
            time.sleep(1.0)
            red, green, blue = self.session.colour(*screen.WARNING_NO)
            if self.session.is_green(*screen.WARNING_BUTTON) and red > green + 50 and red > blue + 50:
                self.session.click(*screen.WARNING_YES)  # "Are you sure you want to skip ...?"
            if not expect_save or self.wait_for_save(count):  # the game writes no save after a pass
                return
            logger.info("no save after the input (attempt %d of %d)", attempt + 1, ATTEMPTS)
        # A step with several ways (a Meadow slot or an event spot that is only a guess): the other
        # ways are tried in turn, and the card or event taken may then be another one.
        for kind, where in steps:
            if kind == "tries":
                for number, way in enumerate(where[1:], 1):
                    self.way(way)
                    if self.wait_for_save(count):
                        logger.info("way %d of %d was accepted, not the first", number + 1, len(where))
                        self.strayed = True
                        return
        raise BotStop("no new save after the last input; the input did nothing, or the recorder is not running")

    def tick(self) -> None:
        """Click the tick if it shows within a moment. The undo arrow takes its place when there
        is nothing to confirm, and a click on that takes the last input back."""
        self.session.move(*screen.REST)  # a card under the mouse shows enlarged, over the tick
        time.sleep(0.4)
        deadline = time.monotonic() + TICK_WAIT
        while time.monotonic() < deadline:
            if sum(self.session.colour(*screen.TICK_MARK)) > BRIGHT:
                self.session.click(*screen.TICK)
                return
            time.sleep(0.3)

    def way(self, way: tuple) -> None:
        for kind, where in (way if isinstance(way, list) else [way]):
            if kind == "pause":
                time.sleep(where)
            elif kind == "tick":
                self.tick()
            else:
                (self.session.drag if kind == "drag" else self.session.click)(*where)

    def generic(self, live: Live) -> None:
        """Answer a prompt the bot has no rule for, from the way the game says it is answered
        (`Live.ask`). Which target is taken is not a choice of the bot: the tracker reads it
        from the next save."""
        table, human = live.recording.tables[-1], live.recording.human
        count, kind = len(live.recording.tables), live.ask.get("kind", "")
        hand = list(table.players[human]["hand"])
        home = [("click", screen.HOME), ("pause", 2.0)]
        if kind == "SelectCardInMeadow":
            first = [live.meadow.index(c) for c in live.targets if c in live.meadow]
            slots = first + [s for s in range(screen.MEADOW_SIZE) if s not in first]
            size = max(live.ask.get("number", 1), 1)  # how many cards the prompt takes
            groups = [slots[i:i + size] for i in range(0, len(slots) - size + 1, size)]
            steps = home + [("tries", [pick(*(screen.meadow_card(s) for s in group)) for group in groups])]
        elif kind == "SelectCardInCity":
            shown = screen.city_order(table.players[human]["city"], self.data)
            first = [shown.index(c) for c in live.targets if c in shown]
            spots = first + [i for i in range(len(shown)) if i not in first]
            steps = home + [("tries", [pick(screen.my_city_card(i)) for i in spots])]
        elif kind == "SelectCardInHand":
            spots = sorted({len(hand) - 1 - hand[::-1].index(c) for c in live.targets if c in hand}, reverse=True)
            ways = [pick(screen.hand_card(i, len(hand))) for i in spots]
            if live.ask.get("minimum", 0) <= 0:
                ways.append([("tick", None)])  # the choice is optional: the tick alone declines it
            if not ways:
                raise BotStop(f"{live.prompt[0]}: no card of the hand to pick")
            steps = [("tries", ways)]
        elif kind == "DiscountResources":
            # "Choose the resources to pay" opens at the full cost, and Confirm works only when
            # the amounts add up to the cost less the discount: one resource is taken off at a
            # time, each kind in turn, with Confirm tried after each.
            confirm = [("pause", 0.4), ("click", screen.RESOURCE_CONFIRM)]
            steps = [("tries", [confirm] + [[("click", spot)] + confirm for spot in screen.RESOURCE_LESS * 4])]
        elif kind in ("CopyLocation", "SelectDeployedWorker"):  # a worker or a place to pick, each under a marker
            steps = [("click", screen.HOME), ("pause", 1.5), ("marks", MARK_ROUNDS)]
        elif kind == "ExchangeResources" and live.ask.get("minimum", 0) <= 0:
            steps = [("pay", "skip")]  # the Peddler's trade is optional: Skip
        elif kind == "AddResourceTokens":  # the Storehouse: one of four piles, picked by its icon
            confirm = [("pause", 0.6), ("click", screen.RESOURCE_CONFIRM)]
            steps = [("tries", [[("click", spot)] + confirm for spot in screen.RESOURCE_ICONS])]
        elif kind == "SelectCard":  # cards laid out in a dialog: take the first, or skip
            # The cards and buttons are centred by their number: each layout seen is tried.
            takes = [screen.SELECT_FIRST] + list(screen.SELECT_OF_THREE)
            steps = [("tries", [[("click", spot), ("pause", 0.6), ("click", screen.SELECT_CONFIRM)] for spot in takes]
                              + [[("click", screen.SELECT_SKIP)], [("click", screen.SELECT_SKIP_ALONE)]])]
        elif kind == "SelectOpponent":
            steps = [("click", screen.OPPONENT), ("pause", 0.6), ("click", screen.RESOURCE_CONFIRM)]
        elif kind == "EntityListTargetInformation":  # a card of the hand or the Meadow (the Queen)
            spots = sorted({len(hand) - 1 - hand[::-1].index(c) for c in live.targets if c in hand}, reverse=True)
            # The card is played as on a turn: dragged onto the board.
            ways = [("drag", screen.hand_card(i, len(hand)) + screen.DROP) for i in spots]
            ways += [("drag", screen.meadow_card(s) + screen.DROP) for s in range(screen.MEADOW_SIZE)]
            steps = [("click", screen.HOME), ("pause", 1.0), ("tries", ways)]
        elif kind == "SelectCostModifier":  # which card pays part of the cost: the first one offered
            # Two buttons or three, and the card is chosen already or not: each case is tried.
            first = [("click", screen.MODIFIER_FIRST), ("pause", 0.6)]
            ends = [[("click", screen.MODIFIER_CONFIRM_OF_THREE)], [("click", screen.SELECT_CONFIRM)]]
            steps = [("tries", ends + [first + end for end in ends])]
        elif kind == "DiscardCard":
            minimum, number = live.ask.get("minimum", 0), live.ask.get("number", 0)
            wanted = minimum if minimum > 0 else min(number, 2) if number > 0 else 1
            # The hand keeps its layout while cards leave it, so every drag uses the first positions.
            steps, taken = [], set()
            for card_id in list(live.targets)[::-1][:wanted]:
                free = [i for i, c in enumerate(hand) if c == card_id and i not in taken]
                if free:
                    taken.add(free[-1])
                    steps += [("drag", screen.hand_card(free[-1], len(hand)) + screen.DISCARD_BOX), ("pause", 1.0)]
            steps += [("discarded", None)]
        elif live.prompt[0].startswith(RESOURCES):
            held = table.players[human]["resources"]
            least = min(range(len(held)), key=lambda i: held[i])  # take what the bot holds least of
            steps = []
            for _ in range(max(live.ask.get("number", 1), 1)):
                steps += [("click", screen.RESOURCE_MORE[least]), ("pause", 0.4)]
            steps += [("click", screen.RESOURCE_CONFIRM)]
            if live.prompt[0].endswith(".singular"):  # one resource: its picture is clicked, no arrows
                # Four kinds are offered or three, and the row is centred: each picture is tried.
                spots = [screen.RESOURCE_ICONS[least]] + list(screen.RESOURCE_ICONS_OF_THREE) + list(screen.RESOURCE_ICONS)
                steps = [("tries", [[("click", spot), ("pause", 0.6), ("click", screen.SINGLE_CONFIRM)]
                                    for spot in spots])]
        elif kind == "SelectOpponentsAndResources" and live.ask.get("minimum", 0) <= 0:
            steps = [("click", screen.GIVE_SKIP)]  # giving is optional: nothing is given
        elif kind == "ReplaceResources":  # the Judge: Confirm works once a resource the bot holds is picked
            confirm = [("pause", 0.6), ("click", screen.RESOURCE_CONFIRM)]
            steps = [("tries", [confirm] + [[("click", screen.REPLACE_WITH), ("pause", 0.8), ("click", row)] + confirm
                                            for row in screen.REPLACE_ROWS])]
        elif kind == "PaidResources":  # resources to give away (Monastery): what the bot holds most of
            left = list(table.players[human]["resources"])
            steps = []
            for _ in range(max(live.ask.get("number", 1), 1)):
                most = max(range(len(left)), key=lambda i: left[i])
                left[most] -= 1
                steps += [("click", screen.RESOURCE_MORE[most]), ("pause", 0.4)]
            steps += [("click", screen.RESOURCE_CONFIRM)]
        else:
            raise BotStop(f"the game shows a prompt the bot does not know: {live.prompt[0]} ({live.ask})")
        logger.info("save %d: %s answered as %s", count - 1, live.prompt[0], kind)
        self.watch.did(count - 1, f"answered as {kind}")
        self.expected, self.own[count] = None, ANYTHING
        self.perform(steps, count)
        self.strayed = False

    def stone(self, where) -> tuple[int, int, int]:
        """The colour of the Prepare for Season / Pass button, read with the mouse off it."""
        self.session.move(*screen.REST)
        time.sleep(0.5)
        return self.session.colour(*where)

    def press_stone(self, where) -> None:
        """Click Prepare for Season / Pass, answer its warning, and click again while the button
        still looks the same: the game ignores a click during an animation and writes no save
        after a pass, so the button is the only sign."""
        before = self.stone(where)
        for attempt in range(ATTEMPTS):
            self.session.click(*where)
            deadline = time.monotonic() + WARNING_WAIT
            while time.monotonic() < deadline:
                time.sleep(0.5)
                if self.session.is_green(*screen.WARNING_BUTTON):  # the "cards you can play" warning
                    self.session.click(*screen.WARNING_YES)
                    break
            time.sleep(2.0)
            after = self.stone(where)
            if sum(abs(a - b) for a, b in zip(before, after)) > STONE_CHANGE:
                return
            logger.info("the button looks unchanged after the click (attempt %d of %d)", attempt + 1, ATTEMPTS)

    def choose(self, live: Live) -> Action | None:
        """Pick and make one move: a turn's first action, or the answer to a follow-up prompt."""
        recording, key = live.recording, live.prompt[0]
        human, count = recording.human, len(recording.tables)
        if key.startswith(TURN_PROMPT):
            state = track(self.data, recording, self.memo)
            if state.game_over or acting_player(state) != human:
                raise BotStop("the game asks this seat for a move but the engine does not expect one")
            if state.pending:
                raise BotStop(f"the game asks for a turn but the engine is deciding {state.pending[0].kind}")
            actions = [a for a in legal_actions(state, self.data) if (count, a) not in self.refused]
            known = [(a, [("pause", 1.5), ("click", screen.HOME), ("pause", 2.0)] + g) for a in actions
                     if (g := turn_gesture(a, state, live, self.data))]
            if not known:  # every move leads to a prompt the bot does not know: make one all the same
                known = [(a, [("pause", 1.5), ("click", screen.HOME), ("pause", 2.0)] + g) for a in actions
                         if (g := turn_gesture(a, state, live, self.data, strict=False))]
        else:
            # A save at a follow-up prompt may fall in the middle of an action, so the state is
            # the one the bot's own last move leads to, not one rebuilt from the saves.
            kind = PROMPT_DECISIONS[key]
            _prompt, answer, forced = ANSWERS[kind]
            state = self.expected
            if state and state.pending and state.pending[0].kind == kind and state.pending[0].player == human:
                actions = legal_actions(state, self.data)
                known = [(a, g) for a in actions if (g := answer(a.option, live, self.data))]
            elif forced and forced(live):
                option = forced(live)[0]
                logger.info("save %d: %s %s (the engine had one choice)", count - 1, kind, option)
                self.perform(answer(option, live, self.data), count)
                return None
            else:
                raise BotStop(f"the game shows {key} but the engine is not deciding {kind}")
        if not known and key.startswith(TURN_PROMPT) and live.recording.tables[-1].players[human]["reserve"]:
            # The engine's copy of the game has drifted from the desktop game, which still shows
            # a worker to place: one is dragged to each basic place in turn, and the next save
            # sets the engine's state again.
            logger.warning("save %d: no known move (legal: %s); placing a worker anywhere", count - 1, actions)
            spots = [spot for name, spot in screen.PLACES.items() if name.startswith("BASIC_")]
            self.expected = None
            self.own[count] = ANYTHING
            self.watch.did(count - 1, "a worker on any basic place")
            self.perform([("pause", 1.5), ("click", screen.HOME), ("pause", 2.0),
                          ("tries", [("drag", screen.WORKER + spot) for spot in spots])], count)
            return None
        if not known:
            raise BotStop(f"no legal move the bot can make on screen; legal moves: {actions}")
        fresh = None
        if self.explored is not None and key.startswith(TURN_PROMPT):
            wide = [(a, [("pause", 1.5), ("click", screen.HOME), ("pause", 2.0)] + g) for a in actions
                    if (g := turn_gesture(a, state, live, self.data, strict=False))]
            new = [(a, g) for a, g in wide if not isinstance(a, Pass)
                   and novelty(a, state, self.data) not in self.explored]
            if new:
                known = new
                fresh = True
        action = self.bot.act(observe(state, human), [a for a, _ in known])
        if fresh:
            fresh = novelty(action, state, self.data)
            logger.info("exploring %s", fresh)
        steps = next(g for a, g in known if a == action)
        logger.info("save %d: %s (%d of %d legal moves are known)", count - 1, action, len(known), len(actions))
        self.watch.did(count - 1, str(action))
        sought = any(kind == "seek" for kind, _where in steps)  # the card taken may not be the one chosen
        self.expected = None if sought else apply_action(state, action, self.data)
        self.own[count] = ANYTHING if sought else hint(action)
        try:
            self.perform(steps, count, expect_save=not isinstance(action, Pass))
        except BotStop:
            if not key.startswith(TURN_PROMPT) or self.saves() != count:
                raise
            # The game refused the move (the engine allows some moves the game does not, such as a
            # place that draws cards with a full hand): another move is chosen.
            logger.info("the game refused %s; choosing another move", action)
            self.refused.add((count, action))
            self.expected = None
            return self.choose(live)
        if self.strayed:
            self.strayed, self.expected, self.own[count] = False, None, ANYTHING
        elif fresh:
            self.explored.add(fresh)
            EXPLORED.write_text(json.dumps(sorted(self.explored)), encoding="utf-8")
        return action

    def run(self, moves: int) -> bool:
        """Play until the bot passes or `moves` of its own moves are made. True when it passed."""
        made = 0
        while made < moves:
            live = self.settled()
            key = live.prompt[0]
            self.watch.note(len(live.recording.tables) - 1, key, live.recording.tables[-1])
            if key in CONFIRMS or key.endswith(NOTHING):
                self.perform([("tick", None)], len(live.recording.tables))
            elif key in ORDER_PROMPTS:
                steps = ORDER_PROMPTS[key](live, self.data)
                if steps is None:
                    raise BotStop(f"the game shows {key} with nothing the bot can pick")
                logger.info("save %d: %s %s", len(live.recording.tables) - 1, key, live.targets[:1])
                self.perform(steps, len(live.recording.tables))
            elif key == OCCUPY:  # reached only when a drag took another Meadow card than the one chosen
                count = len(live.recording.tables)
                logger.info("save %d: %s, occupying", count - 1, key)
                self.expected, self.own[count] = None, ANYTHING
                # Confirm sits in a row of three buttons (with Skip) or of two, and a Construction
                # is chosen already only when one is offered: each case is tried.
                ends = [[("click", screen.PAY_CONFIRM_OF_THREE)], [("click", screen.RESOURCE_CONFIRM)]]
                ways = ends + [[("click", spot), ("pause", 0.6)] + end
                               for spot in screen.OCCUPY_FIRST for end in ends]
                self.perform([("tries", ways + [[("click", screen.PAY_SKIP_OF_THREE)]])], count)
            elif key.startswith(TURN_PROMPT) or key in PROMPT_DECISIONS:
                if isinstance(self.choose(live), Pass):
                    return True
                made += 1
            else:
                self.generic(live)
        return False


def game_running() -> bool:
    return any((GAME_DIR / "savedgames").glob("*.json"))


def wait_until(condition, seconds: float, what: str) -> None:
    deadline = time.time() + seconds
    while not condition():
        if time.time() > deadline:
            raise BotStop(f"timed out waiting for {what}")
        time.sleep(0.5)


def start_game(session: Session, recordings: Path) -> Path:
    """From the Local Play screen, start a solo game with the settings of the last one and return
    the recorder's folder for it."""
    before = {p for p in recordings.glob("*-*") if p.is_dir()}
    session.click(*screen.SOLO_PLAY)
    time.sleep(3.0)
    session.click(*screen.CREATE_GAME)
    wait_until(lambda: {p for p in recordings.glob("*-*") if p.is_dir() and any(p.glob("save-*.json"))} - before,
               START_TIMEOUT, "the recorder to see a new game; is tools.desktop_recorder running?")
    return max((p for p in recordings.glob("*-*") if p.is_dir() and p not in before), key=lambda p: p.stat().st_mtime)


def finish_game(session: Session, folder: Path) -> None:
    """After the bot's pass: wait for the opponent to finish, keep the game's log, leave the result panel."""
    wait_until(lambda: not game_running(), END_TIMEOUT, "the game to end after the bot passed")
    wait_until(lambda: session.is_green(*screen.RESULT_BUTTON), 60.0, "the result panel")
    session.shot(f"result-{folder.name.rsplit('-', 1)[-1]}")  # the recorder names a folder id-createdAt
    time.sleep(LOG_LAG)  # the game writes its log late
    log = GAME_DIR / LOG_FILE
    if log.exists():
        shutil.copyfile(log, folder / LOG_FILE)
    session.click(*screen.RESULT_CONTINUE)
    time.sleep(6.0)


def newest_folder(root: Path) -> Path:
    folders = [p for p in root.glob("*-*") if p.is_dir() and any(p.glob("save-*.json"))]
    if not folders:
        raise BotStop(f"no recording under {root}; start tools.desktop_recorder before the game")
    return max(folders, key=lambda p: p.stat().st_mtime)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bot", default="engine", choices=sorted(STYLES))
    parser.add_argument("--moves", type=int, default=10_000, help="stop after this many of the bot's own moves")
    parser.add_argument("--games", type=int, default=0,
                        help="play this many games, starting each from the Local Play screen; 0 plays the open game only")
    parser.add_argument("--warn", type=float, default=5.0, help="seconds the banner counts down before the first input")
    parser.add_argument("--recordings", type=Path, default=Path("output/desktop"))
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--explore", action="store_true",
                        help="prefer kinds of move not made yet, to find the prompts the bot does not know")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    data = GameDataLoader()
    try:
        with Session("Everdell bot", options.warn) as session:
            try:
                for number in range(max(options.games, 1)):
                    open_game = game_running()  # a game left open is played on before a new one starts
                    folder = newest_folder(options.recordings) if open_game else start_game(session, options.recordings)
                    logger.info("game %d: %s", number + 1, folder.name)
                    bot = DesktopBot(data, folder, options.bot, session, options.seed + number)
                    if options.explore:
                        bot.explored = set(json.loads(EXPLORED.read_text(encoding="utf-8"))) if EXPLORED.exists() else set()
                    if not bot.run(options.moves):
                        break
                    finish_game(session, folder)
                    logger.info("game %d is over", number + 1)
            finally:
                logger.info("capture %s", session.shot("bot-last"))
    except (BotStop, Stuck, DriverError, DesktopImportError) as stop:
        logger.info("stopped: %s", stop)


if __name__ == "__main__":
    main()
