import pytest

from src.game.city import add_to_city, can_add, pairs, remove_from_city, spaces_used
from src.game.data_loader import GameDataLoader
from tests.helpers import city_of, make_player


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def filler(n: int) -> tuple:
    """n spaces of Common cards that are not Husband, Wife or Wanderer."""
    return city_of(*["FARM"] * n)


class TestSpaces:
    def test_each_card_takes_one_space(self):
        assert spaces_used(city_of("FARM", "MINE", "KING")) == 3

    def test_wanderer_takes_no_space(self):
        assert spaces_used(city_of("FARM", "WANDERER", "WANDERER")) == 1

    def test_husband_and_wife_share_one_space(self):
        assert spaces_used(city_of("HUSBAND", "WIFE")) == 1
        assert pairs(city_of("HUSBAND", "WIFE")) == 1

    def test_unpaired_husband_or_wife_takes_a_space(self):
        assert spaces_used(city_of("HUSBAND")) == 1
        assert spaces_used(city_of("HUSBAND", "HUSBAND", "WIFE")) == 2

    def test_pairs_are_one_husband_per_wife(self):
        assert pairs(city_of("HUSBAND", "HUSBAND", "WIFE", "WIFE", "WIFE")) == 2


class TestCanAdd:
    def test_city_holds_fifteen_spaces(self, data):
        assert can_add(filler(14), data.card_by_id["MINE"])
        assert not can_add(filler(15), data.card_by_id["MINE"])

    def test_wanderer_fits_in_a_full_city(self, data):
        assert can_add(filler(15), data.card_by_id["WANDERER"])

    def test_husband_completing_a_pair_fits_in_a_full_city(self, data):
        city = filler(14) + city_of("WIFE")
        assert spaces_used(city) == 15
        assert can_add(city, data.card_by_id["HUSBAND"])
        assert not can_add(filler(15), data.card_by_id["HUSBAND"])

    def test_unique_card_cannot_be_added_twice(self, data):
        assert not can_add(city_of("KING"), data.card_by_id["KING"])
        assert can_add(city_of("KING"), data.card_by_id["QUEEN"])

    def test_common_card_can_be_added_repeatedly(self, data):
        assert can_add(city_of("FARM", "FARM"), data.card_by_id["FARM"])


class TestEditing:
    def test_add_returns_a_new_player(self):
        p = make_player()
        q = add_to_city(p, "FARM")
        assert p.city == () and [c.card_id for c in q.city] == ["FARM"]

    def test_remove_prefers_an_unoccupied_copy(self):
        city = city_of("FARM") + city_of("FARM", occupied=True)
        p = remove_from_city(make_player(city=city), "FARM")
        assert [c.occupied for c in p.city] == [True]

    def test_remove_takes_an_occupied_copy_when_it_is_the_only_one(self):
        p = remove_from_city(make_player(city=city_of("FARM", occupied=True)), "FARM")
        assert p.city == ()
