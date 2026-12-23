"""Import one game recorded from the desktop Everdell into data/games/desktop_games.jsonl.

Example: python -m tools.import_desktop_game output/desktop/<game folder> --id desktop-game1 \
    --player "Gale:bot:desktop-ai-2" --player "Squirrel:human:experienced"
The folder is the one tools/desktop_recorder.py wrote: numbered saves and the game's log. The saves
are reduced to data/games/desktop/<id>.json, which is what the import reads, so a game can be
imported again without the folder. Pass that file in place of the folder to do so."""
import argparse
import logging
from pathlib import Path

from src.game.data_loader import GameDataLoader
from src.game.desktop import import_recording
from src.game.desktopsave import load_recording, read_recording, save_recording
from src.game.record import PlayerLabel, load_records, save_records
from src.game.replay import replay

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="a recorder folder, or a reduced recording (.json)")
    parser.add_argument("--id", required=True, help="record id")
    parser.add_argument("--player", action="append", required=True, help="name:kind:strength, in seat order")
    parser.add_argument("--out", type=Path, default=Path("data/games/desktop_games.jsonl"))
    parser.add_argument("--recordings", type=Path, default=Path("data/games/desktop"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    labels = tuple(PlayerLabel(*(p.split(":") + ["", ""])[:3]) for p in args.player)
    data = GameDataLoader()
    if args.source.is_dir():
        recording = read_recording(args.source, data)
        save_recording(args.recordings / f"{args.id}.json", recording)
    else:
        recording = load_recording(args.source)
    records = import_recording(data, recording, args.id, labels)
    for record in records:
        report = replay(record, data)
        if not report.ok:
            raise SystemExit(f"{record.record_id} does not replay: {report.divergence}")
    ours = {args.id} | {f"{args.id}-part{n}" for n in range(1, 100)}
    kept = [r for r in (load_records(args.out) if args.out.exists() else []) if r.record_id not in ours]
    save_records(args.out, kept + records)
    for record in records:
        logger.info("saved %s: %d steps, complete %s, result %s (%s)", record.record_id, len(record.steps),
                    record.complete, record.result, record.notes)


if __name__ == "__main__":
    main()
