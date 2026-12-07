import pytest

from src.game.actions import PaymentKind, PlayCard
from src.game.city import spaces_used
from src.game.data_loader import GameDataLoader
from src.game.engine import legal_actions
from src.game.state import CityCard, Resources
from tests.helpers import choose, city_of, make_state, options_now, play_base, rich


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def played(data, card_id, city=(), resources=None, opp=None, hand_extra=(), **fields):
    state = make_state(data, p0=dict(hand=(card_id,) + tuple(hand_extra), city=city,
                                     resources=resources or rich()), p1=opp or {}, **fields)
    return state, play_base(state, data, card_id)


class TestWanderer:
    def test_draws_three_and_takes_no_space(self, data):
        state, after = played(data, "WANDERER", city=city_of("FARM"), deck=("KING", "FARM", "MINE", "WIFE"))
        assert after.player(0).hand == ("KING", "FARM", "MINE")
        assert spaces_used(after.player(0).city) == 1

    def test_cards_past_the_hand_limit_are_discarded(self, data):
        hand = tuple(["FARM"] * 6)
        state, after = played(data, "WANDERER", hand_extra=hand, deck=("KING", "MINE", "WIFE", "BARD"))
        assert len(after.player(0).hand) == 8 and len(after.deck) == 1 and len(after.discard) == len(state.discard) + 1


class TestPostalPigeon:
    def test_offers_revealed_cards_worth_three_points_or_less(self, data):
        state, after = played(data, "POSTAL_PIGEON", deck=("FARM", "KING", "MINE"))
        assert set(options_now(after, data)) == {("play", "FARM", 0), ("none",)}

    def test_playing_one_discards_the_other_and_sets_off_its_effect(self, data):
        state, after = played(data, "POSTAL_PIGEON", deck=("FARM", "KING", "MINE"))
        after = choose(after, data, ("play", "FARM", 0))
        assert [c.card_id for c in after.player(0).city] == ["POSTAL_PIGEON", "FARM"]
        assert after.discard == ("KING",)
        assert after.player(0).resources.berry == rich().berry - 2 + 1  # the Farm produced a berry

    def test_playing_nothing_discards_both(self, data):
        state, after = played(data, "POSTAL_PIGEON", deck=("FARM", "KING", "MINE"))
        after = choose(after, data, ("none",))
        assert set(after.discard) == {"FARM", "KING"}

    def test_a_unique_card_already_in_the_city_is_not_offered(self, data):
        state, after = played(data, "POSTAL_PIGEON", city=city_of("SHOPKEEPER"), deck=("SHOPKEEPER", "KING"))
        assert after.pending == ()  # only "none" remains, taken automatically
        assert set(after.discard) == {"SHOPKEEPER", "KING"}

    def test_the_fool_goes_to_the_opponent(self, data):
        state, after = played(data, "POSTAL_PIGEON", deck=("FOOL", "KING"))
        assert ("play", "FOOL", 1) in options_now(after, data)
        after = choose(after, data, ("play", "FOOL", 1))
        assert [c.card_id for c in after.player(1).city] == ["FOOL"]

    def test_empty_deck_does_nothing(self, data):
        state, after = played(data, "POSTAL_PIGEON", deck=())
        assert after.pending == ()


