from dataclasses import replace

import pytest

from src.game.actions import ClaimEvent
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.errors import IllegalActionError
from src.game.scoring import events_points
from src.game.state import CityCard, Resources
from tests.helpers import choose, city_of, make_state, options_now


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def claim(state, data, event_id):
    return apply_action(state, ClaimEvent(event_id), data)


def claims(state, data):
    return {a.event_id for a in legal_actions(state, data) if isinstance(a, ClaimEvent)}


def with_special(data, event_id, **fields):
    state = make_state(data, **fields)
    return replace(state, special_events=(event_id,) + tuple(e for e in state.special_events if e != event_id)[:3])


class TestClaiming:
    def test_basic_event_needs_its_cards(self, data):
        state = make_state(data, p0=dict(city=city_of("FARM", "MINE", "MINER_MOLE", "BARGE_TOAD")))
        assert "BASIC_FOUR_PRODUCTION" in claims(state, data)
        short = make_state(data, p0=dict(city=city_of("FARM", "MINE", "MINER_MOLE", "CHAPEL")))
        assert "BASIC_FOUR_PRODUCTION" not in claims(short, data)

    def test_grand_tour_is_three_destination_cards(self, data):
        state = make_state(data, p0=dict(city=city_of("CHAPEL", "INN", "QUEEN")))
        assert "BASIC_THREE_DESTINATION" in claims(state, data)

    def test_claiming_takes_a_worker_and_the_event_and_scores_its_points(self, data):
        state = make_state(data, p0=dict(city=city_of("CHAPEL", "INN", "QUEEN")))
        after = claim(state, data, "BASIC_THREE_DESTINATION")
        assert after.event_owner("BASIC_THREE_DESTINATION") == 0
        assert after.player(0).events == ("BASIC_THREE_DESTINATION",)
        assert after.player(0).deployed == ("BASIC_THREE_DESTINATION",)
        assert events_points(after, 0, data) == 3
        assert after.current_player == 1

    def test_only_one_player_may_claim_each_event(self, data):
        city = city_of("CHAPEL", "INN", "QUEEN")
        state = make_state(data, p0=dict(city=city), p1=dict(city=city))
        state = claim(state, data, "BASIC_THREE_DESTINATION")
        assert "BASIC_THREE_DESTINATION" not in claims(state, data)
        with pytest.raises(IllegalActionError):
            claim(state, data, "BASIC_THREE_DESTINATION")

    def test_needs_a_free_worker(self, data):
        state = make_state(data, p0=dict(city=city_of("CHAPEL", "INN", "QUEEN"), deployed=("A", "B")))
        assert not claims(state, data)

    def test_an_event_stays_when_its_cards_leave_the_city(self, data):
        state = make_state(data, p0=dict(city=city_of("CHAPEL", "INN", "QUEEN")))
        after = claim(state, data, "BASIC_THREE_DESTINATION")
        assert after.player(0).events  # nothing removes it

    def test_only_dealt_special_events_are_offered(self, data):
        state = with_special(data, "SPECIAL_TAX_RELIEF", p0=dict(city=city_of("JUDGE", "QUEEN")))
        assert "SPECIAL_TAX_RELIEF" in claims(state, data)
        other = replace(state, special_events=tuple(e for e in state.special_events if e != "SPECIAL_TAX_RELIEF"))
        assert "SPECIAL_TAX_RELIEF" not in claims(other, data)

    def test_everdell_games_needs_two_of_each_type(self, data):
        city = city_of("FARM", "MINE", "WANDERER", "SHEPHERD", "CHAPEL", "INN",
                       "HISTORIAN", "SHOPKEEPER", "KING", "WIFE")
        state = with_special(data, "SPECIAL_THE_EVERDELL_GAMES", p0=dict(city=city))
        assert "SPECIAL_THE_EVERDELL_GAMES" in claims(state, data)
        after = claim(state, data, "SPECIAL_THE_EVERDELL_GAMES")
        assert events_points(after, 0, data) == 9


