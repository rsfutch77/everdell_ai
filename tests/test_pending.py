from dataclasses import replace

import pytest

from src.game.actions import Choose, Pass
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.errors import IllegalActionError
from src.game.observation import observe
from src.game.pending import apply_choice, options, push, settle
from src.game.state import GameState, Pending
from tests.helpers import choose, make_state, options_now


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def with_gain_any(data, n=1, **p0) -> GameState:
    state = make_state(data, p0=p0)
    return settle(push(state, Pending("GAIN_ANY", 0, (n,))), data)


class TestMechanism:
    def test_a_real_decision_stops_the_stack_and_offers_choices(self, data):
        state = with_gain_any(data)
        assert state.pending[0].kind == "GAIN_ANY"
        assert options_now(state, data) == ["twig", "resin", "pebble", "berry"]

    def test_only_choices_are_legal_while_a_decision_is_pending(self, data):
        state = with_gain_any(data)
        actions = legal_actions(state, data)
        assert actions and all(isinstance(a, Choose) for a in actions)
        assert Pass() not in actions

    def test_choosing_resolves_and_hands_the_turn_over(self, data):
        state = choose(with_gain_any(data), data, "twig")
        assert state.player(0).resources.twig == 1
        assert state.pending == () and state.current_player == 1

    def test_the_turn_does_not_advance_until_the_decision_is_made(self, data):
        state = with_gain_any(data)
        assert state.current_player == 0

    def test_a_decision_may_repeat(self, data):
        state = choose(with_gain_any(data, n=2), data, "twig")
        assert state.pending[0].args == (1,) and state.current_player == 0
        state = choose(state, data, "resin")
        assert (state.player(0).resources.twig, state.player(0).resources.resin) == (1, 1)
        assert state.current_player == 1

    def test_steps_run_in_the_order_given(self, data):
        state = make_state(data)
        state = push(state, Pending("GAIN_ANY", 0, (1,)), Pending("GAIN_ANY", 0, (2,)))
        assert [p.args for p in state.pending] == [(1,), (2,)]

    def test_illegal_choice_raises(self, data):
        with pytest.raises(IllegalActionError):
            apply_action(with_gain_any(data), Choose("gold"), data)
        with pytest.raises(IllegalActionError):
            apply_choice(make_state(data), Choose("twig"), data)

    def test_options_is_none_when_nothing_is_pending(self, data):
        assert options(make_state(data), data) is None

    def test_a_single_option_is_taken_automatically(self, data):
        state = make_state(data, p0=dict(resources=replace(make_state(data).player(0).resources)))
        state = settle(push(state, Pending("DOCTOR_PAY", 0)), data)  # no berries: only option is 0
        assert state.pending == ()

    def test_unknown_kind_is_not_silently_skipped(self, data):
        state = push(make_state(data), Pending("NOT_A_KIND", 0))
        with pytest.raises(KeyError):
            settle(state, data)


class TestSerialisation:
    def test_pending_survives_json(self, data):
        state = with_gain_any(data, n=2)
        assert GameState.from_json(state.to_json()) == state

    def test_nested_args_survive_json(self, data):
        state = replace(make_state(data), pending=(Pending("X", 1, ("a", (1, 2), 3)),))
        assert GameState.from_json(state.to_json()).pending[0].args == ("a", (1, 2), 3)


class TestObservation:
    def test_only_the_decider_sees_the_pending_args(self, data):
        state = replace(make_state(data), pending=(Pending("TEACHER_KEEP", 0, ("KING", "FARM")),))
        assert observe(state, 0).pending_args == ("KING", "FARM")
        assert observe(state, 1).pending_args == ()
        assert observe(state, 1).pending_kind == "TEACHER_KEEP"

    def test_no_pending_means_empty_fields(self, data):
        obs = observe(make_state(data), 0)
        assert (obs.pending_kind, obs.pending_player, obs.pending_args) == ("", -1, ())