class TestUndertaker:
    MEADOW = ("FARM", "MINE", "KING", "QUEEN", "WIFE", "HUSBAND", "BARD", "FOOL")

    def run(self, data, picks, take):
        state, after = played(data, "UNDERTAKER", meadow=self.MEADOW,
                              deck=("RUINS", "RUINS", "RUINS", "TEACHER", "MONK"))
        for index in picks:
            after = choose(after, data, index)
        return after if take is None else choose(after, data, take)

    def test_first_pick_leaves_room_for_the_other_two(self, data):
        state, after = played(data, "UNDERTAKER", meadow=self.MEADOW, deck=("RUINS",) * 5)
        assert options_now(after, data) == [0, 1, 2, 3, 4, 5]

    def test_picks_must_be_in_increasing_order(self, data):
        state, after = played(data, "UNDERTAKER", meadow=self.MEADOW, deck=("RUINS",) * 5)
        after = choose(after, data, 2)
        assert options_now(after, data) == [3, 4, 5, 6]  # two more picks must still fit after the next one

    def test_three_cards_are_discarded_replaced_and_one_is_taken(self, data):
        after = self.run(data, [0, 1, 2], "WIFE")
        assert after.discard == ("FARM", "MINE", "KING")
        assert after.player(0).hand == ("WIFE",)
        assert len(after.meadow) == 8 and "WIFE" not in after.meadow
        assert after.meadow.count("RUINS") == 3 and after.meadow[-1] == "TEACHER"

    def test_a_full_hand_skips_the_take(self, data):
        state, after = played(data, "UNDERTAKER", meadow=self.MEADOW, hand_extra=("FARM",) * 8,
                              deck=("RUINS",) * 5)
        for index in (0, 1, 2):
            after = choose(after, data, index)
        assert after.pending == () and len(after.player(0).hand) == 8
        assert len(after.meadow) == 8 and after.discard == ("FARM", "MINE", "KING")

    def test_identical_meadow_cards_give_one_option_per_card(self, data):
        state, after = played(data, "UNDERTAKER", meadow=("FARM",) * 8, deck=("MINE",) * 5)
        # The three discard steps each have one distinct option, so only the take is asked,
        # and it offers one entry per distinct card in the replenished meadow.
        assert after.pending[0].kind == "UNDERTAKER_TAKE"
        assert set(options_now(after, data)) == {"FARM", "MINE"}
        after = choose(after, data, "FARM")
        assert after.player(0).hand == ("FARM",) and after.discard == ("FARM",) * 3
        assert sorted(after.meadow) == ["FARM"] * 4 + ["MINE"] * 4


class TestBard:
    def test_discards_up_to_five_cards_for_a_point_each(self, data):
        hand = ("FARM", "MINE", "KING")
        state, after = played(data, "BARD", hand_extra=hand)
        assert set(options_now(after, data)) == {"FARM", "MINE", "KING", ("done",)}
        after = choose(after, data, "FARM")
        after = choose(after, data, "KING")
        after = choose(after, data, ("done",))
        assert after.player(0).point_tokens == 2 and after.player(0).hand == ("MINE",)
        assert after.discard == ("FARM", "KING")

    def test_stops_when_the_hand_is_empty(self, data):
        state, after = played(data, "BARD", hand_extra=("FARM",))
        after = choose(after, data, "FARM")
        assert after.pending == () and after.player(0).point_tokens == 1

    def test_stops_after_five(self, data):
        state, after = played(data, "BARD", hand_extra=("FARM", "MINE", "KING", "WIFE", "QUEEN", "BARD"))
        for card in ("FARM", "MINE", "KING", "WIFE", "QUEEN"):
            after = choose(after, data, card)
        assert after.pending == () and after.player(0).point_tokens == 5

    def test_declining_everything_gives_nothing(self, data):
        state, after = played(data, "BARD", hand_extra=("FARM", "MINE"))
        after = choose(after, data, ("done",))
        assert after.player(0).point_tokens == 0 and len(after.player(0).hand) == 2


