"""The desktop bot's decision log and its checks for a stuck game.

Every prompt the bot answers is one line of `bot-decisions.jsonl`: the time, the save, the prompt,
what the bot did, and how long the game took to ask. `Watch.note` raises `Stuck` when the same
prompt comes back with the same table several times in a row, which is what a loop of inputs the
game undoes or ignores looks like. The bot's process ends on `Stuck`, and that is the alert.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

REPEAT_LIMIT = 4  # the same prompt on the same table this many times in a row is a loop
DECISIONS = "bot-decisions.jsonl"


class Stuck(Exception):
    """The game stopped moving forward."""


class Watch:
    def __init__(self, folder: Path):
        self.path = folder.parent / DECISIONS
        self.game = folder.name
        self.last, self.repeats, self.since = None, 0, time.time()

    def note(self, save: int, prompt: str, table: object) -> None:
        """Record that the game asks `prompt` at `save`; raise `Stuck` on a loop."""
        mark = (prompt, repr(table))
        self.repeats = self.repeats + 1 if mark == self.last else 1
        self.last = mark
        self.write({"save": save, "prompt": prompt, "waited": round(time.time() - self.since, 1),
                    "repeat": self.repeats})
        self.since = time.time()
        if self.repeats >= REPEAT_LIMIT:
            self.write({"save": save, "stuck": prompt})
            raise Stuck(f"stuck: the game asked {prompt} {self.repeats} times in a row with nothing changed")

    def did(self, save: int, what: str) -> None:
        """Record what the bot answered at `save`."""
        self.write({"save": save, "did": what})

    def write(self, entry: dict) -> None:
        entry = {"time": time.strftime("%H:%M:%S"), "game": self.game, **entry}
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(entry) + "\n")
