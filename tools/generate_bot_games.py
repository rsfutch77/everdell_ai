"""Play scripted bots against each other and save the games as records, then replay them all.

Every ordered pairing of styles (mirrors included) gets the same number of games."""
import argparse
import itertools
import json
import logging
from pathlib import Path

from src.ai.bots import STYLES, make_bot
from src.ai.play import play_game
from src.game.data_loader import GameDataLoader
from src.game.dataset import is_heldout
from src.game.record import PlayerLabel, save_records
from src.game.replay import build_record, replay

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=1000, help="total, split evenly over pairings")
    parser.add_argument("--first-seed", type=int, default=100000)
    parser.add_argument("--out", type=Path, default=Path("data/games/bot_games.jsonl"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    data = GameDataLoader()
    pairings = list(itertools.product(STYLES, repeat=2))
    per_pairing = max(1, args.games // len(pairings))
    records = []
    seed = args.first_seed
    for first, second in pairings:
        for _ in range(per_pairing):
            bots = [make_bot(first, data, seed), make_bot(second, data, seed + 1)]
            result = play_game(data, bots, seed)
            labels = (PlayerLabel(first, "bot", "scripted"), PlayerLabel(second, "bot", "scripted"))
            records.append(build_record(data, f"bot-{first}-{second}-{seed}", "bot", labels, seed, list(result.actions)))
            seed += 1
        logger.info("%s vs %s done (%d games so far)", first, second, len(records))
    failed = [r.record_id for r in records if not replay(r, data).ok]
    save_records(args.out, records)
    held = [r.record_id for r in records if is_heldout(r.record_id)]
    (args.out.parent / "heldout.json").write_text(json.dumps(sorted(held), indent=1))
    logger.info("wrote %d games (%d held out) to %s; %d failed replay", len(records), len(held), args.out, len(failed))
    if failed:
        raise SystemExit(f"replay failed for {failed[:5]}")


if __name__ == "__main__":
    main()
