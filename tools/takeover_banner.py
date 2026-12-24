"""A banner that warns before a script takes the mouse, and stays up while it holds it.

    python -m tools.takeover_banner --seconds 5 --text "Everdell bot" --hold

The banner is amber, always on top, and never takes focus, so typing elsewhere carries on. It counts
down `--seconds`; with `--hold` it then stays until the caller ends it. A click on it at any time
ends this program with exit code 3, which the caller reads as "stop". Scripts call `Banner`."""
import argparse
import ctypes
import subprocess
import sys
import time
import tkinter

CANCELLED = 3
AMBER = "#F5A623"
MIN_SECONDS = 1.0
NO_ACTIVATE, TOOL_WINDOW, TOPMOST = 0x08000000, 0x00000080, 0x00000008
EX_STYLE = -20


def _show(seconds: float, text: str, hold: bool, top_centre: tuple[int, int] | None) -> int:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    root = tkinter.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=AMBER, cursor="hand2")
    label = tkinter.Label(root, bg=AMBER, fg="black", font=("Segoe UI", 13, "bold"), padx=20, pady=14, justify="left")
    label.pack()
    state = {"cancelled": False}

    def cancel(_event=None):
        state["cancelled"] = True

    root.bind("<Button-1>", cancel)
    label.bind("<Button-1>", cancel)
    root.update_idletasks()
    handle = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
    style = ctypes.windll.user32.GetWindowLongW(handle, EX_STYLE)
    ctypes.windll.user32.SetWindowLongW(handle, EX_STYLE, style | NO_ACTIVATE | TOOL_WINDOW | TOPMOST)

    def place():
        root.update_idletasks()
        if top_centre:
            x, y = top_centre[0] - root.winfo_width() // 2, top_centre[1]
        else:
            x = (root.winfo_screenwidth() - root.winfo_width()) // 2
            y = root.winfo_screenheight() // 6
        root.geometry(f"+{max(0, x)}+{max(0, y)}")

    end = time.time() + max(MIN_SECONDS, seconds)
    while not state["cancelled"]:
        left = end - time.time()
        if left <= 0 and not hold:
            break
        if left > 0:
            label.configure(text=f"{text} takes your mouse in {left:0.1f} s\nClick here to cancel.")
        else:
            label.configure(text=f"{text} has your mouse.\nClick here to stop it.")
        place()
        root.update()
        time.sleep(0.05)
    root.destroy()
    return CANCELLED if state["cancelled"] else 0


class Banner:
    """Runs the banner in its own process, so it stays live while the caller moves the mouse."""

    def __init__(self, text: str, seconds: float, top_centre: tuple[int, int] | None = None):
        command = [sys.executable, "-m", "tools.takeover_banner", "--seconds", str(seconds), "--text", text, "--hold"]
        if top_centre:
            command += ["--at", str(top_centre[0]), str(top_centre[1])]
        self.process = subprocess.Popen(command)
        self.ready = time.time() + max(MIN_SECONDS, seconds)

    def stopped(self) -> bool:
        """True once the banner was clicked (or its process ended for any other reason)."""
        return self.process.poll() is not None

    def wait(self) -> bool:
        """Sit out the countdown. False when it was cancelled."""
        while time.time() < self.ready:
            if self.stopped():
                return False
            time.sleep(0.05)
        return not self.stopped()

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--text", default="Automation")
    parser.add_argument("--hold", action="store_true")
    parser.add_argument("--at", type=int, nargs=2, help="screen x of the banner's centre and y of its top")
    options = parser.parse_args()
    raise SystemExit(_show(options.seconds, options.text, options.hold, tuple(options.at) if options.at else None))


if __name__ == "__main__":
    main()
