import pytest

from src.game.actions import Payment, PaymentKind
from src.game.data_loader import GameDataLoader
from src.game.payment import (
    discount_options, free_payment, payment_options, reduced_costs, settle_payment,
)
from src.game.state import CityCard, Resources
from tests.helpers import city_of, make_player, rich


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def kinds(options) -> list[PaymentKind]:
    return [o.kind for o in options]


class TestReducedCosts:
    def test_removes_exactly_three_in_every_split(self):
        out = reduced_costs((2, 1, 0, 0), 3)
        assert out == [(0, 0, 0, 0)]

    def test_splits_across_resources(self):
        out = reduced_costs((3, 3, 0, 0), 3)
        assert (0, 3, 0, 0) in out and (1, 2, 0, 0) in out and (3, 0, 0, 0) in out
        assert all(sum(v) == 3 for v in out)

    def test_small_cost_goes_to_zero(self):
        assert reduced_costs((1, 0, 0, 0), 3) == [(0, 0, 0, 0)]

    def test_zero_amount_changes_nothing(self):
        assert reduced_costs((2, 1, 0, 0), 0) == [(2, 1, 0, 0)]


class TestBase:
    def test_affordable_card_has_a_base_option(self, data):
        p = make_player(resources=Resources(twig=2, resin=1))
        opts = payment_options(p, data.card_by_id["FARM"], data)
        assert opts == [Payment(PaymentKind.BASE, Resources(twig=2, resin=1))]

    def test_unaffordable_card_has_no_option(self, data):
        p = make_player(resources=Resources(twig=2))
        assert payment_options(p, data.card_by_id["FARM"], data) == []

    def test_free_card_is_always_payable(self, data):
        p = make_player()
        assert kinds(payment_options(p, data.card_by_id["RUINS"], data)) == [PaymentKind.BASE]


class TestPaired:
    def test_critter_plays_free_with_its_construction(self, data):
        p = make_player(city=city_of("MINE"))
        opts = payment_options(p, data.card_by_id["MINER_MOLE"], data)
        assert Payment(PaymentKind.PAIRED, Resources(), use_card="MINE") in opts

    def test_a_construction_is_never_free_because_of_its_critter(self, data):
        p = make_player(city=city_of("MINER_MOLE"))
        assert PaymentKind.PAIRED not in kinds(payment_options(p, data.card_by_id["MINE"], data))

    def test_occupied_card_cannot_be_used_again(self, data):
        p = make_player(city=city_of("MINE", occupied=True))
        assert PaymentKind.PAIRED not in kinds(payment_options(p, data.card_by_id["MINER_MOLE"], data))

    def test_second_copy_is_usable_when_the_first_is_occupied(self, data):
        city = city_of("MINE", occupied=True) + city_of("MINE")
        p = make_player(city=city)
        assert PaymentKind.PAIRED in kinds(payment_options(p, data.card_by_id["MINER_MOLE"], data))

    def test_farm_is_not_free_with_a_husband_or_wife(self, data):
        for mate in ("HUSBAND", "WIFE"):
            p = make_player(city=city_of(mate))
            assert PaymentKind.PAIRED not in kinds(payment_options(p, data.card_by_id["FARM"], data))

    def test_husband_and_wife_pair_with_farm(self, data):
        p = make_player(city=city_of("FARM"))
        for mate in ("HUSBAND", "WIFE"):
            assert PaymentKind.PAIRED in kinds(payment_options(p, data.card_by_id[mate], data))

    def test_unrelated_card_gives_no_paired_option(self, data):
        p = make_player(city=city_of("KING"))
        assert PaymentKind.PAIRED not in kinds(payment_options(p, data.card_by_id["FARM"], data))


class TestCrane:
    def test_crane_reduces_a_construction_by_three(self, data):
        p = make_player(city=city_of("CRANE"), resources=Resources(twig=1))
        opts = [o for o in payment_options(p, data.card_by_id["MINE"], data) if o.kind is PaymentKind.CRANE]
        assert opts == [Payment(PaymentKind.CRANE, Resources(), use_card="CRANE")]

    def test_crane_offers_each_way_to_split_the_reduction(self, data):
        p = make_player(city=city_of("CRANE"), resources=rich())
        opts = [o for o in payment_options(p, data.card_by_id["CASTLE"], data) if o.kind is PaymentKind.CRANE]
        costs = {o.cost for o in opts}
        assert len(costs) == 9  # every split of 3 across the Castle's 2 twig, 3 resin, 3 pebble
        assert Resources(twig=2, resin=3) in costs  # all three pebbles removed
        assert Resources(resin=2, pebble=3) in costs  # two twig and one resin removed
        assert all(o.cost.total == 5 for o in opts)

    def test_crane_does_not_apply_to_critters(self, data):
        p = make_player(city=city_of("CRANE"), resources=rich())
        assert PaymentKind.CRANE not in kinds(payment_options(p, data.card_by_id["KING"], data))


