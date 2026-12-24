"""Send input to the desktop Everdell window and capture it.

Examples:
    python -m tools.desktop_driver shot                 # save the window to output/desktop/screens/
    python -m tools.desktop_driver click 0.50 0.62      # click at a fraction of the window's width and height
    python -m tools.desktop_driver drag 0.2 0.9 0.5 0.4 # press, move, release
    python -m tools.desktop_driver key enter            # press a key
Positions are fractions of the game's client area, so they hold at any window size. Only the game
window is captured, and input is sent only while it is the foreground window.

Before any input, an amber banner counts down above the game window (`--warn` seconds, at least 1).
It stays up while the script holds the mouse. A click on it stops the script before its next input,
and so does pushing the mouse into the top-left corner of the screen."""
import argparse
import ctypes
import logging
import time
from ctypes import wintypes
from pathlib import Path

import pyautogui
from PIL import ImageGrab

from tools.takeover_banner import Banner

logger = logging.getLogger(__name__)
WINDOW_TITLE = "Everdell"
WINDOW_CLASS = "UnityWndClass"
SCREENS = Path("output/desktop/screens")
SETTLE = 0.15  # seconds between the steps of one input
user32 = ctypes.windll.user32


class DriverError(Exception):
    """The game window is missing, hidden, or not in front."""


FOCUS_TRIES = 3
TITLE_BAR_Y = 12  # pixels below the window's top edge, inside its title bar


def find_window() -> int:
    handle = user32.FindWindowW(WINDOW_CLASS, WINDOW_TITLE)
    if not handle:
        raise DriverError("the Everdell window was not found; start the game first")
    return handle


def client_box(handle: int) -> tuple[int, int, int, int]:
    """The game's drawing area in screen pixels: left, top, right, bottom."""
    rect = wintypes.RECT()
    user32.GetClientRect(handle, ctypes.byref(rect))
    origin = wintypes.POINT(0, 0)
    user32.ClientToScreen(handle, ctypes.byref(origin))
    if rect.right <= 0 or rect.bottom <= 0:
        raise DriverError("the Everdell window is minimised")
    return origin.x, origin.y, origin.x + rect.right, origin.y + rect.bottom


