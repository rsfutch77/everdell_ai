"""Random-play simulation: plays whole games with uniformly random legal actions."""
import argparse
import json
import logging
import random
import time
from pathlib import Path

from src.game.actions import Pass
from src.game.board import setup_game
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.scoring import final_score, winners
from src.game.state import GameState

logger = logging.getLogger(__name__)

MAX_STEPS = 5000
PASS_WEIGHT = 0.2


def random_playout(data: GameDataLoader, seed: int, num_players: int = 2) -> tuple[GameState, int]:
    """Play one game to the end. Returns the final state and the number of actions taken."""
    rng = random.Random(seed)
    state = setup_game(data, num_players=num_players, seed=seed)
    steps = 0
    while not state.game_over:
        if steps >= MAX_STEPS:
            raise RuntimeError(f"game with seed {seed} did not finish in {MAX_STEPS} actions")
        actions = legal_actions(state, data)
        weights = [PASS_WEIGHT if isinstance(a, Pass) else 1.0 for a in actions]
        state = apply_action(state, rng.choices(actions, weights)[0], data)
        steps += 1
    return state, steps


def run_many(data: GameDataLoader, seeds: range, num_players: int = 2) -> dict:
    """Play every seed; summarise lengths, scores and wins by seat."""
    lengths, scores, wins = [], [], [0] * num_players
    for seed in seeds:
        state, steps = random_playout(data, seed, num_players)
        lengths.append(steps)
        scores.extend(final_score(state, p, data) for p in range(num_players))
        for p in winners(state, data):
            wins[p] += 1
    return {
        "games": len(lengths),
        "mean_actions": sum(lengths) / len(lengths),
        "max_actions": max(lengths),
        "mean_score": sum(scores) / len(scores),
        "max_score": max(scores),
        "min_score": min(scores),
        "wins_by_seat": wins,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--games", type=int, default=5000)
    parser.add_argument("--start-seed", type=int, default=0)
    parser.add_argument("--players", type=int, default=2)
    parser.add_argument("--out", type=Path, default=Path("output/random_simulation.json"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    data = GameDataLoader()
    started = time.time()
    summary = run_many(data, range(args.start_seed, args.start_seed + args.games), args.players)
    summary["seconds"] = round(time.time() - started, 1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2))
    logger.info("wrote %s: %s", args.out, summary)


if __name__ == "__main__":
    main()