class TestInnkeeper:
    def test_innkeeper_takes_three_berries_off_a_critter(self, data):
        p = make_player(city=city_of("INNKEEPER"), resources=Resources(berry=3))
        opts = [o for o in payment_options(p, data.card_by_id["KING"], data) if o.kind is PaymentKind.INNKEEPER]
        assert opts == [Payment(PaymentKind.INNKEEPER, Resources(berry=3), use_card="INNKEEPER")]

    def test_innkeeper_does_not_apply_to_constructions(self, data):
        p = make_player(city=city_of("INNKEEPER"), resources=rich())
        assert PaymentKind.INNKEEPER not in kinds(payment_options(p, data.card_by_id["FARM"], data))

    def test_innkeeper_on_a_cheap_critter_makes_it_free(self, data):
        p = make_player(city=city_of("INNKEEPER"))
        opts = payment_options(p, data.card_by_id["WANDERER"], data)
        assert Payment(PaymentKind.INNKEEPER, Resources(), use_card="INNKEEPER") in opts


class TestJudge:
    def test_judge_swaps_one_resource_for_another(self, data):
        p = make_player(city=city_of("JUDGE"), resources=Resources(twig=3, resin=1))
        opts = [o for o in payment_options(p, data.card_by_id["FARM"], data) if o.kind is PaymentKind.JUDGE]
        assert Payment(PaymentKind.JUDGE, Resources(twig=3), use_card="JUDGE") in opts

    def test_judge_options_must_be_affordable(self, data):
        p = make_player(city=city_of("JUDGE"), resources=Resources(twig=2, resin=1))
        opts = [o for o in payment_options(p, data.card_by_id["FARM"], data) if o.kind is PaymentKind.JUDGE]
        assert opts == []

    def test_judge_option_costs_the_same_total(self, data):
        p = make_player(city=city_of("JUDGE"), resources=rich())
        card = data.card_by_id["FARM"]
        for o in payment_options(p, card, data):
            if o.kind is PaymentKind.JUDGE:
                assert o.cost.total == card.total_cost


class TestDungeon:
    def test_tucking_a_critter_reduces_cost_by_three(self, data):
        p = make_player(city=city_of("DUNGEON", "FOOL"), resources=Resources(twig=2, resin=1))
        opts = [o for o in payment_options(p, data.card_by_id["FARM"], data) if o.kind is PaymentKind.DUNGEON]
        assert opts == [Payment(PaymentKind.DUNGEON, Resources(), use_card="DUNGEON", tuck="FOOL")]

    def test_only_critters_can_be_tucked(self, data):
        p = make_player(city=city_of("DUNGEON", "FARM"), resources=rich())
        assert PaymentKind.DUNGEON not in kinds(payment_options(p, data.card_by_id["KING"], data))

    def test_one_cell_without_a_ranger(self, data):
        dungeon = CityCard("DUNGEON", prisoners=("FOOL",))
        p = make_player(city=(dungeon, CityCard("KING")), resources=rich())
        assert PaymentKind.DUNGEON not in kinds(payment_options(p, data.card_by_id["FARM"], data))

    def test_ranger_unlocks_a_second_cell(self, data):
        dungeon = CityCard("DUNGEON", prisoners=("FOOL",))
        p = make_player(city=(dungeon, CityCard("RANGER"), CityCard("WIFE")), resources=rich())
        assert PaymentKind.DUNGEON in kinds(payment_options(p, data.card_by_id["FARM"], data))

    def test_the_ranger_cannot_fill_the_second_cell(self, data):
        dungeon = CityCard("DUNGEON", prisoners=("FOOL",))
        p = make_player(city=(dungeon, CityCard("RANGER")), resources=rich())
        assert PaymentKind.DUNGEON not in kinds(payment_options(p, data.card_by_id["FARM"], data))

    def test_the_ranger_can_fill_the_first_cell(self, data):
        p = make_player(city=city_of("DUNGEON", "RANGER"), resources=rich())
        assert PaymentKind.DUNGEON in kinds(payment_options(p, data.card_by_id["FARM"], data))

    def test_full_two_cell_dungeon_offers_nothing(self, data):
        dungeon = CityCard("DUNGEON", prisoners=("FOOL", "BARD"))
        p = make_player(city=(dungeon, CityCard("RANGER")), resources=rich())
        assert PaymentKind.DUNGEON not in kinds(payment_options(p, data.card_by_id["FARM"], data))