class TestRuins:
    def test_needs_a_construction_in_the_city(self, data):
        state = make_state(data, p0=dict(hand=("RUINS",), city=city_of("KING")))
        assert not [a for a in legal_actions(state, data) if isinstance(a, PlayCard)]

    def test_replaces_a_construction_refunds_its_cost_and_draws_two(self, data):
        state, after = played(data, "RUINS", city=city_of("FARM"), resources=Resources(),
                              deck=("KING", "MINE"))
        assert [c.card_id for c in after.player(0).city] == ["RUINS"]
        assert after.player(0).resources == Resources(twig=2, resin=1)
        assert after.player(0).hand == ("KING", "MINE") and after.discard == ("FARM",)

    def test_can_be_played_into_a_full_city(self, data):
        city = city_of(*["MINE"] * 15)
        state = make_state(data, p0=dict(hand=("RUINS",), city=city))
        assert [a for a in legal_actions(state, data) if isinstance(a, PlayCard)]
        after = play_base(state, data, "RUINS")  # the only Construction to discard is taken automatically
        assert spaces_used(after.player(0).city) == 15

    def test_chooses_between_constructions(self, data):
        state, after = played(data, "RUINS", city=city_of("FARM", "MINE"), resources=Resources())
        assert set(options_now(after, data)) == {"FARM", "MINE"}
        after = choose(after, data, "MINE")
        assert after.player(0).resources == Resources(twig=1, resin=1, pebble=1)

    def test_the_ruins_just_played_cannot_discard_itself(self, data):
        state, after = played(data, "RUINS", city=city_of("RUINS"), resources=Resources(), deck=("KING", "MINE"))
        assert after.pending == () and [c.card_id for c in after.player(0).city] == ["RUINS"]

    def test_discarding_a_dungeon_discards_its_prisoners(self, data):
        dungeon = CityCard("DUNGEON", prisoners=("FOOL",))
        state, after = played(data, "RUINS", city=(dungeon,), resources=Resources(), deck=("KING", "MINE"))
        assert set(after.discard) == {"DUNGEON", "FOOL"}
        assert after.player(0).resources == Resources(resin=1, pebble=2)


class TestRuinsAndWorkers:
    def test_tokens_on_the_discarded_card_are_lost(self, data):
        tower = CityCard("CLOCK_TOWER", tokens=3)
        state, after = played(data, "RUINS", city=(tower,), resources=Resources(), deck=("KING", "MINE"))
        assert after.player(0).point_tokens == 0 and [c.card_id for c in after.player(0).city] == ["RUINS"]

    def test_a_permanent_worker_is_lost_with_its_card(self, data):
        cemetery = CityCard("CEMETERY", workers=1)
        state, after = played(data, "RUINS", city=(cemetery,), resources=Resources(), deck=("KING", "MINE"))
        assert state.player(0).workers_available == 1
        assert after.player(0).workers_total == 1 and after.player(0).workers_available == 1

    def test_a_worker_standing_there_for_the_season_still_comes_home(self, data):
        state = make_state(data, p0=dict(hand=("RUINS",), city=city_of("CHAPEL"), deployed=("CARD:0:CHAPEL",)),
                           deck=("KING", "MINE"))
        after = play_base(state, data, "RUINS")
        assert after.player(0).deployed == ("CARD:0:RUINS",) and after.player(0).workers_total == 2


class TestShepherdAndRanger:
    def test_shepherd_gains_three_berries(self, data):
        state, after = played(data, "SHEPHERD")
        assert after.player(0).resources.berry == rich().berry - 3 + 3 and after.player(0).point_tokens == 0

    def test_the_berries_paid_for_a_shepherd_go_to_the_opponent(self, data):
        state, after = played(data, "SHEPHERD")
        assert after.player(1).resources.berry == 3

    def test_they_are_lost_when_every_opponent_has_passed(self, data):
        state, after = played(data, "SHEPHERD", opp=dict(passed=True))
        assert after.player(1).resources.berry == 0

    def test_a_free_shepherd_pays_nothing(self, data):
        state = make_state(data, p0=dict(hand=("SHEPHERD",), city=city_of("CHAPEL"), resources=Resources()))
        after = play_base(state, data, "SHEPHERD", payment_kind=PaymentKind.PAIRED)
        assert after.player(1).resources.berry == 0 and after.player(0).resources.berry == 3

    def test_shepherd_copies_the_points_on_the_chapel(self, data):
        state, after = played(data, "SHEPHERD", city=(CityCard("CHAPEL", tokens=2),))
        assert after.player(0).point_tokens == 2
        assert after.player(0).city[0].tokens == 2  # the Chapel keeps its own points

    def test_ranger_has_no_effect_yet(self, data):
        state, after = played(data, "RANGER")
        assert after.pending == () and after.current_player == 1
