from dataclasses import replace

import pytest

from src.ai.bots import make_bot
from src.ai.play import play_game
from src.game.actions import Choose, PlaceWorker, Pass
from src.game.data_loader import GameDataLoader
from src.game.record import GameRecord, PlayerLabel, Step, decode, encode, load_records, save_records
from src.game.replay import build_record, digest, differences, replay
from tests.helpers import make_state

LABELS = (PlayerLabel("engine", "bot"), PlayerLabel("events", "bot"))


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def bot_record(data, seed: int) -> GameRecord:
    result = play_game(data, [make_bot("engine", data, seed), make_bot("events", data, seed + 1)], seed)
    return build_record(data, f"bot-{seed}", "bot", LABELS, seed, list(result.actions))


@pytest.fixture(scope="module")
def record(data) -> GameRecord:
    return bot_record(data, 3)


class TestCodec:
    @pytest.mark.parametrize("seed", range(10))
    def test_every_action_of_a_game_round_trips(self, data, seed):
        result = play_game(data, [make_bot("traveler", data, seed), make_bot("points", data, 1)], seed)
        for _, action in result.actions:
            assert decode(encode(action)) == action

    def test_choose_with_nested_tuples(self):
        action = Choose(("play", "FARM", None, ("a", 1), "hand"))
        assert decode(encode(action)) == action

    def test_unknown_types_are_rejected(self):
        with pytest.raises(TypeError):
            encode({1, 2})


class TestFiles:
    def test_records_survive_a_file(self, data, record, tmp_path):
        path = tmp_path / "games.jsonl"
        assert save_records(path, [record, bot_record(data, 4)]) == 2
        loaded = load_records(path)
        assert loaded[0] == record and len(loaded) == 2

    def test_unknown_schema_is_refused(self, record):
        raw = record.to_dict() | {"schema": 99}
        with pytest.raises(ValueError):
            GameRecord.from_dict(raw)


class TestReplay:
    @pytest.mark.parametrize("seed", range(20))
    def test_bot_games_replay_exactly(self, data, seed):
        report = replay(bot_record(data, seed), data)
        assert report.ok and report.final_state.game_over

    def test_replay_after_a_file_round_trip(self, data, record, tmp_path):
        save_records(tmp_path / "g.jsonl", [record])
        assert replay(load_records(tmp_path / "g.jsonl")[0], data).ok

    def test_a_record_dealt_elsewhere_starts_from_its_initial_state(self, data, record):
        start = record.start(data)
        other = replace(record, seed=None, initial_state=start.to_json())
        assert replay(other, data).ok

    def test_record_without_a_start_is_an_error(self, data, record):
        with pytest.raises(Exception):
            replay(replace(record, seed=None), data)

    def test_illegal_action_is_reported_at_its_step(self, data, record):
        steps = list(record.steps)
        steps[5] = replace(steps[5], action=PlaceWorker("NOT_A_PLACE"), expected=None)
        report = replay(replace(record, steps=tuple(steps)), data)
        assert report.divergence.step == 5 and report.divergence.kind == "illegal_action"
        assert report.steps_replayed == 5

    def test_wrong_actor_is_reported(self, data, record):
        steps = list(record.steps)
        steps[2] = replace(steps[2], actor=1 - steps[2].actor)
        assert replay(replace(record, steps=tuple(steps)), data).divergence.kind == "wrong_actor"

    def test_state_mismatch_names_the_step(self, data, record):
        steps = list(record.steps)
        steps[7] = replace(steps[7], expected={"digest": "0" * 16})
        report = replay(replace(record, steps=tuple(steps)), data)
        assert report.divergence.kind == "state_mismatch" and report.divergence.step == 7

    def test_partial_expectations_name_the_field(self, data, record):
        first = record.steps[0]
        steps = (replace(first, expected={"players": [{"tokens": 99}, {}]}),) + record.steps[1:]
        report = replay(replace(record, steps=steps), data)
        assert report.divergence.detail == "after step: players[0].tokens"

    def test_wrong_result_is_reported(self, data, record):
        bad = replace(record, result={"scores": [0, 0]})
        assert replay(bad, data).divergence.kind == "result_mismatch"

    def test_truncated_game_is_unfinished(self, data, record):
        report = replay(replace(record, steps=record.steps[:-3], result={}), data)
        assert report.divergence.kind == "unfinished"

    def test_action_after_game_over_is_illegal(self, data, record):
        extra = Step(0, Pass())
        report = replay(replace(record, steps=record.steps + (extra,), result={}), data)
        assert report.divergence.kind == "illegal_action"


def test_differences_ignores_unlisted_fields(data):
    state = make_state(data)
    assert differences({"deck_size": len(state.deck)}, state) == []
    assert differences({"digest": digest(state)}, state) == []
