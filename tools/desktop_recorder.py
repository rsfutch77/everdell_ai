"""Record a game played in the desktop Everdell by copying its save file every time it changes.

The game rewrites one JSON save per offline game in its data folder, and keeps a log of every
choice. This tool polls that folder and stores each new version of the save, numbered in order,
with a copy of the log, under output/desktop/<game id>-<created time>/.

Example: python -m tools.desktop_recorder
Stop it with Ctrl+C, or leave it running across games."""
import argparse
import hashlib
import json
import logging
import shutil
import time
from pathlib import Path

logger = logging.getLogger(__name__)

GAME_DIR = Path.home() / "AppData/LocalLow/Dire Wolf Digital/Everdell"
META_FILE = "_GameMetaData"
LOG_FILE = "output_log_fresh.txt"
POLL_SECONDS = 0.25


def read_save(path: Path) -> tuple[bytes, dict] | None:
    """The file's bytes and parsed content, or None while the game is still writing it."""
    try:
        raw = path.read_bytes()
        return raw, json.loads(raw)
    except (OSError, ValueError):
        return None


def record(game_dir: Path, out_dir: Path, poll: float, once: bool = False) -> int:
    """Copy every new version of every save. Returns how many snapshots were written."""
    saves, seen, counts, written = game_dir / "savedgames", {}, {}, 0
    while True:
        for path in sorted(saves.glob("*.json")):
            loaded = read_save(path)
            if loaded is None:
                continue
            raw, save = loaded
            digest = hashlib.sha1(raw).hexdigest()
            if seen.get(path.name) == digest:
                continue
            seen[path.name] = digest
            folder = out_dir / f"{save.get('gameID', path.stem)}-{save.get('createdAt', 0)}"
            folder.mkdir(parents=True, exist_ok=True)
            index = counts.get(folder, len(list(folder.glob("save-*.json"))))
            (folder / f"save-{index:05d}.json").write_bytes(raw)
            counts[folder] = index + 1
            written += 1
            log = game_dir / LOG_FILE
            if log.exists():
                shutil.copyfile(log, folder / LOG_FILE)
            logger.info("snapshot %d of %s (turn %s)", index, folder.name, save.get("turnNumber"))
        if once:
            return written
        time.sleep(poll)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-dir", type=Path, default=GAME_DIR)
    parser.add_argument("--out", type=Path, default=Path("output/desktop"))
    parser.add_argument("--poll", type=float, default=POLL_SECONDS)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, filename=args.out / "recorder.log",
                        format="%(asctime)s %(message)s")
    try:
        record(args.game_dir, args.out, args.poll)
    except KeyboardInterrupt:
        logger.info("stopped")


if __name__ == "__main__":
    main()
