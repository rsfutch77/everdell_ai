import itertools

import pytest

from src.ai.bots import STYLES, make_bot
from src.ai.play import play_game
from src.game.data_loader import GameDataLoader


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


@pytest.mark.parametrize("pair", list(itertools.permutations(STYLES, 2)))
@pytest.mark.parametrize("seed", range(3))
def test_every_pairing_finishes(data, pair, seed):
    bots = [make_bot(name, data, seed=seed + i) for i, name in enumerate(pair)]
    result = play_game(data, bots, seed)
    assert result.state.game_over and result.state.pending == ()
    assert len(result.winners) >= 1 and result.actions


def test_same_seeds_repeat_the_game(data):
    def run():
        return play_game(data, [make_bot("engine", data, 1), make_bot("events", data, 2)], 5)
    a, b = run(), run()
    assert a.actions == b.actions and a.scores == b.scores


def test_bots_play_differently(data):
    runs = {name: play_game(data, [make_bot(name, data, 1), make_bot("points", data, 2)], 9).actions[:30]
            for name in STYLES}
    assert len({tuple(v) for v in runs.values()}) > 1
