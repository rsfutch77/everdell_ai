"""Play whole games between bots and report results."""
from dataclasses import dataclass

from src.ai.bots import ScriptedBot
from src.game.actions import Action
from src.game.board import setup_game
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.observation import observe
from src.game.scoring import final_score, winners
from src.game.state import GameState

MAX_STEPS = 5000


@dataclass(frozen=True)
class GameResult:
    seed: int
    state: GameState
    actions: tuple[tuple[int, Action], ...]  # (actor, action) in order
    scores: tuple[int, ...]
    winners: tuple[int, ...]


def play_game(data: GameDataLoader, bots: list[ScriptedBot], seed: int) -> GameResult:
    """One game, seat i played by bots[i]. Each bot receives only its own observation."""
    state = setup_game(data, num_players=len(bots), seed=seed)
    log: list[tuple[int, Action]] = []
    while not state.game_over:
        if len(log) >= MAX_STEPS:
            raise RuntimeError(f"game with seed {seed} did not finish in {MAX_STEPS} actions")
        actions = legal_actions(state, data)
        actor = state.pending[0].player if state.pending else state.current_player
        action = bots[actor].act(observe(state, actor), actions)
        log.append((actor, action))
        state = apply_action(state, action, data)
    scores = tuple(final_score(state, p, data) for p in range(len(bots)))
    return GameResult(seed, state, tuple(log), scores, tuple(winners(state, data)))