class TestNeverCombined:
    def test_every_option_uses_a_single_ability(self, data):
        city = city_of("CRANE", "INNKEEPER", "JUDGE", "DUNGEON", "FOOL", "MINE", "MINER_MOLE")
        p = make_player(city=city, resources=rich())
        for card_id in ("FARM", "KING", "CASTLE", "MINER_MOLE"):
            for o in payment_options(p, data.card_by_id[card_id], data):
                used = [x for x in (o.use_card, o.tuck) if x]
                assert len(used) <= (2 if o.kind is PaymentKind.DUNGEON else 1)


class TestDiscountAndFree:
    def test_discount_reduces_by_the_amount(self, data):
        p = make_player(resources=Resources(berry=3))
        opts = discount_options(p, data.card_by_id["KING"], 3)
        assert opts == [Payment(PaymentKind.DISCOUNT, Resources(berry=3))]

    def test_discount_options_are_filtered_by_affordability(self, data):
        p = make_player()
        assert discount_options(p, data.card_by_id["KING"], 3) == []

    def test_free_payment_costs_nothing(self):
        assert free_payment() == Payment(PaymentKind.FREE, Resources())


class TestSettle:
    def test_base_payment_spends_resources(self):
        p = make_player(resources=Resources(twig=3))
        q, discarded = settle_payment(p, Payment(PaymentKind.BASE, Resources(twig=2)))
        assert q.resources.twig == 1 and discarded == ()
        assert p.resources.twig == 3

    def test_paired_payment_marks_the_card_occupied(self):
        p = make_player(city=city_of("MINE"))
        q, _ = settle_payment(p, Payment(PaymentKind.PAIRED, Resources(), use_card="MINE"))
        assert q.city[0].occupied and not p.city[0].occupied

    def test_crane_is_removed_and_discarded(self):
        p = make_player(city=city_of("CRANE", "FARM"))
        q, discarded = settle_payment(p, Payment(PaymentKind.CRANE, Resources(), use_card="CRANE"))
        assert [c.card_id for c in q.city] == ["FARM"] and discarded == ("CRANE",)

    def test_dungeon_moves_the_critter_under_the_dungeon(self):
        p = make_player(city=city_of("DUNGEON", "FOOL"))
        q, discarded = settle_payment(p, Payment(PaymentKind.DUNGEON, Resources(), use_card="DUNGEON", tuck="FOOL"))
        assert [c.card_id for c in q.city] == ["DUNGEON"]
        assert q.city[0].prisoners == ("FOOL",) and discarded == ()

    def test_cannot_pay_more_than_held(self):
        with pytest.raises(ValueError):
            settle_payment(make_player(), Payment(PaymentKind.BASE, Resources(twig=1)))


class TestEvertree:
    def test_any_critter_may_occupy_an_unoccupied_evertree(self, data):
        p = make_player(city=city_of("EVERTREE"))
        opts = [o for o in payment_options(p, data.card_by_id["SHOPKEEPER"], data) if o.kind is PaymentKind.PAIRED]
        assert opts == [Payment(PaymentKind.PAIRED, Resources(), use_card="EVERTREE")]
        after, _ = settle_payment(p, opts[0])
        assert after.city[0].occupied

    def test_an_occupied_evertree_and_a_construction_get_nothing(self, data):
        occupied = make_player(city=city_of("EVERTREE", occupied=True))
        assert PaymentKind.PAIRED not in kinds(payment_options(occupied, data.card_by_id["SHOPKEEPER"], data))
        free = make_player(city=city_of("EVERTREE"), resources=rich())
        assert PaymentKind.PAIRED not in kinds(payment_options(free, data.card_by_id["FARM"], data))

    def test_a_critter_with_its_own_pair_may_use_either(self, data):
        p = make_player(city=city_of("EVERTREE", "CASTLE"))
        used = [o.use_card for o in payment_options(p, data.card_by_id["KING"], data) if o.kind is PaymentKind.PAIRED]
        assert used == ["CASTLE", "EVERTREE"]
