import json
from collections import Counter
from pathlib import Path

import pytest

from src.game.actions import PaymentKind, PlaceWorker, PlayCard
from src.game.data_loader import GameDataLoader
from src.game.record import GameRecord, PlayerLabel, load_records, save_records
from src.game.replay import replay
from src.game.state import GameState
from src.game.webimport import WebImportError, import_game

WEB = Path("data/games/web")
SEAT_A, SEAT_B = WEB / "game1-seatA.json", WEB / "game1-seatB.json"
LABELS = (PlayerLabel("Seat A", "human", "tester"), PlayerLabel("Seat B", "human", "tester"))


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


@pytest.fixture(scope="module")
def record(data) -> GameRecord:
    return import_game(data, [SEAT_A, SEAT_B], "web-game1", LABELS)


def edited(tmp_path, source: Path, change) -> Path:
    log = json.loads(source.read_text())
    change(log)
    path = tmp_path / source.name
    path.write_text(json.dumps(log))
    return path


class TestRealGame:
    def test_steps_match_the_recorded_moves(self, record):
        moves = [(s.actor, type(s.action).__name__, getattr(s.action, "location_id", None) or s.action.card_id)
                 for s in record.steps]
        assert moves == [
            (0, "PlaceWorker", "BASIC_TWO_TWIGS_AND_ONE_CARD"), (1, "PlaceWorker", "BASIC_TWO_TWIGS_AND_ONE_CARD"),
            (0, "PlaceWorker", "BASIC_TWO_RESIN"), (1, "PlaceWorker", "BASIC_ONE_RESIN_AND_ONE_CARD"),
            (0, "PlayCard", "FARM"), (1, "PlayCard", "FARM"), (0, "PlayCard", "WIFE"), (1, "PlayCard", "WIFE"),
        ]
        assert not record.complete and record.source == "web" and record.seed is None

    def test_wife_is_played_free_by_occupying_the_farm(self, record):
        wife = record.steps[6].action
        assert isinstance(wife, PlayCard) and wife.payment.kind is PaymentKind.PAIRED

    def test_engine_replays_every_step_against_the_web_states(self, record, data):
        report = replay(record, data)
        assert report.ok and report.steps_replayed == 8

    def test_deck_is_every_unseen_card_exactly_once(self, record, data):
        state = GameState.from_json(record.initial_state)
        total = Counter(state.deck) + Counter(state.meadow)
        for p in state.players:
            total += Counter(p.hand)
        assert total == Counter(data.deck_card_ids()) and len(state.deck) == 109

    def test_the_cards_the_web_drew_are_on_top(self, record):
        state = GameState.from_json(record.initial_state)
        assert "WIFE" in state.deck[:2]  # Seat A drew a Wife with its first move

    def test_survives_a_file(self, record, data, tmp_path):
        save_records(tmp_path / "w.jsonl", [record])
        assert replay(load_records(tmp_path / "w.jsonl")[0], data).ok


class TestRefusals:
    def test_needs_a_log_for_every_seat(self, data):
        with pytest.raises(WebImportError, match="exactly one log"):
            import_game(data, [SEAT_A], "x", LABELS)

    def test_needs_a_label_for_every_seat(self, data):
        with pytest.raises(WebImportError, match="label"):
            import_game(data, [SEAT_A, SEAT_B], "x", LABELS[:1])

    def test_a_move_the_engine_would_not_give_the_same_result_is_reported(self, data, tmp_path):
        def swap(log):
            for e in log:
                if e["kind"] == "action":
                    e["gameInput"]["clientOptions"]["location"] = "TWO_RESIN"
                    return
        with pytest.raises(WebImportError, match="disagrees"):
            import_game(data, [edited(tmp_path, SEAT_A, swap), SEAT_B], "x", LABELS)

    def test_unsupported_inputs_are_named(self, data, tmp_path):
        def change(log):
            for e in log:
                if e["kind"] == "action":
                    e["gameInput"]["inputType"] = "PLAY_ADORNMENT"
                    return
        with pytest.raises(WebImportError, match="unsupported web input PLAY_ADORNMENT"):
            import_game(data, [edited(tmp_path, SEAT_A, change), SEAT_B], "x", LABELS)

    def test_unknown_names_are_reported(self, data, tmp_path):
        def change(log):
            for e in log:
                if e["kind"] == "action":
                    e["gameInput"]["clientOptions"]["location"] = "NOT_A_PLACE"
                    return
        with pytest.raises(WebImportError, match="unknown location"):
            import_game(data, [edited(tmp_path, SEAT_A, change), SEAT_B], "x", LABELS)

    def test_a_log_with_no_actions_stops_cleanly(self, data, tmp_path):
        def strip(log):
            log[:] = [e for e in log if e["kind"] != "action"]
        with pytest.raises(WebImportError, match="no complete step"):
            import_game(data, [edited(tmp_path, SEAT_A, strip), edited(tmp_path, SEAT_B, strip)], "x", LABELS)


class TestSecondGame:
    """A longer game: selections, destination visits, events, season changes and a Journey."""

    @pytest.fixture(scope="class")
    def second(self, data) -> GameRecord:
        return import_game(data, [WEB / "game2-seatA.json", WEB / "game2-seatB.json"], "web-game2", LABELS)

    def test_imports_and_replays_without_divergence(self, second, data):
        assert len(second.steps) == 59
        assert replay(second, data).ok

    def test_journey_worker_stays_and_scores_at_the_end(self, second, data):
        from src.game.scoring import journey_points
        final = replay(second, data).final_state
        assert "JOURNEY_TWO" in final.player(1).deployed
        assert journey_points(final.player(1), data) == 2 and final.player(1).point_tokens == 0


class TestThirdGame:
    """A whole game against the web bot: production prompts answered in any order, declined
    prompts that change nothing, and both players ending the game."""

    @pytest.fixture(scope="class")
    def third(self, data) -> GameRecord:
        return import_game(data, [WEB / "game3-seatA.json", WEB / "game3-seatB.json"], "web-game3", LABELS)

    def test_imports_and_replays_without_divergence(self, third, data):
        assert len(third.steps) == 104
        assert replay(third, data).ok

    def test_final_scores_match_the_web_game(self, third):
        # The web game's score panel showed 57 for Seat A and 25 for Seat B, 7 of it from two Journeys.
        assert third.complete and third.result == {"scores": [57, 25], "winners": [0]}

    def test_the_bot_seat_passes_while_the_human_plays_on(self, third, data):
        from src.game.actions import Pass
        passes = [i for i, s in enumerate(third.steps) if isinstance(s.action, Pass)]
        assert [third.steps[i].actor for i in passes] == [1, 0]
        assert any(s.actor == 0 for s in third.steps[passes[0] + 1:])