class TestRewards:
    def test_tax_relief_activates_production(self, data):
        state = with_special(data, "SPECIAL_TAX_RELIEF", p0=dict(city=city_of("JUDGE", "QUEEN", "FARM")))
        after = claim(state, data, "SPECIAL_TAX_RELIEF")
        assert after.player(0).resources.berry == 1 and events_points(after, 0, data) == 3

    def test_croak_wart_cure_costs_two_berries_and_two_city_cards(self, data):
        city = city_of("UNDERTAKER", "BARGE_TOAD", "FARM", "MINE")
        state = with_special(data, "SPECIAL_CROAK_WART_CURE", p0=dict(city=city, resources=Resources(berry=3)))
        after = claim(state, data, "SPECIAL_CROAK_WART_CURE")
        after = choose(after, data, "FARM")
        after = choose(after, data, "MINE")
        assert after.player(0).resources.berry == 1 and len(after.player(0).city) == 2
        assert events_points(after, 0, data) == 6

    def test_croak_wart_cure_needs_two_berries(self, data):
        city = city_of("UNDERTAKER", "BARGE_TOAD", "FARM")
        state = with_special(data, "SPECIAL_CROAK_WART_CURE", p0=dict(city=city, resources=Resources(berry=1)))
        assert "SPECIAL_CROAK_WART_CURE" not in claims(state, data)

    def test_fireworks_places_twigs_for_two_points_each(self, data):
        state = with_special(data, "SPECIAL_AN_EVENING_OF_FIREWORKS",
                             p0=dict(city=city_of("LOOKOUT", "MINER_MOLE"), resources=Resources(twig=5)))
        after = claim(state, data, "SPECIAL_AN_EVENING_OF_FIREWORKS")
        after = choose(after, data, "twig")
        after = choose(after, data, "twig")
        after = choose(after, data, ("done",))
        assert after.player(0).resources.twig == 3 and after.player(0).event_points == 4

    def test_fireworks_stops_after_three(self, data):
        state = with_special(data, "SPECIAL_AN_EVENING_OF_FIREWORKS",
                             p0=dict(city=city_of("LOOKOUT", "MINER_MOLE"), resources=Resources(twig=9)))
        after = claim(state, data, "SPECIAL_AN_EVENING_OF_FIREWORKS")
        for _ in range(3):
            after = choose(after, data, "twig")
        assert after.pending == () and after.player(0).event_points == 6

    def test_under_new_management_scores_by_resource(self, data):
        state = with_special(data, "SPECIAL_UNDER_NEW_MANAGEMENT",
                             p0=dict(city=city_of("PEDDLER", "GENERAL_STORE"), resources=Resources(twig=1, resin=1)))
        after = claim(state, data, "SPECIAL_UNDER_NEW_MANAGEMENT")
        after = choose(after, data, "twig")
        after = choose(after, data, "resin")
        assert after.player(0).event_points == 3 and after.player(0).resources == Resources()

    def test_marketing_plan_gives_resources_to_the_opponent(self, data):
        state = with_special(data, "SPECIAL_A_BRILLIANT_MARKETING_PLAN",
                             p0=dict(city=city_of("SHOPKEEPER", "POST_OFFICE"), resources=Resources(twig=2, berry=2)))
        after = claim(state, data, "SPECIAL_A_BRILLIANT_MARKETING_PLAN")
        after = choose(after, data, "twig")
        after = choose(after, data, ("done",))
        assert after.player(1).resources == Resources(twig=1) and after.player(0).event_points == 2

    def test_acorn_thieves_tucks_critters_from_the_city(self, data):
        state = with_special(data, "SPECIAL_CAPTURE_OF_THE_ACORN_THIEVES",
                             p0=dict(city=city_of("COURTHOUSE", "RANGER", "WANDERER", "HUSBAND")))
        after = claim(state, data, "SPECIAL_CAPTURE_OF_THE_ACORN_THIEVES")
        after = choose(after, data, "WANDERER")
        after = choose(after, data, "HUSBAND")
        assert after.player(0).event_points == 6 and after.player(0).tucked == ("WANDERER", "HUSBAND")
        assert "WANDERER" not in after.discard
        assert [c.card_id for c in after.player(0).city] == ["COURTHOUSE", "RANGER"]

    def test_graduation_tucks_critters_from_the_hand(self, data):
        state = with_special(data, "SPECIAL_GRADUATION_OF_SCHOLARS",
                             p0=dict(city=city_of("TEACHER", "UNIVERSITY"), hand=("WANDERER", "FARM", "WIFE")))
        after = claim(state, data, "SPECIAL_GRADUATION_OF_SCHOLARS")
        after = choose(after, data, "WANDERER")
        after = choose(after, data, "WIFE")
        assert after.player(0).event_points == 4 and after.player(0).hand == ("FARM",)

    def test_ancient_scrolls_keeps_or_tucks_each_revealed_card(self, data):
        state = with_special(data, "SPECIAL_ANCIENT_SCROLLS_DISCOVERED", p0=dict(city=city_of("HISTORIAN", "RUINS")),
                             deck=("FARM", "MINE", "KING", "WIFE", "BARD", "QUEEN"))
        after = claim(state, data, "SPECIAL_ANCIENT_SCROLLS_DISCOVERED")
        for _ in range(4):
            after = choose(after, data, ("tuck", options_now(after, data)[0][1]))
        after = choose(after, data, options_now(after, data)[0])
        assert after.player(0).event_points == 4 and len(after.player(0).tucked) == 4
        assert len(after.player(0).hand) == 1 and after.discard == ()

    def test_wee_run_city_brings_a_worker_home(self, data):
        state = with_special(data, "SPECIAL_A_WEE_RUN_CITY",
                             p0=dict(city=city_of("CHIP_SWEEP", "CLOCK_TOWER"), workers_total=3,
                                     deployed=("BASIC_THREE_TWIGS",)))
        after = claim(state, data, "SPECIAL_A_WEE_RUN_CITY")
        after = choose(after, data, "BASIC_THREE_TWIGS")
        assert after.player(0).deployed == ("SPECIAL_A_WEE_RUN_CITY",) and events_points(after, 0, data) == 4

    def test_chapel_ceiling_draws_and_gains_per_token(self, data):
        chapel = CityCard("CHAPEL", tokens=2)
        state = with_special(data, "SPECIAL_PRISTINE_CHAPEL_CEILING", p0=dict(city=(CityCard("WOODCARVER"), chapel)),
                             deck=("FARM",) * 4)
        after = claim(state, data, "SPECIAL_PRISTINE_CHAPEL_CEILING")
        after = choose(after, data, "twig")
        after = choose(after, data, "berry")
        assert len(after.player(0).hand) == 2 and after.player(0).resources == Resources(twig=1, berry=1)
        assert events_points(after, 0, data) == 4


