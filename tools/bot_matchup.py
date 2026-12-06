"""Round-robin of the scripted bots and a random player. Writes win rates to output/."""
import argparse
import itertools
import json
import logging
from pathlib import Path

from src.ai.bots import STYLES, ScriptedBot, Style, make_bot
from src.ai.play import play_game
from src.game.data_loader import GameDataLoader

logger = logging.getLogger(__name__)
RANDOM = Style("random", noise=1000.0)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=200, help="per ordered pairing")
    parser.add_argument("--out", type=Path, default=Path("output/bot_matchup.json"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    data = GameDataLoader()
    names = list(STYLES) + ["random"]
    table: dict[str, dict] = {}
    for a, b in itertools.permutations(names, 2):
        wins = scores = 0.0
        for seed in range(args.games):
            bots = [ScriptedBot(RANDOM, data, seed) if n == "random" else make_bot(n, data, seed)
                    for n in (a, b)]
            result = play_game(data, bots, seed)
            wins += (0 in result.winners) / len(result.winners)
            scores += result.scores[0] - result.scores[1]
        table[f"{a} vs {b}"] = {"first_win_rate": wins / args.games, "mean_margin": scores / args.games}
        logger.info("%s: %s", f"{a} vs {b}", table[f"{a} vs {b}"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(table, indent=2))


if __name__ == "__main__":
    main()
