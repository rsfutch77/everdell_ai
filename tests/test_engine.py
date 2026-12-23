import random
from collections import Counter
from dataclasses import replace

import pytest

from src.game.city import spaces_used
from src.game.actions import CardSource, Pass, PaymentKind, PlayCard
from src.game.board import setup_game
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.errors import IllegalActionError
from src.game.state import Resources
from src.game.types import Season
from tests.helpers import city_of, make_state, rich


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


OUT_OF_MOVES = dict(season=Season.AUTUMN, deployed=("A", "B"))  # autumn, every worker placed, nothing in hand


def plays(actions, card_id=None):
    return [a for a in actions if isinstance(a, PlayCard) and (card_id is None or a.card_id == card_id)]


class TestLegalActions:
    def test_pass_is_offered_only_when_nothing_else_is_possible(self, data):
        assert Pass() not in legal_actions(make_state(data), data)
        assert legal_actions(make_state(data, p0=OUT_OF_MOVES), data) == [Pass()]

    def test_a_player_in_autumn_with_cards_to_play_may_pass(self, data):
        state = make_state(data, p0=dict(OUT_OF_MOVES, hand=("FARM",), resources=rich()))
        assert Pass() in legal_actions(state, data) and len(legal_actions(state, data)) > 1

    def test_a_player_before_autumn_with_moves_cannot_pass(self, data):
        state = make_state(data, p0=dict(hand=("FARM",), resources=rich()))
        assert Pass() not in legal_actions(state, data)

    def test_affordable_card_in_hand_can_be_played(self, data):
        state = make_state(data, p0=dict(hand=("FARM",), resources=Resources(twig=2, resin=1)))
        farm = plays(legal_actions(state, data), "FARM")
        assert len(farm) == 1 and farm[0].source is CardSource.HAND

    def test_unaffordable_card_is_not_offered(self, data):
        state = make_state(data, p0=dict(hand=("FARM",), resources=Resources(twig=1)))
        assert plays(legal_actions(state, data)) == []

    def test_meadow_cards_are_playable(self, data):
        state = make_state(data, p0=dict(resources=rich()), meadow=("FARM",) * 8)
        acts = plays(legal_actions(state, data), "FARM")
        assert acts and all(a.source is CardSource.MEADOW for a in acts)

    def test_card_in_hand_and_meadow_gives_two_sources(self, data):
        state = make_state(data, p0=dict(hand=("FARM",), resources=rich()), meadow=("FARM",) * 8)
        sources = {a.source for a in plays(legal_actions(state, data), "FARM") if a.payment.kind is PaymentKind.BASE}
        assert sources == {CardSource.HAND, CardSource.MEADOW}

    def test_unique_card_already_in_city_is_not_offered(self, data):
        state = make_state(data, p0=dict(hand=("KING",), city=city_of("KING"), resources=rich()))
        assert plays(legal_actions(state, data), "KING") == []

    def test_full_city_blocks_play(self, data):
        state = make_state(data, p0=dict(hand=("FARM",), city=city_of(*["MINE"] * 15), resources=rich()))
        assert plays(legal_actions(state, data), "FARM") == []

    def test_crane_freeing_a_space_makes_a_play_legal(self, data):
        city = city_of("CRANE", *["MINE"] * 14)
        state = make_state(data, p0=dict(hand=("FARM",), city=city, resources=rich()))
        crane = [a for a in plays(legal_actions(state, data), "FARM") if a.payment.kind is PaymentKind.CRANE]
        base = [a for a in plays(legal_actions(state, data), "FARM") if a.payment.kind is PaymentKind.BASE]
        assert crane and not base

    def test_only_the_current_player_acts(self, data):
        state = make_state(data, p0=dict(resources=rich()), p1=dict(hand=("FARM",), resources=rich()))
        assert plays(legal_actions(state, data)) == []

    def test_no_actions_for_a_passed_player_or_after_game_over(self, data):
        state = make_state(data, p0=dict(passed=True))
        assert legal_actions(state, data) == []
        over = make_state(data, p0=dict(passed=True), p1=dict(passed=True))
        assert legal_actions(over, data) == []


class TestFool:
    def test_fool_goes_to_an_opponent_city_only(self, data):
        state = make_state(data, p0=dict(hand=("FOOL",), resources=Resources(berry=3)))
        fools = plays(legal_actions(state, data), "FOOL")
        assert fools and all(a.target == 1 for a in fools)

    def test_fool_is_not_offered_when_opponent_already_has_one(self, data):
        state = make_state(data, p0=dict(hand=("FOOL",), resources=Resources(berry=3)),
                           p1=dict(city=city_of("FOOL")))
        assert plays(legal_actions(state, data), "FOOL") == []

    def test_fool_is_not_offered_when_opponent_city_is_full(self, data):
        state = make_state(data, p0=dict(hand=("FOOL",), resources=Resources(berry=3)),
                           p1=dict(city=city_of(*["MINE"] * 15)))
        assert plays(legal_actions(state, data), "FOOL") == []

    def test_playing_the_fool_puts_it_in_the_opponent_city(self, data):
        state = make_state(data, p0=dict(hand=("FOOL",), resources=Resources(berry=3)))
        new = apply_action(state, plays(legal_actions(state, data), "FOOL")[0], data)
        assert [c.card_id for c in new.player(1).city] == ["FOOL"]
        assert new.player(0).city == () and new.player(0).resources.berry == 0


