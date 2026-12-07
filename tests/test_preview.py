import random
from dataclasses import replace

import pytest

from src.ai.bots import make_bot
from src.game.actions import PlaceWorker
from src.game.board import setup_game
from src.game.data_loader import GameDataLoader
from src.game.engine import apply_action, legal_actions
from src.game.observation import observe
from src.game.preview import preview, preview_many, sample_state, unseen_cards

DRAW = PlaceWorker("BASIC_TWO_CARDS_AND_ONE_VP")


@pytest.fixture(scope="module")
def data() -> GameDataLoader:
    return GameDataLoader()


def real_state(data, seed=1):
    return setup_game(data, seed=seed)


def test_sample_conserves_every_card(data):
    state = real_state(data)
    sample = sample_state(observe(state, 0), data, random.Random(0))
    cards = list(sample.deck) + list(sample.discard) + list(sample.meadow)
    for p in sample.players:
        cards += list(p.hand) + [c.card_id for c in p.city]
    assert sorted(cards) == sorted(data.deck_card_ids())


def test_visible_parts_are_kept_and_hidden_parts_change(data):
    state = real_state(data)
    obs = observe(state, 0)
    a = sample_state(obs, data, random.Random(1))
    b = sample_state(obs, data, random.Random(2))
    assert a.player(0).hand == state.player(0).hand and a.meadow == state.meadow
    assert len(a.deck) == len(state.deck) and len(a.player(1).hand) == len(state.player(1).hand)
    assert a.deck != b.deck and a.deck != state.deck
    assert a.player(1).hand != state.player(1).hand or b.player(1).hand != state.player(1).hand


def test_preview_never_depends_on_the_real_deck(data):
    state = real_state(data)
    other = replace(state, deck=tuple(reversed(state.deck)),
                    players=(state.player(0), replace(state.player(1), hand=tuple(reversed(state.player(1).hand)))))
    assert observe(state, 0) == observe(other, 0)
    a = preview(observe(state, 0), DRAW, data, random.Random(5))
    b = preview(observe(other, 0), DRAW, data, random.Random(5))
    assert a == b


def test_a_drawing_move_gives_different_cards_in_different_samples(data):
    obs = observe(real_state(data), 0)
    hands = {s.player(0).hand for s in preview_many(obs, DRAW, data, random.Random(0), 12)}
    assert len(hands) > 1


def test_the_real_deck_is_not_what_a_preview_draws(data):
    state = real_state(data)
    real = apply_action(state, DRAW, data).player(0).hand[-2:]
    drawn = [preview(observe(state, 0), DRAW, data, random.Random(i)).player(0).hand[-2:] for i in range(8)]
    assert any(d != real for d in drawn)


def test_unseen_pool_size_matches_hidden_slots(data):
    state = real_state(data)
    obs = observe(state, 1)
    assert len(unseen_cards(obs, data)) == obs.deck_size + obs.discard_size + obs.players[0].hand_size


@pytest.mark.parametrize("seed", range(15))
def test_legal_actions_match_in_the_sampled_world_throughout_a_game(data, seed):
    state = setup_game(data, seed=seed)
    bots = [make_bot("traveler", data, seed), make_bot("engine", data, seed)]
    rng = random.Random(seed)
    while not state.game_over:
        actor = state.pending[0].player if state.pending else state.current_player
        obs = observe(state, actor)
        actions = legal_actions(state, data)
        if len(state.pending) <= 1:
            sample = sample_state(obs, data, rng)
            assert set(legal_actions(sample, data)) == set(actions)
        state = apply_action(state, bots[actor].act(obs, actions), data)
