from collections import Counter
from dataclasses import fields, replace

import pytest

from src.game.board import (
    MEADOW_SIZE, discard_cards, draw_from_deck, draw_to_hand, remove_from_meadow,
    replenish_meadow, setup_game,
)
from src.game.data_loader import GameDataLoader
from src.game.errors import IllegalActionError
from src.game.observation import Observation, observe
from src.game.state import HAND_LIMIT, CityCard, GameState, Resources
from src.game.types import EventKind, LocationKind, Resource, Season


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


@pytest.fixture
def state(data) -> GameState:
    return setup_game(data, seed=7)


def all_cards(s: GameState) -> list[str]:
    cards = list(s.deck) + list(s.discard) + list(s.meadow)
    for p in s.players:
        cards += list(p.hand) + [c.card_id for c in p.city]
    return cards


class TestSetup:
    def test_two_player_setup_follows_rulebook(self, state):
        assert state.num_players == 2
        assert len(state.meadow) == MEADOW_SIZE == 8
        assert [len(p.hand) for p in state.players] == [5, 6]
        assert len(state.forest) == 3
        assert len(state.special_events) == 4
        assert all(p.workers_total == 2 and p.workers_available == 2 for p in state.players)
        assert all(p.season is Season.WINTER and not p.passed for p in state.players)
        assert state.current_player == 0

    def test_every_card_is_dealt_exactly_once(self, state, data):
        assert Counter(all_cards(state)) == Counter(data.deck_card_ids())

    def test_forest_and_events_come_from_the_right_pools(self, state, data):
        forests = {l.location_id for l in data.locations_of(LocationKind.FOREST)}
        specials = {e.event_id for e in data.events_of(EventKind.SPECIAL)}
        assert set(state.forest) <= forests and len(set(state.forest)) == 3
        assert set(state.special_events) <= specials and len(set(state.special_events)) == 4

    def test_same_seed_same_game_different_seed_differs(self, data):
        assert setup_game(data, seed=3) == setup_game(data, seed=3)
        assert setup_game(data, seed=3) != setup_game(data, seed=4)

    def test_unsupported_player_count_raises(self, data):
        with pytest.raises(IllegalActionError):
            setup_game(data, num_players=5)


class TestDrawing:
    def test_draw_takes_from_the_top_without_mutating(self, state):
        before = state.deck
        new, drawn = draw_from_deck(state, 3)
        assert drawn == before[:3] and new.deck == before[3:]
        assert state.deck == before

    def test_cards_beyond_the_hand_limit_stay_in_the_deck(self, state):
        room = HAND_LIMIT - len(state.player(1).hand)
        new = draw_to_hand(state, 1, 10)
        assert len(new.player(1).hand) == HAND_LIMIT
        assert new.deck == state.deck[room:] and new.discard == state.discard

    def test_full_hand_draws_nothing(self, state):
        full = draw_to_hand(state, 1, 10)
        assert draw_to_hand(full, 1, 1) == full

    def test_web_game_draws_and_discards_cards_beyond_the_hand_limit(self, state):
        state = replace(state, discard_overdraw=True)
        new = draw_to_hand(state, 1, 10)
        assert len(new.player(1).hand) == HAND_LIMIT
        assert len(new.deck) == len(state.deck) - 10
        assert new.discard == state.discard + state.deck[HAND_LIMIT - len(state.player(1).hand):10]

    def test_drawing_nothing_changes_nothing(self, state):
        assert draw_to_hand(state, 1, 0) == state

    def test_empty_deck_reshuffles_discard(self, state):
        s = replace(state, deck=("FARM",), discard=("MINE", "KING", "WIFE"))
        new, drawn = draw_from_deck(s, 3)
        assert len(drawn) == 3 and drawn[0] == "FARM"
        assert set(drawn[1:]) <= {"MINE", "KING", "WIFE"} and len(new.deck) == 1
        assert new.reshuffles == 1 and new.discard == ()
        assert Counter(drawn) + Counter(new.deck) == Counter(["FARM", "MINE", "KING", "WIFE"])

    def test_reshuffle_is_deterministic(self, state):
        s = replace(state, deck=(), discard=tuple(state.deck[:20]))
        assert draw_from_deck(s, 5) == draw_from_deck(s, 5)

    def test_no_cards_anywhere_returns_what_exists(self, state):
        s = replace(state, deck=("FARM",), discard=())
        new, drawn = draw_from_deck(s, 3)
        assert drawn == ("FARM",) and new.deck == ()

    def test_discard_adds_to_pile(self, state):
        assert discard_cards(state, ("FARM", "MINE")).discard == ("FARM", "MINE")


