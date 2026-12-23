from dataclasses import replace

import pytest

from src.game.actions import PlaceWorker, PrepareForSeason
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.locations import card_place
from src.game.state import CityCard, Resources
from src.game.types import Season
from tests.helpers import choose, city_of, make_state, options_now, play_base


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def go(state, data, place):
    return apply_action(state, PlaceWorker(place), data)


def places(state, data):
    return {a.location_id for a in legal_actions(state, data) if isinstance(a, PlaceWorker)}


def visit(state, data, owner, card_id):
    return go(state, data, card_place(owner, card_id))


class TestAccess:
    def test_open_destination_in_an_opponent_city_pays_the_owner_a_point(self, data):
        state = make_state(data, p0=dict(city=city_of("POST_OFFICE", "QUEEN")),
                           p1=dict(hand=("FARM", "MINE", "KING")), deck=("WIFE",) * 5)
        state = go(state, data, "BASIC_ONE_BERRY")  # player 0 acts, then player 1
        assert card_place(0, "POST_OFFICE") in places(state, data)
        assert card_place(0, "QUEEN") not in places(state, data)  # only the Inn and Post Office are open
        after = visit(state, data, 0, "POST_OFFICE")
        assert after.player(0).point_tokens == 1

    def test_private_destination_is_closed_to_opponents(self, data):
        state = make_state(data, p0=dict(city=city_of("CHAPEL", "STOREHOUSE", "LOOKOUT")))
        state = go(state, data, "BASIC_ONE_BERRY")
        assert not {p for p in places(state, data) if p.startswith("CARD:0")}

    def test_own_destination_pays_nobody(self, data):
        state = make_state(data, p0=dict(city=city_of("CHAPEL")), deck=("FARM",) * 4)
        after = visit(state, data, 0, "CHAPEL")
        assert after.player(1).point_tokens == 0

    def test_one_worker_per_card(self, data):
        state = make_state(data, p0=dict(city=city_of("CHAPEL")), deck=("FARM",) * 4)
        state = visit(state, data, 0, "CHAPEL")
        state = go(state, data, "BASIC_ONE_BERRY")
        assert card_place(0, "CHAPEL") not in places(state, data)


class TestChapel:
    def test_adds_a_token_and_draws_two_per_token(self, data):
        state = make_state(data, p0=dict(city=(CityCard("CHAPEL", tokens=1),)), deck=("FARM",) * 6)
        after = visit(state, data, 0, "CHAPEL")
        assert after.player(0).city[0].tokens == 2 and len(after.player(0).hand) == 4


class TestCemetery:
    def test_reveals_four_plays_one_free_and_discards_the_rest(self, data):
        state = make_state(data, p0=dict(city=city_of("CEMETERY")), deck=("FARM", "MINE", "KING", "WIFE", "BARD"))
        after = visit(state, data, 0, "CEMETERY")
        assert after.pending[0].kind == "CEMETERY_PLAY"  # only the deck has cards, so the source is automatic
        play = [o for o in options_now(after, data) if o[0] == "play"]
        assert {o[1] for o in play} == {"FARM", "MINE", "KING", "WIFE"}
        after = choose(after, data, next(o for o in play if o[1] == "FARM"))
        assert [c.card_id for c in after.player(0).city][-1] == "FARM"
        assert sorted(after.discard) == ["KING", "MINE", "WIFE"]

    def test_the_worker_stays_and_a_second_needs_an_undertaker(self, data):
        state = make_state(data, p0=dict(city=city_of("CEMETERY"), workers_total=4), deck=("RUINS",) * 8)
        after = visit(state, data, 0, "CEMETERY")
        while after.pending:
            options = options_now(after, data)
            after = choose(after, data, ("none",) if ("none",) in options else options[0])
        assert after.player(0).city[0].workers == 1 and after.player(0).deployed == ()
        assert after.player(0).workers_available == 3
        again = replace(after, current_player=0)
        assert card_place(0, "CEMETERY") not in places(again, data)
        with_undertaker = again.with_player(replace(again.player(0), city=city_of("CEMETERY", "UNDERTAKER")))
        with_undertaker = with_undertaker.with_player(replace(
            with_undertaker.player(0), city=(CityCard("CEMETERY", workers=1), CityCard("UNDERTAKER"))))
        assert card_place(0, "CEMETERY") in places(with_undertaker, data)