def focus(handle: int) -> None:
    """Bring the game to the front. Another window may take the front for a moment, so this
    tries for a few seconds; input is refused when another window stays in front."""
    for _ in range(FOCUS_TRIES):
        if user32.GetForegroundWindow() == handle:
            return
        user32.ShowWindow(handle, 9)  # restore
        pyautogui.press("alt")  # Windows lets a process take the foreground after its own key press
        # A toast notification holds the foreground against a plain request; sharing its input
        # queue for the call lets the request through.
        ours = ctypes.windll.kernel32.GetCurrentThreadId()
        theirs = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
        user32.AttachThreadInput(ours, theirs, True)
        user32.BringWindowToTop(handle)
        user32.SetForegroundWindow(handle)
        user32.AttachThreadInput(ours, theirs, False)
        time.sleep(1.0)
    if user32.GetForegroundWindow() != handle:  # a click on the game's own title bar activates it
        box = wintypes.RECT()
        user32.GetWindowRect(handle, ctypes.byref(box))
        pyautogui.click((box.left + box.right) // 2, box.top + TITLE_BAR_Y)
        time.sleep(1.0)
    if user32.GetForegroundWindow() != handle:
        raise DriverError("the Everdell window could not be brought to the front")


def to_screen(handle: int, fx: float, fy: float) -> tuple[int, int]:
    if not (0 <= fx <= 1 and 0 <= fy <= 1):
        raise DriverError(f"position {fx}, {fy} is outside the window")
    left, top, right, bottom = client_box(handle)
    return int(left + fx * (right - left)), int(top + fy * (bottom - top))


def shot(handle: int, name: str = "") -> Path:
    focus(handle)
    SCREENS.mkdir(parents=True, exist_ok=True)
    path = SCREENS / f"{name or time.strftime('%H%M%S')}.png"
    ImageGrab.grab(bbox=client_box(handle), all_screens=True).save(path)
    return path


def pixel(handle: int, fx: float, fy: float) -> tuple[int, int, int]:
    """The colour on screen at a position in the game window."""
    x, y = to_screen(handle, fx, fy)
    return ImageGrab.grab(bbox=(x, y, x + 1, y + 1), all_screens=True).getpixel((0, 0))[:3]


def click(handle: int, fx: float, fy: float) -> None:
    focus(handle)
    x, y = to_screen(handle, fx, fy)
    pyautogui.moveTo(x, y)
    time.sleep(SETTLE)
    pyautogui.mouseDown()
    time.sleep(SETTLE)
    pyautogui.mouseUp()


def drag(handle: int, fx: float, fy: float, tx: float, ty: float) -> None:
    focus(handle)
    pyautogui.moveTo(*to_screen(handle, fx, fy))
    time.sleep(SETTLE)
    pyautogui.mouseDown()
    time.sleep(SETTLE)
    pyautogui.moveTo(*to_screen(handle, tx, ty), duration=0.5)
    time.sleep(SETTLE)
    pyautogui.mouseUp()


def key(handle: int, name: str) -> None:
    focus(handle)
    pyautogui.keyDown(name)
    time.sleep(SETTLE)
    pyautogui.keyUp(name)


class Session:
    """Holds the mouse for a run of inputs: warns first, and refuses further input once stopped."""

    def __init__(self, what: str, warn: float = 2.0):
        self.handle = find_window()
        left, top, right, _ = client_box(self.handle)
        self.banner = Banner(what, warn, ((left + right) // 2, max(0, top - 110)))
        pyautogui.FAILSAFE = True
        if not self.banner.wait():
            self.banner.close()
            raise DriverError("cancelled from the warning banner")

    def _check(self) -> None:
        if self.banner.stopped():
            raise DriverError("stopped from the banner")

    def click(self, fx: float, fy: float) -> None:
        self._check()
        click(self.handle, fx, fy)

    def drag(self, fx: float, fy: float, tx: float, ty: float) -> None:
        self._check()
        drag(self.handle, fx, fy, tx, ty)

    def move(self, fx: float, fy: float) -> None:
        self._check()
        focus(self.handle)
        pyautogui.moveTo(*to_screen(self.handle, fx, fy))

    def key(self, name: str) -> None:
        self._check()
        key(self.handle, name)

    def shot(self, name: str = "") -> Path:
        return shot(self.handle, name)

    def is_green(self, fx: float, fy: float) -> bool:
        """Whether a green button is drawn at the position."""
        red, green, blue = pixel(self.handle, fx, fy)
        return green > red + 30 and green > blue + 30

    def colour(self, fx: float, fy: float) -> tuple[int, int, int]:
        """The colour drawn at the position."""
        return pixel(self.handle, fx, fy)

    def close(self) -> None:
        self.banner.close()

    def __enter__(self) -> "Session":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("shot", "click", "drag", "key", "move"))
    parser.add_argument("args", nargs="*")
    parser.add_argument("--wait", type=float, default=1.0, help="seconds to wait before the closing capture")
    parser.add_argument("--name", default="", help="file name of the capture, without extension")
    parser.add_argument("--warn", type=float, default=2.0, help="seconds the banner counts down before input")
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    if options.command == "shot":
        logger.info("capture %s", shot(find_window(), options.name))
        return
    with Session("Everdell driver", options.warn) as session:
        if options.command == "click":
            session.click(float(options.args[0]), float(options.args[1]))
        elif options.command == "move":
            session.move(float(options.args[0]), float(options.args[1]))
        elif options.command == "drag":
            session.drag(*(float(a) for a in options.args[:4]))
        elif options.command == "key":
            for name in options.args:
                session.key(name)
        time.sleep(options.wait)
        logger.info("capture %s", session.shot(options.name))


if __name__ == "__main__":
    main()