class TestMeadow:
    def test_remove_then_replenish_restores_eight(self, state):
        taken = state.meadow[:3]
        s = remove_from_meadow(state, taken)
        assert len(s.meadow) == 5
        s = replenish_meadow(s)
        assert len(s.meadow) == 8 and len(s.deck) == len(state.deck) - 3

    def test_removing_a_card_not_in_the_meadow_raises(self, state):
        with pytest.raises(IllegalActionError):
            remove_from_meadow(state, ("NOT_A_CARD",))

    def test_replenish_with_empty_deck_and_discard_leaves_gap(self, state):
        s = replace(remove_from_meadow(state, state.meadow[:2]), deck=(), discard=())
        assert len(replenish_meadow(s).meadow) == 6


class TestResources:
    def test_add_and_pay_return_new_values(self):
        r = Resources(twig=1)
        assert r.add(Resource.BERRY, 2).berry == 2
        assert r.pay(Resource.TWIG).twig == 0
        assert r.twig == 1 and r.berry == 0

    def test_paying_more_than_held_raises(self):
        with pytest.raises(ValueError):
            Resources().pay(Resource.TWIG)


class TestJson:
    def test_round_trip_of_a_fresh_game(self, state):
        assert GameState.from_json(state.to_json()) == state

    def test_round_trip_with_city_tokens_and_events(self, state):
        card = CityCard("CHAPEL", occupied=True, tokens=2, stored=Resources(twig=3),
                        prisoners=("FOOL",), workers=1)
        p = replace(state.player(0), city=(card,), point_tokens=4, season=Season.SUMMER,
                    deployed=("BASIC_THREE_TWIGS",), events=("BASIC_FOUR_PRODUCTION",), passed=True)
        s = replace(state.with_player(p), claimed_events=(("BASIC_FOUR_PRODUCTION", 0),), turn=9)
        assert GameState.from_json(s.to_json()) == s

    @pytest.mark.parametrize("bad", ["not json", "{}", '{"players": 3}'])
    def test_malformed_input_raises_value_error(self, bad):
        with pytest.raises(ValueError):
            GameState.from_json(bad)


class TestObservation:
    def test_own_hand_visible_opponent_hand_hidden(self, state):
        obs = observe(state, 0)
        assert obs.hand == state.player(0).hand
        assert obs.players[1].hand_size == 6
        assert not hasattr(obs.players[1], "hand")

    def test_deck_and_discard_contents_are_not_exposed(self, state):
        obs = observe(replace(state, discard=("FARM",)), 1)
        assert obs.deck_size == len(state.deck) and obs.discard_size == 1
        names = {f.name for f in fields(Observation)}
        assert "deck" not in names and "discard" not in names

    def test_no_opponent_hand_card_appears_anywhere_in_the_observation(self, state):
        # Use cards that appear only in the opponent's hand to prove nothing leaks.
        opp_only = state.player(1).hand
        obs = observe(replace(state, discard=opp_only), 0)
        flat = repr(obs)
        for card_id in set(opp_only) - set(state.meadow) - set(state.player(0).hand):
            assert card_id not in flat

    def test_observation_has_no_state_references(self, state):
        assert not isinstance(observe(state, 0), GameState)