class TestInnAndQueen:
    def test_inn_plays_a_meadow_card_for_three_less(self, data):
        meadow = ("FARM",) + ("KING",) * 7
        state = make_state(data, p0=dict(city=city_of("INN"), resources=Resources(twig=2, resin=1)),
                           meadow=meadow, deck=("WIFE",) * 4)
        after = visit(state, data, 0, "INN")  # only the Farm is affordable, so it is played at once
        assert [c.card_id for c in after.player(0).city] == ["INN", "FARM"]
        assert after.player(0).resources == Resources(twig=2, resin=1, berry=1)  # the discount paid the whole cost
        assert len(after.meadow) == 8

    def test_queen_plays_a_cheap_card_for_free(self, data):
        state = make_state(data, p0=dict(city=city_of("QUEEN"), hand=("FARM", "KING")))
        after = visit(state, data, 0, "QUEEN")  # only the Farm qualifies, so it is played at once
        assert [c.card_id for c in after.player(0).city] == ["QUEEN", "FARM"]
        assert after.player(0).resources == Resources(berry=1)  # nothing paid; the Farm produced a berry
        assert after.player(0).hand == ("KING",)  # the King is worth 4 base points


class TestLookout:
    def test_copies_a_basic_location(self, data):
        state = make_state(data, p0=dict(city=city_of("LOOKOUT")))
        after = visit(state, data, 0, "LOOKOUT")
        assert "BASIC_THREE_TWIGS" in options_now(after, data)
        after = choose(after, data, "BASIC_THREE_TWIGS")
        assert after.player(0).resources.twig == 3


class TestMonastery:
    def test_gives_two_resources_for_four_points_and_keeps_the_worker(self, data):
        state = make_state(data, p0=dict(city=city_of("MONASTERY"), resources=Resources(twig=1, berry=1)))
        after = visit(state, data, 0, "MONASTERY")
        after = choose(after, data, "twig")  # the last resource is the only option and goes automatically
        assert after.player(0).resources == Resources() and after.player(0).point_tokens == 4
        assert after.player(1).resources.total == 2 and after.player(0).city[0].workers == 1

    def test_needs_two_resources(self, data):
        state = make_state(data, p0=dict(city=city_of("MONASTERY"), resources=Resources(twig=1)))
        assert card_place(0, "MONASTERY") not in places(state, data)


class TestPostOffice:
    def test_gives_two_cards_discards_and_refills_the_hand(self, data):
        state = make_state(data, p0=dict(city=city_of("POST_OFFICE"), hand=("FARM", "MINE", "KING", "WIFE")),
                           deck=("BARD",) * 10)
        after = visit(state, data, 0, "POST_OFFICE")
        after = choose(after, data, "FARM")
        after = choose(after, data, "MINE")
        assert len(after.player(1).hand) == 2
        after = choose(after, data, "KING")
        after = choose(after, data, ("done",))
        assert len(after.player(0).hand) == 8 and "KING" in after.discard

    def test_needs_two_cards_in_hand(self, data):
        state = make_state(data, p0=dict(city=city_of("POST_OFFICE"), hand=("FARM",)))
        assert card_place(0, "POST_OFFICE") not in places(state, data)


class TestStorehouse:
    def test_takes_everything_stored(self, data):
        store = CityCard("STOREHOUSE", stored=Resources(twig=3, berry=2))
        state = make_state(data, p0=dict(city=(store,)))
        after = visit(state, data, 0, "STOREHOUSE")
        assert after.player(0).resources == Resources(twig=3, berry=2)
        assert after.player(0).city[0].stored == Resources()


class TestUniversity:
    def test_discards_a_card_for_its_cost_plus_one_resource_and_a_point(self, data):
        state = make_state(data, p0=dict(city=city_of("UNIVERSITY", "FARM")))
        after = visit(state, data, 0, "UNIVERSITY")
        after = choose(after, data, "berry")
        assert [c.card_id for c in after.player(0).city] == ["UNIVERSITY"]
        assert after.player(0).resources == Resources(twig=2, resin=1, berry=1)
        assert after.player(0).point_tokens == 1 and after.discard == ("FARM",)

    def test_not_offered_without_a_target(self, data):
        state = make_state(data, p0=dict(city=city_of("UNIVERSITY")))
        assert card_place(0, "UNIVERSITY") not in places(state, data)

    def test_a_worker_on_the_discarded_card_moves_to_the_university(self, data):
        state = make_state(data, p0=dict(city=city_of("UNIVERSITY", "CHAPEL"), workers_total=3,
                                         deployed=(card_place(0, "CHAPEL"),)))
        after = visit(state, data, 0, "UNIVERSITY")  # the Chapel is the only target
        after = choose(after, data, "twig")
        assert after.player(0).deployed == (card_place(0, "UNIVERSITY"),) * 2
        assert after.player(0).workers_available == 1


