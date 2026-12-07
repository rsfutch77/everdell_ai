import pytest

from src.game.data_loader import GameDataLoader
from src.game.scoring import (
    base_points, final_score, prosperity_bonus, rank_players, score_breakdown, token_points, winners,
)
from src.game.state import CityCard, Resources
from tests.helpers import city_of, make_player, make_state


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def bonus(data, *cards, **fields) -> int:
    return prosperity_bonus(make_player(city=city_of(*cards), **fields), data)


class TestBasePoints:
    def test_sums_printed_points_including_a_negative_fool(self, data):
        assert base_points(make_player(city=city_of("FARM", "KING", "FOOL")), data) == 1 + 4 - 2

    def test_empty_city_scores_nothing(self, data):
        assert base_points(make_player(), data) == 0

    def test_a_tucked_prisoner_does_not_score(self, data):
        dungeon = CityCard("DUNGEON", prisoners=("KING",))
        assert base_points(make_player(city=(dungeon,)), data) == 0


class TestTokens:
    def test_counts_tokens_held_and_tokens_on_cards(self):
        p = make_player(city=(CityCard("CHAPEL", tokens=2), CityCard("CLOCK_TOWER", tokens=3)), point_tokens=4)
        assert token_points(p) == 9


class TestProsperity:
    def test_architect_is_one_per_resin_and_pebble_up_to_six(self, data):
        assert bonus(data, "ARCHITECT", resources=Resources(resin=2, pebble=1, twig=9)) == 3
        assert bonus(data, "ARCHITECT", resources=Resources(resin=5, pebble=5)) == 6

    def test_castle_counts_common_constructions(self, data):
        assert bonus(data, "CASTLE", "FARM", "MINE", "CHAPEL", "WANDERER") == 2  # the Unique Chapel does not count

    def test_evertree_counts_prosperity_cards_including_itself(self, data):
        assert bonus(data, "EVERTREE", "KING", "WIFE", "FARM") == 3

    def test_palace_counts_unique_constructions_including_itself(self, data):
        assert bonus(data, "PALACE", "CHAPEL", "FARM", "WANDERER") == 2  # Palace and Chapel

    def test_school_counts_common_critters(self, data):
        assert bonus(data, "SCHOOL", "HUSBAND", "WANDERER", "KING") == 2

    def test_theatre_counts_unique_critters(self, data):
        assert bonus(data, "THEATRE", "KING", "QUEEN", "WANDERER") == 2

    def test_king_scores_events_by_kind(self, data):
        events = ("BASIC_FOUR_PRODUCTION", "SPECIAL_TAX_RELIEF", "SPECIAL_CROAK_WART_CURE")
        assert bonus(data, "KING", events=events) == 1 + 2 + 2

    def test_wife_is_worth_three_only_when_paired(self, data):
        assert bonus(data, "WIFE") == 0
        assert bonus(data, "WIFE", "HUSBAND") == 3
        assert bonus(data, "WIFE", "WIFE", "HUSBAND") == 3
        assert bonus(data, "WIFE", "WIFE", "HUSBAND", "HUSBAND") == 6

    def test_cards_without_a_bonus_score_nothing(self, data):
        assert bonus(data, "FARM", "MINE", "FOOL") == 0

    def test_rulebook_example_prosperity_total(self, data):
        # The rulebook's scoring example: Wife 3, Architect 2, King 5 gives 10 prosperity points.
        events = ("SPECIAL_PERFORMER_IN_RESIDENCE", "SPECIAL_MINISTERING_TO_MISCREANTS", "BASIC_FOUR_PRODUCTION")
        player = make_player(city=city_of("WIFE", "HUSBAND", "ARCHITECT", "KING"),
                             resources=Resources(resin=1, pebble=1), events=events)
        assert prosperity_bonus(player, data) == 3 + 2 + (2 + 2 + 1)


class TestFinalScore:
    def test_hand_scored_example_game(self, data):
        # Cards 2+2+2+4 = 10, 3 point tokens, prosperity 3+2+5 = 10,
        # events: Four Production prints 3 and the Performer holds 4 placed points.
        events = ("SPECIAL_PERFORMER_IN_RESIDENCE", "SPECIAL_MINISTERING_TO_MISCREANTS", "BASIC_FOUR_PRODUCTION")
        state = make_state(data, p0=dict(
            city=city_of("WIFE", "HUSBAND", "ARCHITECT", "KING"), resources=Resources(resin=1, pebble=1),
            point_tokens=3, events=events, event_points=4))
        assert score_breakdown(state, 0, data) == {"cards": 10, "tokens": 3, "journey": 0, "prosperity": 10, "events": 7}
        assert final_score(state, 0, data) == 30

    def test_tokens_on_cards_count(self, data):
        state = make_state(data, p0=dict(city=(CityCard("CLOCK_TOWER", tokens=2),), point_tokens=1))
        assert score_breakdown(state, 0, data)["tokens"] == 3

    def test_dynamic_event_points_follow_the_city(self, data):
        state = make_state(data, p0=dict(
            city=(CityCard("CEMETERY", workers=2),), events=("SPECIAL_REMEMBERING_THE_FALLEN",)))
        assert score_breakdown(state, 0, data)["events"] == 6


class TestRanking:
    def test_higher_score_wins(self, data):
        state = make_state(data, p0=dict(point_tokens=1), p1=dict(point_tokens=5))
        assert rank_players(state, data) == [1, 0] and winners(state, data) == [1]

    def test_tie_goes_to_most_events(self, data):
        state = make_state(data, p0=dict(point_tokens=3), p1=dict(point_tokens=0, events=("BASIC_FOUR_PRODUCTION",)))
        assert final_score(state, 0, data) == final_score(state, 1, data)
        assert winners(state, data) == [1]

    def test_then_most_leftover_resources(self, data):
        state = make_state(data, p0=dict(point_tokens=2, resources=Resources(twig=1)),
                           p1=dict(point_tokens=2, resources=Resources(twig=2, berry=1)))
        assert winners(state, data) == [1]

    def test_full_tie_is_shared(self, data):
        state = make_state(data)
        assert winners(state, data) == [0, 1]
