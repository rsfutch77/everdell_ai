"""Import one web game from its seat logs into data/games/web_games.jsonl.

Example: python -m tools.import_web_game game1-seatA.json game1-seatB.json --id web-game1 \
    --player "Seat A:human:experienced" --player "Seat B:human:experienced"
The seat logs are the files saved by __everdellDownload(), one per seat, in seat order."""
import argparse
import logging
from pathlib import Path

from src.game.data_loader import GameDataLoader
from src.game.record import PlayerLabel, load_records, save_records
from src.game.replay import replay
from src.game.webimport import import_game

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seat_logs", nargs="+", type=Path)
    parser.add_argument("--id", required=True, help="record id")
    parser.add_argument("--player", action="append", required=True, help="name:kind:strength, in seat order")
    parser.add_argument("--out", type=Path, default=Path("data/games/web_games.jsonl"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    labels = tuple(PlayerLabel(*(p.split(":") + ["", ""])[:3]) for p in args.player)
    data = GameDataLoader()
    record = import_game(data, args.seat_logs, args.id, labels)
    report = replay(record, data)
    if not report.ok:
        raise SystemExit(f"imported record does not replay: {report.divergence}")
    kept = [r for r in (load_records(args.out) if args.out.exists() else []) if r.record_id != args.id]
    save_records(args.out, kept + [record])
    logger.info("saved %s: %d steps%s", args.id, len(record.steps), f" ({record.notes})" if record.notes else "")


if __name__ == "__main__":
    main()
