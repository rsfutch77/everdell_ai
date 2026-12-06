import pytest

from src.game.data_loader import GameDataLoader
from src.game.effects import production_pendings
from src.game.state import Resources
from tests.helpers import choose, city_of, make_state, options_now, play_base, rich


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def res(state, pid=0):
    return state.player(pid).resources


def played(data, card_id, city=(), resources=None, opp=None, **fields):
    """State before and after player 0 plays `card_id` from hand, paying its printed cost."""
    state = make_state(data, p0=dict(hand=(card_id,), city=city, resources=resources or rich()),
                       p1=opp or {}, **fields)
    return state, play_base(state, data, card_id)


def delta(before, after, name):
    return getattr(res(after), name) - getattr(res(before), name)


class TestSimpleGains:
    @pytest.mark.parametrize("card,name,gained,paid", [
        ("FARM", "berry", 1, 0),
        ("MINE", "pebble", 1, 1),
        ("RESIN_REFINERY", "resin", 1, 1),
        ("TWIG_BARGE", "twig", 2, 1),
    ])
    def test_gain_on_play(self, data, card, name, gained, paid):
        before, after = played(data, card)
        assert delta(before, after, name) == gained - paid

    def test_general_store_gives_one_berry_alone_and_two_with_a_farm(self, data):
        b1, a1 = played(data, "GENERAL_STORE")
        b2, a2 = played(data, "GENERAL_STORE", city=city_of("FARM"))
        assert delta(b1, a1, "berry") == 1 and delta(b2, a2, "berry") == 2

    def test_fairgrounds_draws_two(self, data):
        before, after = played(data, "FAIRGROUNDS", deck=("KING", "FARM", "MINE"))
        assert after.player(0).hand == ("KING", "FARM") and after.deck == ("MINE",)

    def test_barge_toad_gives_two_twigs_per_farm(self, data):
        b0, a0 = played(data, "BARGE_TOAD")
        b2, a2 = played(data, "BARGE_TOAD", city=city_of("FARM", "FARM"))
        assert delta(b0, a0, "twig") == 0 and delta(b2, a2, "twig") == 4


class TestHusband:
    def test_unpaired_husband_does_nothing(self, data):
        state, after = played(data, "HUSBAND", city=city_of("FARM"))
        assert after.pending == () and delta(state, after, "twig") == 0

    def test_husband_pairing_with_a_wife_and_farm_gains_any_one_resource(self, data):
        state, after = played(data, "HUSBAND", city=city_of("FARM", "WIFE"))
        assert after.pending[0].kind == "GAIN_ANY"
        after = choose(after, data, "pebble")
        assert delta(state, after, "pebble") == 1

    def test_husband_needs_a_farm(self, data):
        state, after = played(data, "HUSBAND", city=city_of("WIFE"))
        assert after.pending == ()

    def test_second_husband_with_one_wife_is_unpaired(self, data):
        state, after = played(data, "HUSBAND", city=city_of("FARM", "WIFE", "HUSBAND"))
        assert after.pending == ()

    def test_production_activates_only_as_many_husbands_as_pairs(self, data):
        state = make_state(data, p0=dict(city=city_of("FARM", "HUSBAND", "HUSBAND", "WIFE")))
        steps = production_pendings(state, 0, data)
        assert [s.args[1] for s in steps].count("HUSBAND") == 1


class TestChipSweep:
    def test_chip_sweep_activates_a_chosen_production_card(self, data):
        state, after = played(data, "CHIP_SWEEP", city=city_of("FARM", "MINE"))
        assert set(options_now(after, data)) == {"FARM", "MINE"}
        after = choose(after, data, "MINE")
        assert delta(state, after, "pebble") == 1

    def test_chip_sweep_cannot_pick_itself_and_skips_when_nothing_else(self, data):
        state, after = played(data, "CHIP_SWEEP")
        assert after.pending == () and after.current_player == 1

    def test_chip_sweep_ignores_non_production_cards(self, data):
        # The Farm is the only legal target, so it is taken without asking: +1 berry, -3 to pay.
        state, after = played(data, "CHIP_SWEEP", city=city_of("KING", "FARM"))
        assert after.pending == () and delta(state, after, "berry") == 1 - 3

    def test_chip_sweep_can_chain_into_a_miner_mole_once(self, data):
        state, after = played(data, "CHIP_SWEEP", city=city_of("MINER_MOLE"),
                              opp=dict(city=city_of("FARM")))
        assert after.pending == () and delta(state, after, "berry") == 1 - 3


class TestMinerMole:
    def test_copies_a_production_card_from_the_opponent(self, data):
        state, after = played(data, "MINER_MOLE", opp=dict(city=city_of("FARM", "MINE")))
        assert set(options_now(after, data)) == {(1, "FARM"), (1, "MINE")}
        after = choose(after, data, (1, "MINE"))
        assert delta(state, after, "pebble") == 1

    def test_conditions_are_read_from_the_opponents_city(self, data):
        # The player has a Farm, the opponent has a Farm too: the General Store gives 2 either way.
        state, after = played(data, "MINER_MOLE", opp=dict(city=city_of("GENERAL_STORE", "FARM")))
        after = choose(after, data, (1, "GENERAL_STORE"))
        assert delta(state, after, "berry") == 2 - 3
        # With no Farm in the opponent city the copy gives 1, even though the player owns a Farm.
        state, after = played(data, "MINER_MOLE", city=city_of("FARM"),
                              opp=dict(city=city_of("GENERAL_STORE")))
        assert delta(state, after, "berry") == 1 - 3

    def test_cannot_copy_miner_mole_or_storehouse_or_non_production(self, data):
        state, after = played(data, "MINER_MOLE",
                              opp=dict(city=city_of("MINER_MOLE", "STOREHOUSE", "KING")))
        assert after.pending == ()

    def test_unpaired_husband_in_opponent_city_is_not_offered(self, data):
        state, after = played(data, "MINER_MOLE", opp=dict(city=city_of("HUSBAND", "FARM")))
        assert after.pending == ()