class TestApplyPlay:
    def test_play_from_hand_pays_and_adds_to_city(self, data):
        state = make_state(data, p0=dict(hand=("FARM", "MINE"), resources=Resources(twig=3, resin=2)))
        action = plays(legal_actions(state, data), "FARM")[0]
        new = apply_action(state, action, data)
        p = new.player(0)
        assert p.hand == ("MINE",) and [c.card_id for c in p.city] == ["FARM"]
        assert p.resources == Resources(twig=1, resin=1, berry=1)  # the Farm produces a berry when played

    def test_original_state_is_untouched(self, data):
        state = make_state(data, p0=dict(hand=("FARM",), resources=Resources(twig=2, resin=1)))
        before = state.to_json()
        apply_action(state, plays(legal_actions(state, data), "FARM")[0], data)
        assert state.to_json() == before

    def test_meadow_card_is_replaced_immediately(self, data):
        state = make_state(data, p0=dict(resources=rich()), meadow=("FARM",) * 7 + ("MINE",))
        card_id = "MINE"
        action = next(a for a in plays(legal_actions(state, data), card_id)
                      if a.source is CardSource.MEADOW and a.payment.kind is PaymentKind.BASE)
        new = apply_action(state, action, data)
        assert len(new.meadow) == 8 and len(new.deck) == len(state.deck) - 1
        assert new.player(0).city[-1].card_id == card_id

    def test_paired_play_marks_the_construction_occupied(self, data):
        state = make_state(data, p0=dict(hand=("MINER_MOLE",), city=city_of("MINE")))
        action = next(a for a in plays(legal_actions(state, data), "MINER_MOLE")
                      if a.payment.kind is PaymentKind.PAIRED)
        p = apply_action(state, action, data).player(0)
        assert [c.card_id for c in p.city] == ["MINE", "MINER_MOLE"] and p.city[0].occupied

    def test_discarded_crane_reaches_the_discard_pile(self, data):
        state = make_state(data, p0=dict(hand=("MINE",), city=city_of("CRANE"), resources=Resources(twig=1)))
        action = next(a for a in plays(legal_actions(state, data), "MINE") if a.payment.kind is PaymentKind.CRANE)
        new = apply_action(state, action, data)
        assert new.discard == ("CRANE",)

    def test_illegal_action_raises(self, data):
        state = make_state(data, p0=dict(hand=("FARM",)))
        bad = PlayCard("FARM", CardSource.HAND, replace(plays(
            legal_actions(make_state(data, p0=dict(hand=("FARM",), resources=rich())), data))[0].payment))
        with pytest.raises(IllegalActionError):
            apply_action(state, bad, data)


class TestPairedFreePlay:
    def test_one_farm_gives_one_free_husband_or_wife_not_both(self, data):
        state = make_state(data, p0=dict(hand=("HUSBAND", "WIFE"), city=city_of("FARM")))
        paired = [a for a in plays(legal_actions(state, data)) if a.payment.kind is PaymentKind.PAIRED]
        assert {a.card_id for a in paired} == {"HUSBAND", "WIFE"}
        after = apply_action(state, next(a for a in paired if a.card_id == "HUSBAND"), data)
        assert after.player(0).city[0].occupied
        after = replace(after, current_player=0)
        assert not [a for a in plays(legal_actions(after, data), "WIFE") if a.payment.kind is PaymentKind.PAIRED]


class TestTurnOrder:
    def test_turn_passes_to_the_next_player(self, data):
        state = make_state(data, p0=OUT_OF_MOVES)
        assert state.current_player == 0
        new = apply_action(state, Pass(), data)
        assert new.player(0).passed and new.current_player == 1 and new.turn == 1

    def test_play_hands_the_turn_over(self, data):
        state = make_state(data, p0=dict(hand=("FARM",), resources=rich()))
        new = apply_action(state, plays(legal_actions(state, data))[0], data)
        assert new.current_player == 1

    def test_passed_players_are_skipped(self, data):
        state = make_state(data, p1=dict(passed=True), p0=dict(hand=("FARM",), resources=rich()))
        new = apply_action(state, plays(legal_actions(state, data))[0], data)
        assert new.current_player == 0

    def test_game_over_when_everyone_passes(self, data):
        state = make_state(data, p0=OUT_OF_MOVES, p1=OUT_OF_MOVES)
        state = apply_action(apply_action(state, Pass(), data), Pass(), data)
        assert state.game_over and legal_actions(state, data) == []


class TestRandomPlayouts:
    @pytest.mark.parametrize("seed", range(60))
    def test_random_games_finish_without_error_and_conserve_cards(self, data, seed):
        rng = random.Random(seed)
        state = setup_game(data, seed=seed)
        # Give players resources so that plays actually happen.
        state = state.with_player(replace(state.player(0), resources=rich()))
        state = state.with_player(replace(state.player(1), resources=rich()))
        for _ in range(500):
            if state.game_over:
                break
            acts = legal_actions(state, data)
            weights = [0.2 if isinstance(a, Pass) else 1.0 for a in acts]
            state = apply_action(state, rng.choices(acts, weights)[0], data)
        assert state.game_over and state.pending == ()
        total = list(state.deck) + list(state.discard) + list(state.meadow)
        for p in state.players:
            total += list(p.hand) + [c.card_id for c in p.city]
            total += [x for c in p.city for x in c.prisoners] + list(p.tucked)
        assert Counter(total) == Counter(data.deck_card_ids())
        for p in state.players:
            assert spaces_used(p.city) <= 15
            uniques = Counter(c.card_id for c in p.city if data.card_by_id[c.card_id].unique)
            assert all(n == 1 for n in uniques.values())
