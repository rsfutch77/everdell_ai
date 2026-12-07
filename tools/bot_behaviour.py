"""What each scripted bot does: score sources, city size, events, action mix. Writes to output/."""
import argparse
import json
import logging
from collections import Counter
from pathlib import Path

from src.ai.bots import STYLES, make_bot
from src.ai.play import play_game
from src.game.actions import ClaimEvent, Choose, PlaceWorker, PlayCard, PrepareForSeason
from src.game.data_loader import GameDataLoader
from src.game.scoring import score_breakdown

logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=100)
    parser.add_argument("--opponent", default="points")
    parser.add_argument("--out", type=Path, default=Path("output/bot_behaviour.json"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    data = GameDataLoader()
    report = {}
    for name in STYLES:
        totals, mix, extra = Counter(), Counter(), Counter()
        for seed in range(args.games):
            result = play_game(data, [make_bot(name, data, seed), make_bot(args.opponent, data, seed + 1)], seed)
            for key, value in score_breakdown(result.state, 0, data).items():
                totals[key] += value
            me = result.state.player(0)
            extra["city_cards"] += len(me.city)
            extra["events"] += len(me.events)
            extra["hand_left"] += len(me.hand)
            extra["resources_left"] += me.resources.total
            for actor, action in result.actions:
                if actor == 0:
                    mix[type(action).__name__] += 1
                    if isinstance(action, PlayCard):
                        mix["cat_" + data.card_by_id[action.card_id].category.value] += 1
        n = args.games
        report[name] = {k: round(v / n, 2) for k, v in {**totals, **extra, **mix}.items()}
        logger.info("%s: %s", name, report[name])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
