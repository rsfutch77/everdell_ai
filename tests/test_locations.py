from dataclasses import replace

import pytest

from src.game.actions import PlaceWorker
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.errors import IllegalActionError
from src.game.state import Resources
from src.game.types import Season
from tests.helpers import choose, make_state, options_now


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def place(state, data, location_id):
    return apply_action(state, PlaceWorker(location_id), data)


def placements(state, data):
    return {a.location_id for a in legal_actions(state, data) if isinstance(a, PlaceWorker)}


def with_forest(data, location_id, **fields):
    state = make_state(data, **fields)
    return replace(state, forest=(location_id,) + tuple(f for f in state.forest if f != location_id)[:2])


class TestOccupancy:
    def test_exclusive_location_takes_one_worker(self, data):
        state = place(make_state(data), data, "BASIC_THREE_TWIGS")
        assert "BASIC_THREE_TWIGS" not in placements(state, data)
        assert state.current_player == 1

    def test_shared_location_takes_many(self, data):
        state = place(make_state(data), data, "BASIC_ONE_BERRY")
        assert "BASIC_ONE_BERRY" in placements(state, data)
        state = place(state, data, "BASIC_ONE_BERRY")
        assert "BASIC_ONE_BERRY" in placements(state, data)

    def test_forest_holds_one_worker_with_two_players(self, data):
        state = make_state(data)
        forest = state.forest[0]
        state = place(state, data, forest)
        assert forest not in placements(state, data)

    def test_only_dealt_forest_locations_are_offered(self, data):
        state = make_state(data)
        offered = {i for i in placements(state, data) if i.startswith("FOREST")}
        assert offered == set(state.forest) and len(offered) == 3

    def test_no_placement_without_a_free_worker(self, data):
        state = make_state(data, p0=dict(deployed=("A", "B")))
        assert not placements(state, data)

    def test_illegal_placement_raises(self, data):
        state = place(make_state(data), data, "BASIC_THREE_TWIGS")
        state = place(state, data, "BASIC_ONE_BERRY")
        with pytest.raises(IllegalActionError):
            place(state, data, "BASIC_THREE_TWIGS")


class TestBasicGains:
    @pytest.mark.parametrize("loc,expected", [
        ("BASIC_THREE_TWIGS", Resources(twig=3)),
        ("BASIC_TWO_RESIN", Resources(resin=2)),
        ("BASIC_ONE_STONE", Resources(pebble=1)),
        ("BASIC_ONE_BERRY", Resources(berry=1)),
    ])
    def test_resource_gains(self, data, loc, expected):
        after = place(make_state(data), data, loc)
        assert after.player(0).resources == expected

    def test_cards_and_points(self, data):
        state = make_state(data, deck=("FARM", "MINE", "KING"))
        after = place(state, data, "BASIC_TWO_CARDS_AND_ONE_VP")
        assert after.player(0).hand == ("FARM", "MINE") and after.player(0).point_tokens == 1

    def test_mixed_gain(self, data):
        after = place(make_state(data, deck=("FARM",)), data, "BASIC_ONE_BERRY_AND_ONE_CARD")
        assert after.player(0).resources == Resources(berry=1) and after.player(0).hand == ("FARM",)

    def test_a_card_gain_stops_at_the_hand_limit(self, data):
        state = make_state(data, p0=dict(hand=("FARM",) * 8), deck=("MINE",))
        assert len(place(state, data, "BASIC_ONE_BERRY_AND_ONE_CARD").player(0).hand) == 8


