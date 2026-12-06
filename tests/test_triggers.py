import pytest

from src.game.data_loader import GameDataLoader
from src.game.scoring import token_points
from tests.helpers import choose, city_of, make_state, options_now, play_base, rich


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def played(data, card_id, city=(), **fields):
    state = make_state(data, p0=dict(hand=(card_id,), city=city, resources=rich()), **fields)
    return state, play_base(state, data, card_id)


class TestHistorian:
    def test_draws_a_card_after_a_construction_is_played(self, data):
        state, after = played(data, "MINE", city=city_of("HISTORIAN"), deck=("KING", "FARM"))
        assert after.player(0).hand == ("KING",)

    def test_draws_a_card_after_a_critter_is_played(self, data):
        state, after = played(data, "SHEPHERD", city=city_of("HISTORIAN"), deck=("KING", "FARM"))
        assert after.player(0).hand == ("KING",)

    def test_does_not_trigger_on_itself(self, data):
        state, after = played(data, "HISTORIAN", deck=("KING", "FARM"))
        assert after.player(0).hand == ()

    def test_does_not_trigger_for_the_opponent(self, data):
        state = make_state(data, p0=dict(hand=("MINE",), resources=rich()),
                           p1=dict(city=city_of("HISTORIAN")), deck=("KING",))
        after = play_base(state, data, "MINE")
        assert after.player(1).hand == () and after.player(0).hand == ()


class TestShopkeeper:
    def test_gives_a_berry_for_a_critter_only(self, data):
        b, a = played(data, "SHEPHERD", city=city_of("SHOPKEEPER"))
        assert a.player(0).resources.berry == b.player(0).resources.berry - 3 + 3 + 1
        b, a = played(data, "MINE", city=city_of("SHOPKEEPER"))
        assert a.player(0).resources.berry == b.player(0).resources.berry

    def test_no_berry_for_playing_the_shopkeeper_itself(self, data):
        b, a = played(data, "SHOPKEEPER")
        assert a.player(0).resources.berry == b.player(0).resources.berry - 2


class TestCourthouse:
    def test_offers_a_twig_resin_or_pebble_after_a_construction(self, data):
        state, after = played(data, "MINE", city=city_of("COURTHOUSE"))
        assert set(options_now(after, data)) == {"twig", "resin", "pebble"}
        before = state.player(0).resources
        after = choose(after, data, "pebble")
        # Mine costs 1 twig, 1 resin, 1 pebble and produces 1 pebble; the Courthouse adds the choice.
        assert after.player(0).resources.pebble == before.pebble - 1 + 1 + 1

    def test_nothing_after_a_critter(self, data):
        state, after = played(data, "WANDERER", city=city_of("COURTHOUSE"))
        assert after.pending == ()

    def test_not_for_the_courthouse_itself(self, data):
        state, after = played(data, "COURTHOUSE")
        assert after.pending == ()


class TestOrdering:
    def test_triggers_run_after_the_cards_own_effect(self, data):
        state, after = played(data, "FARM", city=city_of("COURTHOUSE", "HISTORIAN"), deck=("KING",))
        assert after.player(0).resources.berry == state.player(0).resources.berry + 1  # the Farm already ran
        assert after.pending[0].kind == "COURTHOUSE_GAIN"  # the triggers are still to resolve
        after = choose(after, data, "twig")
        assert after.player(0).hand == ("KING",) and after.pending == ()

    def test_all_triggers_fire_for_one_play(self, data):
        state, after = played(data, "WANDERER", city=city_of("HISTORIAN", "SHOPKEEPER"),
                              deck=("KING", "FARM", "MINE", "WIFE"))
        assert len(after.player(0).hand) == 1 + 3
        assert after.player(0).resources.berry == state.player(0).resources.berry - 2 + 1


class TestClockTower:
    def test_enters_with_three_point_tokens(self, data):
        state, after = played(data, "CLOCK_TOWER")
        assert after.player(0).city[-1].tokens == 3
        assert token_points(after.player(0)) == 3

    def test_tokens_are_set_on_the_new_tower_only(self, data):
        # A second Tower cannot be played (Unique), but the field belongs to the card just placed.
        state, after = played(data, "CLOCK_TOWER", city=city_of("FARM"))
        assert [c.tokens for c in after.player(0).city] == [0, 3]


class TestFool:
    def test_playing_a_fool_into_an_opponent_city_triggers_the_players_governance_cards(self, data):
        state = make_state(data, p0=dict(hand=("FOOL",), city=city_of("HISTORIAN"), resources=rich()),
                           deck=("KING",))
        after = play_base(state, data, "FOOL")
        assert after.player(0).hand == ("KING",)
        assert [c.card_id for c in after.player(1).city] == ["FOOL"]
