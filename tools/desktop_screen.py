"""Where things are on the desktop Everdell board, as fractions of the window's drawing area.

Measured on a 1920 by 1080 window in a 2-player game, with the camera where the "move the camera
to your city" button leaves it. The buttons, the hand and the resource panel are drawn over the
board and do not move with the camera. A place with no entry here has not been measured; `None`
tells the bot it cannot use it yet."""
from src.game.data_loader import GameDataLoader
from src.game.desktopsave import Table

WIDTH, HEIGHT = 1920, 1080


def _at(x: int, y: int) -> tuple[float, float]:
    return x / WIDTH, y / HEIGHT


SOLO_PLAY = _at(780, 594)  # on the Local Play screen
CREATE_GAME = _at(1743, 994)  # on the Solo Play setup screen; it keeps the last game's settings
RESULT_CONTINUE = _at(960, 740)  # on the result panel; it leads to the Local Play screen
RESULT_BUTTON = _at(850, 740)  # a point on that button clear of its lettering
REST = _at(1150, 860)  # empty ground: where the mouse waits while a colour is read
HOME = _at(1783, 1020)  # "move the camera to your city"
WORKER = _at(1760, 830)  # the worker waiting to be placed
PREPARE = _at(1750, 885)  # the sprout shown when no worker is left
TICK = _at(1585, 835)  # "End your turn?", and the end of a choosing
TICK_MARK = _at(1610, 812)  # white on the tick, black on the undo arrow that can sit in its place
UNDO = _at(1495, 835)
WARNING_YES = _at(1105, 577)  # "You have cards you can play. Are you sure..."
WARNING_NO = _at(725, 577)  # a point on the red No button clear of its lettering
WARNING_BUTTON = _at(1010, 577)  # a point on the Yes button clear of its lettering
NOTICE_CONFIRM = _at(960, 628)  # the Confirm button of a notice such as "Received Card"
NOTICE_BUTTON = _at(830, 628)  # a point on that button clear of its lettering
PAY_MORE = _at(1018, 468)  # the right arrow of the "Pay Resources" amount
PAY_SKIP, PAY_CONFIRM = _at(820, 628), _at(1097, 628)
# "Choose Resources": the right arrow under twig, resin, pebble and berry, and Confirm.
RESOURCE_MORE = (_at(737, 468), _at(925, 468), _at(1113, 468), _at(1300, 468))
RESOURCE_CONFIRM = _at(1097, 628)
RESOURCE_ICONS = (_at(678, 372), _at(866, 372), _at(1054, 372), _at(1242, 372))  # twig, resin, pebble, berry
RESOURCE_LESS = (_at(620, 468), _at(806, 468), _at(995, 468), _at(1183, 468))  # the left arrows
# "Select Card" (Postal Pigeon): the first card shown, Skip and Confirm.
SELECT_FIRST, SELECT_SKIP, SELECT_CONFIRM = _at(800, 440), _at(820, 763), _at(1097, 763)
OPPONENT = _at(960, 245)  # "Select Opponent": the only opponent of a two-player game
# "Occupy Construction": the first Construction offered, when three, two or one are (the row is centred)
OCCUPY_FIRST = (_at(545, 370), _at(655, 370), _at(767, 370))
MODIFIER_CONFIRM_OF_THREE = _at(1235, 763)  # "Select Play Ability" with Cancel, Skip and Confirm
GIVE_SKIP = _at(960, 740)  # "Choose an opponent to give resources to": Skip, of Cancel, Skip and Confirm
RESOURCE_ICONS_OF_THREE = (_at(770, 372), _at(958, 372), _at(1145, 372))  # three kinds offered (Courthouse)
# "Select Card" with three cards shown and one Skip button
SELECT_OF_THREE, SELECT_SKIP_ALONE = (_at(637, 440), _at(960, 440), _at(1283, 440)), _at(960, 763)
# "Replace Resources" (Judge): the "with" list and the rows it opens
REPLACE_WITH, REPLACE_ROWS = _at(1230, 400), (_at(1178, 585), _at(1178, 672), _at(1178, 767))
SINGLE_CONFIRM = _at(960, 628)  # "Choose a resource to gain": the only button
MODIFIER_FIRST = _at(960, 440)  # "Select Play Ability": the first card offered (Innkeeper, Crane, ...)
DISCARD_BOX, DISCARD_CONFIRM = _at(400, 390), _at(960, 628)  # "Discard Cards": drag a hand card to the box
DISCARD_CANCEL, DISCARD_CONFIRM_OF_TWO = _at(725, 645), _at(1097, 628)  # "Discard Cards" with a Cancel button
# The same dialog with a Cancel button, shown when the payment belongs to a card just played.
PAY_CANCEL = _at(600, 640)  # a point on Cancel clear of its lettering
PAY_SKIP_OF_THREE, PAY_CONFIRM_OF_THREE = _at(960, 628), _at(1235, 628)
DROP = _at(1100, 790)  # open board where a card is dropped to play it
PLACES = {
    "BASIC_THREE_TWIGS": _at(400, 160), "BASIC_TWO_TWIGS_AND_ONE_CARD": _at(640, 225),
    "BASIC_TWO_RESIN": _at(770, 210), "BASIC_ONE_RESIN_AND_ONE_CARD": _at(958, 213),
    "BASIC_TWO_CARDS_AND_ONE_VP": _at(1130, 218), "BASIC_ONE_STONE": _at(1318, 185),
    "BASIC_ONE_BERRY_AND_ONE_CARD": _at(1428, 130), "BASIC_ONE_BERRY": _at(1520, 200),
    "JOURNEY_TWO": _at(345, 275), "JOURNEY_THREE": _at(280, 410), "JOURNEY_FOUR": _at(265, 525),
    "JOURNEY_FIVE": _at(325, 630), "HAVEN": _at(1645, 650),
}
TREE = _at(1860, 1020)  # "move the camera to the Ever Tree", where the events are
# Event spots in the Ever Tree view. Which special event hangs where is not known: all four are tried.
BASIC_EVENTS = {
    "BASIC_THREE_GOVERNANCE": _at(560, 855), "BASIC_THREE_DESTINATION": _at(345, 925),
    "BASIC_FOUR_PRODUCTION": _at(1258, 872), "BASIC_THREE_TRAVELER": _at(1415, 785),
}
SPECIAL_EVENTS = (_at(965, 360), _at(780, 490), _at(1100, 470), _at(990, 655))
FOREST = (_at(440, 340), _at(590, 480), _at(1480, 310))  # by position in the save's forest list
MEADOW_SIZE = 8
MEADOW_X, MEADOW_Y = (760, 905, 1050, 1200), (330, 515)  # 8 slots, row by row
HAND_RIGHT, HAND_STEP, HAND_SPAN, HAND_Y = 1325, 141, 940, 1000  # measured with 4 to 8 cards
MY_CITY_X, MY_CITY_Y = 487, 715
# The camera moves to the opponent's city by itself for a prompt that asks for one of its cards.
THEIR_CITY_X, THEIR_CITY_Y, CITY_STEP, CITY_ROW = 725, 405, 123, 180
# Dragging the ground up by one city row brings the second row of the bot's city to where the first was.
SCOOT_DOWN = _at(1300, 640) + _at(1300, 640 - CITY_ROW)
MY_CITY_WIDTH, THEIR_CITY_WIDTH = 9, 5  # cards in a row; the opponent's is seen with 6 cards only
CITY_ORDER = ("destination", "production", "governance", "prosperity")  # A54: traveler's place is a guess


