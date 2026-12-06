import shutil
from collections import Counter
from pathlib import Path

import pytest

from src.game.data_loader import DEFAULT_DATA_DIR, GameDataLoader
from src.game.types import (
    CardCategory, CardKind, EventKind, LocationKind, Occupancy, Resource,
)


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


class TestCards:
    def test_deck_has_128_cards_from_48_definitions(self, data):
        assert len(data.cards) == 48
        assert len(data.deck_card_ids()) == 128

    def test_kind_split_is_even(self, data):
        kinds = Counter(c.kind for c in data.cards)
        assert kinds[CardKind.CRITTER] == 24
        assert kinds[CardKind.CONSTRUCTION] == 24

    def test_copies_by_category(self, data):
        copies = Counter()
        for c in data.cards:
            copies[c.category] += c.copies
        assert copies == {
            CardCategory.PRODUCTION: 52, CardCategory.PROSPERITY: 18,
            CardCategory.DESTINATION: 18, CardCategory.GOVERNANCE: 21,
            CardCategory.TRAVELER: 19,
        }

    def test_farm_pairs_with_husband_and_wife(self, data):
        assert data.card_by_id["FARM"].pair == "HUSBAND_WIFE"
        assert data.card_by_id["HUSBAND"].pair == "FARM"
        assert data.card_by_id["WIFE"].pair == "FARM"

    def test_costs_and_points(self, data):
        farm = data.card_by_id["FARM"]
        assert dict(farm.cost) == {Resource.TWIG: 2, Resource.RESIN: 1}
        assert farm.base_points == 1 and farm.copies == 8 and not farm.unique
        assert data.card_by_id["FOOL"].base_points == -2
        assert data.card_by_id["KING"].cost_of(Resource.BERRY) == 6
        assert data.card_by_id["RUINS"].total_cost == 0

    def test_every_pair_target_exists(self, data):
        for c in data.cards:
            assert c.pair in data.card_by_id or c.pair in ("", "HUSBAND_WIFE")

    def test_cemetery_is_spelled_correctly(self, data):
        assert "CEMETERY" in data.card_by_id and "CEMETARY" not in data.card_by_id


class TestLocations:
    def test_counts_by_kind(self, data):
        assert len(data.locations_of(LocationKind.BASIC)) == 8
        assert len(data.locations_of(LocationKind.FOREST)) == 11
        assert len(data.locations_of(LocationKind.HAVEN)) == 1
        assert len(data.locations_of(LocationKind.JOURNEY)) == 4

    def test_journeys_are_autumn_only_with_cost_equal_to_points(self, data):
        costs = sorted(j.journey_cost for j in data.locations_of(LocationKind.JOURNEY))
        assert costs == [2, 3, 4, 5]
        assert all(j.autumn_only for j in data.locations_of(LocationKind.JOURNEY))

    def test_journey_two_is_shared_others_exclusive(self, data):
        occ = {j.location_id: j.occupancy for j in data.locations_of(LocationKind.JOURNEY)}
        assert occ["JOURNEY_TWO"] is Occupancy.SHARED
        assert occ["JOURNEY_FIVE"] is Occupancy.EXCLUSIVE

    def test_basic_location_rewards(self, data):
        loc = {l.location_id: l for l in data.locations}
        assert dict(loc["BASIC_THREE_TWIGS"].gains) == {Resource.TWIG: 3}
        assert loc["BASIC_TWO_CARDS_AND_ONE_VP"].gain_card == 2
        assert loc["BASIC_TWO_CARDS_AND_ONE_VP"].gain_vp == 1
        assert loc["BASIC_THREE_TWIGS"].occupancy is Occupancy.EXCLUSIVE

    def test_forest_locations_use_forest_occupancy(self, data):
        assert all(
            l.occupancy is Occupancy.FOREST for l in data.locations_of(LocationKind.FOREST)
        )

    def test_location_ids_are_unique(self, data):
        ids = [l.location_id for l in data.locations]
        assert len(ids) == len(set(ids))


class TestEvents:
    def test_four_basic_and_sixteen_special(self, data):
        assert len(data.events_of(EventKind.BASIC)) == 4
        assert len(data.events_of(EventKind.SPECIAL)) == 16

    def test_basic_events_are_three_points(self, data):
        assert {e.points for e in data.events_of(EventKind.BASIC)} == {3}

    def test_everdell_games_requires_two_of_each_category(self, data):
        games = next(e for e in data.events if e.event_id == "SPECIAL_THE_EVERDELL_GAMES")
        assert games.points == 9
        assert sorted(n for _, n in games.req_categories) == [2, 2, 2, 2, 2]
        assert {c for c, _ in games.req_categories} == set(CardCategory)

    def test_card_pair_events_require_two_known_cards(self, data):
        pairs = [e for e in data.events_of(EventKind.SPECIAL) if e.req_cards]
        assert len(pairs) == 15
        assert all(len(e.req_cards) == 2 for e in pairs)
        assert all(cid in data.card_by_id for e in pairs for cid in e.req_cards)


class TestErrors:
    def test_missing_file_raises_file_not_found(self, tmp_path):
        with pytest.raises(FileNotFoundError, match="cards.csv"):
            GameDataLoader(tmp_path).cards

    def _copy_data(self, tmp_path: Path) -> Path:
        dest = tmp_path / "data"
        shutil.copytree(DEFAULT_DATA_DIR, dest)
        return dest

    def test_bad_enum_value_raises_value_error_with_location(self, tmp_path):
        dest = self._copy_data(tmp_path)
        path = dest / "cards.csv"
        path.write_text(path.read_text(encoding="utf-8").replace(",prosperity,", ",purple,", 1), encoding="utf-8")
        with pytest.raises(ValueError, match="CardCategory.*purple"):
            GameDataLoader(dest).cards

    def test_bad_integer_raises_value_error(self, tmp_path):
        dest = self._copy_data(tmp_path)
        path = dest / "locations.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("BASIC_THREE_TWIGS,Three Twigs,basic,exclusive,3", "BASIC_THREE_TWIGS,Three Twigs,basic,exclusive,x", 1), encoding="utf-8")
        with pytest.raises(ValueError, match="integer"):
            GameDataLoader(dest).locations

    def test_unknown_event_card_raises_value_error(self, tmp_path):
        dest = self._copy_data(tmp_path)
        path = dest / "events.csv"
        path.write_text(path.read_text(encoding="utf-8").replace("SHOPKEEPER|POST_OFFICE", "SHOPKEEPER|NOT_A_CARD", 1), encoding="utf-8")
        with pytest.raises(ValueError, match="NOT_A_CARD"):
            GameDataLoader(dest).events