class TestForestEffects:
    def test_two_any_asks_twice(self, data):
        state = place(with_forest(data, "FOREST_TWO_WILD"), data, "FOREST_TWO_WILD")
        state = choose(state, data, "twig")
        state = choose(state, data, "berry")
        assert state.player(0).resources == Resources(twig=1, berry=1)

    def test_cards_then_one_any(self, data):
        state = with_forest(data, "FOREST_TWO_CARDS_ONE_WILD", deck=("FARM", "MINE"))
        state = place(state, data, "FOREST_TWO_CARDS_ONE_WILD")
        state = choose(state, data, "pebble")
        assert state.player(0).hand == ("FARM", "MINE") and state.player(0).resources.pebble == 1

    def test_discard_any_draws_two_per_card(self, data):
        loc = "FOREST_DISCARD_ANY_THEN_DRAW_TWO_PER_CARD"
        state = with_forest(data, loc, p0=dict(hand=("FARM", "MINE")), deck=("KING",) * 6)
        state = place(state, data, loc)
        state = choose(state, data, "FARM")
        state = choose(state, data, ("done",))
        assert sorted(state.player(0).hand) == ["KING", "KING", "MINE"]

    def test_discard_up_to_three_for_one_any_each(self, data):
        loc = "FOREST_DISCARD_UP_TO_THREE_CARDS_TO_GAIN_WILD_PER_CARD"
        state = with_forest(data, loc, p0=dict(hand=("FARM",) * 5))
        state = place(state, data, loc)
        for _ in range(3):
            state = choose(state, data, "FARM")
        for _ in range(3):
            state = choose(state, data, "resin")
        assert state.player(0).resources.resin == 3 and len(state.player(0).hand) == 2

    def test_copy_a_basic_location_even_when_occupied(self, data):
        loc = "FOREST_COPY_BASIC_ONE_CARD"
        state = with_forest(data, loc, deck=("FARM",))
        state = place(state, data, "BASIC_THREE_TWIGS")
        state = place(state, data, loc)  # player 1 takes the forest space
        assert len(options_now(state, data)) == 8
        state = choose(state, data, "BASIC_THREE_TWIGS")
        assert state.player(1).resources.twig == 3 and state.player(1).hand == ("FARM",)

    def test_meadow_two_play_one_for_one_less(self, data):
        loc = "FOREST_DRAW_TWO_MEADOW_PLAY_ONE_FOR_ONE_LESS"
        meadow = ("FARM", "MINE", "KING", "WIFE", "QUEEN", "BARD", "TEACHER", "HUSBAND")
        state = with_forest(data, loc, meadow=meadow, deck=("RUINS",) * 4,
                            p0=dict(resources=Resources(twig=2)))
        state = place(state, data, loc)
        state = choose(state, data, ("FARM", "MINE"))
        plays = [o for o in options_now(state, data) if o[0] == "play"]
        assert {p[1] for p in plays} == {"FARM"} and ("none",) in options_now(state, data)  # playing is optional
        state = choose(state, data, plays[0])
        assert [c.card_id for c in state.player(0).city] == ["FARM"]
        assert state.player(0).hand == ("MINE",) and len(state.meadow) == 8

    def test_meadow_two_may_keep_both_cards(self, data):
        loc = "FOREST_DRAW_TWO_MEADOW_PLAY_ONE_FOR_ONE_LESS"
        meadow = ("FARM", "MINE", "KING", "WIFE", "QUEEN", "BARD", "TEACHER", "HUSBAND")
        state = with_forest(data, loc, meadow=meadow, deck=("RUINS",) * 4, p0=dict(resources=Resources(twig=2)))
        state = place(state, data, loc)
        state = choose(state, data, ("FARM", "MINE"))
        state = choose(state, data, ("none",))
        assert sorted(state.player(0).hand) == ["FARM", "MINE"] and state.player(0).city == ()

    def test_meadow_two_with_nothing_playable_takes_both(self, data):
        loc = "FOREST_DRAW_TWO_MEADOW_PLAY_ONE_FOR_ONE_LESS"
        state = with_forest(data, loc, meadow=("FARM", "MINE") + ("KING",) * 6, deck=("RUINS",) * 4)
        state = place(state, data, loc)
        state = choose(state, data, ("FARM", "MINE"))
        assert sorted(state.player(0).hand) == ["FARM", "MINE"]


class TestHaven:
    def test_two_cards_give_one_resource(self, data):
        state = make_state(data, p0=dict(hand=("FARM", "MINE", "KING")))
        state = place(state, data, "HAVEN")
        state = choose(state, data, "FARM")
        state = choose(state, data, "MINE")
        state = choose(state, data, ("done",))
        state = choose(state, data, "berry")
        assert state.player(0).resources.berry == 1 and state.player(0).hand == ("KING",)

    def test_one_card_gives_nothing(self, data):
        state = make_state(data, p0=dict(hand=("FARM",)))
        state = place(state, data, "HAVEN")
        state = choose(state, data, "FARM")
        assert state.pending == () and state.player(0).resources == Resources()


class TestJourney:
    def test_only_in_autumn_with_enough_cards(self, data):
        hand = ("FARM",) * 5
        assert "JOURNEY_TWO" not in placements(make_state(data, p0=dict(hand=hand)), data)
        assert "JOURNEY_FIVE" in placements(make_state(data, p0=dict(hand=hand, season=Season.AUTUMN)), data)
        short = make_state(data, p0=dict(hand=("FARM",) * 3, season=Season.AUTUMN))
        assert "JOURNEY_FOUR" not in placements(short, data) and "JOURNEY_THREE" in placements(short, data)

    def test_discarding_the_cost_scores_the_points_at_the_end(self, data):
        from src.game.scoring import journey_points
        state = make_state(data, p0=dict(hand=("FARM", "MINE", "KING"), season=Season.AUTUMN))
        state = place(state, data, "JOURNEY_THREE")
        for card in ("FARM", "MINE"):
            state = choose(state, data, card)  # the last card is the only option and goes automatically
        assert state.player(0).point_tokens == 0 and state.player(0).hand == ()
        assert len(state.discard) == 3 and state.pending == ()
        assert journey_points(state.player(0), data) == 3
