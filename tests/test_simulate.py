import pytest

from src.game.data_loader import GameDataLoader
from src.game.scoring import final_score
from src.game.simulate import random_playout, run_many


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


@pytest.mark.parametrize("seed", range(40))
def test_random_game_ends_with_everyone_passed(data, seed):
    state, steps = random_playout(data, seed)
    assert state.game_over and state.pending == () and steps > 0
    assert all(p.passed for p in state.players)
    assert all(final_score(state, p, data) >= -10 for p in range(2))


def test_playout_is_deterministic_in_seed(data):
    a, steps_a = random_playout(data, 7)
    b, steps_b = random_playout(data, 7)
    assert a == b and steps_a == steps_b


def test_run_many_summary(data):
    summary = run_many(data, range(5))
    assert summary["games"] == 5 and sum(summary["wins_by_seat"]) >= 5