class TestPayForPoints:
    def test_doctor_pays_up_to_three_berries_for_points(self, data):
        state, after = played(data, "DOCTOR", resources=Resources(berry=7))
        assert options_now(after, data) == [0, 1, 2, 3]
        after = choose(after, data, 2)
        assert res(after).berry == 7 - 4 - 2 and after.player(0).point_tokens == 2

    def test_doctor_with_no_spare_berries_asks_nothing(self, data):
        state, after = played(data, "DOCTOR", resources=Resources(berry=4))
        assert after.pending == () and after.player(0).point_tokens == 0

    def test_woodcarver_pays_twigs(self, data):
        state, after = played(data, "WOODCARVER", resources=Resources(berry=2, twig=5))
        assert options_now(after, data) == [0, 1, 2, 3]
        after = choose(after, data, 3)
        assert res(after).twig == 2 and after.player(0).point_tokens == 3

    def test_declining_keeps_resources(self, data):
        state, after = played(data, "WOODCARVER", resources=Resources(berry=2, twig=5))
        after = choose(after, data, 0)
        assert res(after).twig == 5 and after.player(0).point_tokens == 0


class TestPeddler:
    def test_trades_up_to_two_resources(self, data):
        state, after = played(data, "PEDDLER", resources=Resources(berry=2, twig=2))
        after = choose(after, data, ("trade", "twig", "pebble"))
        after = choose(after, data, ("trade", "twig", "pebble"))
        assert res(after).twig == 0 and res(after).pebble == 2 and after.current_player == 1

    def test_can_stop_after_one_trade(self, data):
        state, after = played(data, "PEDDLER", resources=Resources(berry=2, twig=2))
        after = choose(after, data, ("trade", "twig", "resin"))
        after = choose(after, data, ("skip",))
        assert res(after).twig == 1 and res(after).resin == 1 and after.pending == ()

    def test_cannot_trade_a_resource_for_itself(self, data):
        state, after = played(data, "PEDDLER", resources=Resources(berry=2, twig=1))
        trades = [o for o in options_now(after, data) if o[0] == "trade"]
        assert trades and all(o[1] != o[2] for o in trades)

    def test_nothing_to_trade_asks_nothing(self, data):
        state, after = played(data, "PEDDLER", resources=Resources(berry=2))
        assert after.pending == () and after.current_player == 1


class TestMonk:
    def test_gives_berries_to_the_opponent_for_two_points_each(self, data):
        state, after = played(data, "MONK", resources=Resources(berry=3))
        assert set(options_now(after, data)) == {(0, -1), (1, 1), (2, 1)}
        after = choose(after, data, (2, 1))
        assert after.player(0).point_tokens == 4 and res(after, 1).berry == 2

    def test_cannot_give_to_a_passed_opponent(self, data):
        state, after = played(data, "MONK", resources=Resources(berry=3), opp=dict(passed=True))
        assert after.pending == () and after.player(0).point_tokens == 0


class TestTeacher:
    def test_keep_one_and_give_the_other_to_the_opponent(self, data):
        state, after = played(data, "TEACHER", deck=("KING", "FARM", "MINE"))
        assert after.pending[0].args == ("KING", "FARM")
        after = choose(after, data, ("keep", 0))
        assert after.player(0).hand == ("KING",) and after.player(1).hand == ("FARM",)

    def test_card_is_discarded_when_the_opponent_hand_is_full(self, data):
        full = tuple(["FARM"] * 8)
        state, after = played(data, "TEACHER", deck=("KING", "MINE"), opp=dict(hand=full))
        after = choose(after, data, ("keep", 1))
        assert after.player(0).hand == ("MINE",) and after.discard == ("KING",)

    def test_card_is_discarded_when_the_opponent_has_passed(self, data):
        state, after = played(data, "TEACHER", deck=("KING", "MINE"), opp=dict(passed=True))
        after = choose(after, data, ("keep", 0))
        assert after.player(1).hand == () and after.discard == ("MINE",)

    def test_two_identical_cards_make_one_option(self, data):
        state, after = played(data, "TEACHER", deck=("FARM", "FARM"))
        assert after.pending == ()
        assert after.player(0).hand == ("FARM",) and after.player(1).hand == ("FARM",)


class TestStorehouse:
    def test_stores_the_chosen_resource_on_the_card(self, data):
        state, after = played(data, "STOREHOUSE")
        assert set(options_now(after, data)) == {"twig", "resin", "pebble", "berry"}
        after = choose(after, data, "resin")
        assert after.player(0).city[-1].stored == Resources(resin=2)

    def test_amounts_per_resource(self, data):
        for name, amount in (("twig", 3), ("pebble", 1), ("berry", 2)):
            state, after = played(data, "STOREHOUSE")
            stored = choose(after, data, name).player(0).city[-1].stored
            assert getattr(stored, name) == amount
