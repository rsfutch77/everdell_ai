import pytest

from src.ai.bots import make_bot
from src.ai.play import play_game
from src.game.data_loader import GameDataLoader
from src.game.dataset import HELDOUT_PERCENT, heldout_records, is_heldout, split_records, training_records
from src.game.record import PlayerLabel, save_records
from src.game.replay import build_record


def test_split_is_stable_and_about_the_right_size():
    ids = [f"game-{i}" for i in range(2000)]
    held = [i for i in ids if is_heldout(i)]
    assert held == [i for i in ids if is_heldout(i)]
    assert abs(len(held) - 2000 * HELDOUT_PERCENT / 100) < 100


def test_training_and_heldout_never_overlap(tmp_path):
    data = GameDataLoader()
    labels = (PlayerLabel("points", "bot"), PlayerLabel("engine", "bot"))
    records = []
    for seed in range(30):
        result = play_game(data, [make_bot("points", data, seed), make_bot("engine", data, seed)], seed)
        records.append(build_record(data, f"t-{seed}", "bot", labels, seed, list(result.actions)))
    path = tmp_path / "g.jsonl"
    save_records(path, records)
    train, held = training_records(path), heldout_records(path)
    assert len(train) + len(held) == 30 and held
    assert not {r.record_id for r in train} & {r.record_id for r in held}
    assert split_records(records) == (train, held)
