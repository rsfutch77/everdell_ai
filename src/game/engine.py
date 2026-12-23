"""Legal actions and state transitions. Every function returns a new `GameState`."""
from dataclasses import replace

from src.game.actions import Action, CardSource, Choose, ClaimEvent, Pass, PlaceWorker, PlayCard, PrepareForSeason
from src.game.board import remove_from_meadow, replenish_meadow
from src.game.city import can_add
from src.game.data_loader import GameDataLoader
from src.game.effects import place_in_city
from src.game.effects.destination import visit_place
from src.game.effects.events import claim_event
from src.game.effects.playing import pay_for_card
from src.game.events import can_claim, events_in_play
from src.game.effects.season import next_season, prepare_for_season
from src.game.errors import IllegalActionError
from src.game.locations import available_places
from src.game.payment import payment_options, settle_payment
from src.game.pending import apply_choice, choices, settle
from src.game.rules import can_play
from src.game.state import GameState

FOOL = "FOOL"


def _distinct(card_ids: tuple[str, ...]) -> list[str]:
    return list(dict.fromkeys(card_ids))


def legal_actions(state: GameState, data: GameDataLoader) -> list[Action]:
    """Every action the current player may take, in a fixed order. Empty when the game is over.

    While an effect waits for a decision, the only actions are the choices for it."""
    if state.game_over:
        return []
    if state.pending:
        return list(choices(state, data))
    player = state.player(state.current_player)
    if player.passed:
        return []
    actions: list[Action] = []
    for source, card_ids in ((CardSource.HAND, player.hand), (CardSource.MEADOW, state.meadow)):
        for card_id in _distinct(card_ids):
            card = data.card_by_id[card_id]
            for payment in payment_options(player, card, data):
                if card_id == FOOL:
                    for opponent in state.players:
                        if opponent.player_id != player.player_id and can_add(opponent.city, card):
                            actions.append(PlayCard(card_id, source, payment, opponent.player_id))
                    continue
                after, _ = settle_payment(player, payment)
                if can_play(after.city, card, data):
                    actions.append(PlayCard(card_id, source, payment))
    actions.extend(PlaceWorker(place) for place in available_places(state, player.player_id, data))
    actions.extend(ClaimEvent(e.event_id) for e in events_in_play(state, data)
                   if can_claim(state, player.player_id, e, data))
    if next_season(player.season) is not None:
        actions.append(PrepareForSeason())
    elif actions:
        actions.append(Pass())  # in the last season a player may stop while moves remain
    return actions or [Pass()]  # before that, passing is only for a player with nothing else to do


def apply_action(state: GameState, action: Action, data: GameDataLoader) -> GameState:
    """Apply `action` for the current player. Raises IllegalActionError if it is not legal."""
    if action not in legal_actions(state, data):
        raise IllegalActionError(f"illegal action for player {state.current_player}: {action}")
    if isinstance(action, Choose):
        return _end_step(apply_choice(state, action, data))
    if isinstance(action, Pass):
        player = replace(state.player(state.current_player), passed=True)
        return _end_step(state.with_player(player))
    if isinstance(action, PrepareForSeason):
        return _end_step(settle(prepare_for_season(state, state.current_player, data), data))
    if isinstance(action, ClaimEvent):
        return _end_step(settle(claim_event(state, state.current_player, action.event_id, data), data))
    if isinstance(action, PlaceWorker):
        return _end_step(settle(visit_place(state, state.current_player, action.location_id, data), data))
    return _end_step(settle(_play_card(state, action, data), data))


def _play_card(state: GameState, action: PlayCard, data: GameDataLoader) -> GameState:
    state = pay_for_card(state, state.current_player, action.card_id, action.payment)
    if action.source is CardSource.HAND:
        player = state.player(state.current_player)
        hand = list(player.hand)
        hand.remove(action.card_id)
        state = state.with_player(replace(player, hand=tuple(hand)))
    else:
        state = replenish_meadow(remove_from_meadow(state, (action.card_id,)))
    target = state.current_player if action.target is None else action.target
    return place_in_city(state, state.current_player, target, action.card_id, data)


def _end_step(state: GameState) -> GameState:
    """Hand the turn over once the action and every effect it set off are done."""
    return state if state.pending else _advance(state)


def _advance(state: GameState) -> GameState:
    """Pass the turn to the next player who has not passed."""
    state = replace(state, turn=state.turn + 1)
    for step in range(1, state.num_players + 1):
        candidate = (state.current_player + step) % state.num_players
        if not state.player(candidate).passed:
            return replace(state, current_player=candidate)
    return state