class TestRanger:
    def test_moves_a_worker_to_a_new_place(self, data):
        state = make_state(data, p0=dict(hand=("RANGER",), resources=Resources(berry=2), deployed=("BASIC_THREE_TWIGS",)))
        after = play_base(state, data, "RANGER")  # one worker to move, so the pick is automatic
        options = options_now(after, data)
        assert "BASIC_THREE_TWIGS" not in options and "BASIC_TWO_RESIN" in options
        after = choose(after, data, "BASIC_TWO_RESIN")
        assert after.player(0).deployed == ("BASIC_TWO_RESIN",)
        assert after.player(0).resources.twig == 0  # the old place is not activated again
        assert after.player(0).resources.resin == 2

    def test_nothing_happens_without_a_deployed_worker(self, data):
        state = make_state(data, p0=dict(hand=("RANGER",), resources=Resources(berry=2)))
        assert play_base(state, data, "RANGER").pending == ()


class TestClockTower:
    def test_returns_a_token_to_activate_a_deployed_location(self, data):
        tower = CityCard("CLOCK_TOWER", tokens=3)
        state = make_state(data, p0=dict(city=(tower,), workers_total=2, deployed=("BASIC_THREE_TWIGS", "BASIC_ONE_BERRY")))
        after = apply_action(state, PrepareForSeason(), data)
        assert (("use", "BASIC_THREE_TWIGS") in options_now(after, data)) and ("skip",) in options_now(after, data)
        after = choose(after, data, ("use", "BASIC_THREE_TWIGS"))
        assert after.player(0).resources.twig == 3 and after.player(0).city[0].tokens == 2
        assert after.player(0).season is Season.SPRING and after.player(0).deployed == ()

    def test_skipping_keeps_the_token(self, data):
        tower = CityCard("CLOCK_TOWER", tokens=3)
        state = make_state(data, p0=dict(city=(tower,), deployed=("BASIC_THREE_TWIGS", "BASIC_ONE_BERRY")))
        after = apply_action(state, PrepareForSeason(), data)
        after = choose(after, data, ("skip",))
        assert after.player(0).city[0].tokens == 3 and after.player(0).season is Season.SPRING

    def test_no_choice_without_tokens_or_a_location(self, data):
        state = make_state(data, p0=dict(city=(CityCard("CLOCK_TOWER", tokens=0),),
                                         deployed=("BASIC_THREE_TWIGS", "BASIC_ONE_BERRY")))
        assert apply_action(state, PrepareForSeason(), data).pending == ()


class TestRangerAndEvents:
    def test_a_worker_may_leave_an_event_and_the_event_stays_claimed(self, data):
        state = make_state(data, p0=dict(hand=("RANGER",), resources=Resources(berry=2),
                                         deployed=("BASIC_THREE_TRAVELER",), events=("BASIC_THREE_TRAVELER",)),
                           claimed_events=(("BASIC_THREE_TRAVELER", 0),))
        after = play_base(state, data, "RANGER")
        assert after.player(0).deployed == ("BASIC_THREE_TRAVELER",)  # the worker stands until its place is chosen
        after = choose(after, data, "BASIC_TWO_RESIN")
        assert after.player(0).deployed == ("BASIC_TWO_RESIN",) and after.player(0).resources.resin == 2
        assert after.player(0).events == ("BASIC_THREE_TRAVELER",)

    def test_a_moved_worker_may_claim_an_event(self, data):
        city = city_of("WANDERER", "WANDERER")
        state = make_state(data, p0=dict(hand=("RANGER",), resources=Resources(berry=2), city=city,
                                         deployed=("BASIC_THREE_TWIGS",)))
        after = play_base(state, data, "RANGER")  # the Ranger is the third Traveler
        assert "BASIC_THREE_TRAVELER" in options_now(after, data)
        after = choose(after, data, "BASIC_THREE_TRAVELER")
        assert after.player(0).deployed == ("BASIC_THREE_TRAVELER",) and after.player(0).events == ("BASIC_THREE_TRAVELER",)
