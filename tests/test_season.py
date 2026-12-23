from dataclasses import replace

import pytest

from src.game.actions import PrepareForSeason
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.errors import IllegalActionError
from src.game.state import Resources
from src.game.types import Season
from tests.helpers import choose, city_of, make_state, options_now


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def prepare(state, data):
    return apply_action(state, PrepareForSeason(), data)


def full(season=Season.WINTER, workers=2, **fields):
    return dict(season=season, workers_total=workers, deployed=("A", "B", "C", "D", "E", "F")[:workers], **fields)


class TestAvailability:
    def test_offered_with_workers_left(self, data):
        state = make_state(data, p0=dict(deployed=("A",)))
        assert PrepareForSeason() in legal_actions(state, data)
        assert prepare(state, data).player(0).deployed == ()

    def test_illegal_after_autumn(self, data):
        state = make_state(data, p0=full(Season.AUTUMN, workers=6))
        with pytest.raises(IllegalActionError):
            prepare(state, data)

    def test_offered_once_all_workers_are_placed(self, data):
        assert PrepareForSeason() in legal_actions(make_state(data, p0=full()), data)

    def test_not_offered_after_autumn(self, data):
        state = make_state(data, p0=full(Season.AUTUMN, workers=6))
        assert PrepareForSeason() not in legal_actions(state, data)


class TestSeasons:
    def test_spring_adds_a_worker_recalls_all_and_activates_production(self, data):
        state = make_state(data, p0=full(city=city_of("FARM", "MINE")))
        after = prepare(state, data)
        player = after.player(0)
        assert player.season is Season.SPRING and player.workers_total == 3 and player.deployed == ()
        assert player.resources.berry == 1  # the Farm; the Mine waits for a choice or is auto-taken
        assert after.current_player == 1

    def test_summer_adds_a_worker_and_takes_two_meadow_cards(self, data):
        meadow = ("FARM", "MINE", "KING", "WIFE", "QUEEN", "BARD", "TEACHER", "HUSBAND")
        state = make_state(data, p0=full(Season.SPRING, workers=3), meadow=meadow, deck=("RUINS",) * 4)
        after = prepare(state, data)
        assert after.player(0).season is Season.SUMMER and after.player(0).workers_total == 4
        after = choose(after, data, "KING")
        assert len(after.meadow) == 7 and "RUINS" not in options_now(after, data)  # refilled after both cards
        after = choose(after, data, "MINE")
        assert sorted(after.player(0).hand) == ["KING", "MINE"] and len(after.meadow) == 8
        assert after.current_player == 1

    def test_autumn_adds_two_workers_and_activates_production(self, data):
        state = make_state(data, p0=full(Season.SUMMER, workers=4, city=city_of("FARM")))
        after = prepare(state, data)
        assert after.player(0).season is Season.AUTUMN and after.player(0).workers_total == 6
        assert after.player(0).resources.berry == 1

    def test_a_full_game_gives_six_workers(self, data):
        state = make_state(data)
        for season in (Season.SPRING, Season.SUMMER, Season.AUTUMN):
            player = state.player(0)
            state = state.with_player(replace(player, deployed=tuple(str(i) for i in range(player.workers_total))))
            state = prepare(state, data)
            while state.pending:
                state = choose(state, data, options_now(state, data)[0])
            state = replace(state, current_player=0)
            assert state.player(0).season is season
        assert state.player(0).workers_total == 6

    def test_a_full_hand_takes_no_meadow_cards(self, data):
        meadow = ("FARM", "MINE") + ("KING",) * 6
        state = make_state(data, p0=full(Season.SPRING, workers=3, hand=("FARM",) * 8), meadow=meadow,
                           deck=("RUINS",) * 4)
        after = prepare(state, data)
        assert after.pending == () and after.meadow == meadow and after.discard == state.discard
        assert after.player(0).resources == Resources()

    def test_meadow_taking_stops_when_the_hand_fills(self, data):
        meadow = ("FARM", "MINE") + ("KING",) * 6
        state = make_state(data, p0=full(Season.SPRING, workers=3, hand=("FARM",) * 7), meadow=meadow,
                           deck=("RUINS",) * 4)
        after = choose(prepare(state, data), data, "MINE")
        assert after.pending == () and len(after.player(0).hand) == 8 and after.player(0).hand[-1] == "MINE"
        assert after.discard == state.discard

    def test_meadow_taking_may_stop_early(self, data):
        meadow = ("FARM", "MINE") + ("KING",) * 6
        state = make_state(data, p0=full(Season.SPRING, workers=3, hand=("FARM",)), meadow=meadow,
                           deck=("RUINS",) * 4)
        after = choose(prepare(state, data), data, ("done",))
        assert after.pending == () and len(after.player(0).hand) == 1 and after.meadow == meadow