def place(table: Table, place_id: str) -> tuple[float, float] | None:
    if place_id in PLACES:
        return PLACES[place_id]
    if place_id in table.forest and table.forest.index(place_id) < len(FOREST):
        return FOREST[table.forest.index(place_id)]
    return None


def meadow_card(index: int) -> tuple[float, float]:
    return _at(MEADOW_X[index % 4], MEADOW_Y[index // 4])


def hand_card(index: int, size: int) -> tuple[float, float]:
    """The hand is drawn right-aligned: the last card stays put and the others step left."""
    step = min(HAND_STEP, HAND_SPAN / max(size - 1, 1))  # a wide hand is squeezed into the same span
    return _at(round(HAND_RIGHT - step * (size - 1 - index)), HAND_Y)


def city_order(city: list[str], data: GameDataLoader) -> list[str]:
    """A city as the game draws it: grouped by card colour, in the order played within a colour."""
    def rank(card_id: str) -> int:
        category = data.card_by_id[card_id].category.value
        return CITY_ORDER.index(category) if category in CITY_ORDER else len(CITY_ORDER)
    return sorted(city, key=rank)


def their_city_card(index: int) -> tuple[float, float]:
    return _at(THEIR_CITY_X + CITY_STEP * (index % THEIR_CITY_WIDTH),
               THEIR_CITY_Y + CITY_ROW * (index // THEIR_CITY_WIDTH))


SECOND_ROW_X, SECOND_ROW_Y, SECOND_ROW_STEP = 465, 895, 128  # the bot's second city row, in the Home view


def my_city_card(index: int) -> tuple[float, float]:
    row, column = divmod(index, MY_CITY_WIDTH)
    if row:  # the second row is drawn nearer the camera: it starts further left with wider steps
        return _at(SECOND_ROW_X + SECOND_ROW_STEP * column, SECOND_ROW_Y)
    return _at(MY_CITY_X + CITY_STEP * column, MY_CITY_Y)


def my_city_paw(index: int) -> tuple[float, float]:
    """The worker spot of a Destination card in the bot's city: the paw print under the card."""
    return _at(MY_CITY_X - 10 + CITY_STEP * (index % MY_CITY_WIDTH), MY_CITY_Y + 100 + CITY_ROW * (index // MY_CITY_WIDTH))