class TestCountedEvents:
    def event_state(self, data, event_id, city, **p0):
        state = with_special(data, event_id, p0=dict(city=city, events=(event_id,), **p0))
        return state

    def test_remembering_the_fallen_counts_buried_workers(self, data):
        state = self.event_state(data, "SPECIAL_REMEMBERING_THE_FALLEN", (CityCard("CEMETERY", workers=2),))
        assert events_points(state, 0, data) == 6

    def test_path_of_the_pilgrims_counts_monastery_workers(self, data):
        state = self.event_state(data, "SPECIAL_PATH_OF_THE_PILGRIMS", (CityCard("MONASTERY", workers=1),))
        assert events_points(state, 0, data) == 3

    def test_ministering_counts_prisoners(self, data):
        state = self.event_state(data, "SPECIAL_MINISTERING_TO_MISCREANTS", (CityCard("DUNGEON", prisoners=("FOOL", "BARD")),))
        assert events_points(state, 0, data) == 6

    def test_flying_doctor_counts_pairs_in_every_city(self, data):
        state = self.event_state(data, "SPECIAL_FLYING_DOCTOR_SERVICE", city_of("WIFE", "HUSBAND"))
        state = state.with_player(replace(state.player(1), city=city_of("WIFE", "HUSBAND")))
        assert events_points(state, 0, data) == 6

    def test_chapel_ceiling_scores_chapel_tokens(self, data):
        state = self.event_state(data, "SPECIAL_PRISTINE_CHAPEL_CEILING", (CityCard("CHAPEL", tokens=3),))
        assert events_points(state, 0, data) == 6
