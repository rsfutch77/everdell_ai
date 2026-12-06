"""Governance cards that react to a card being played, and Clock Tower's setup."""
from src.game.effects.common import draw, gain
from src.game.effects.core import on_play, replace_city_card
from src.game.pending import handler, push
from src.game.state import Pending

CLOCK_TOWER_TOKENS = 3
COURTHOUSE_CHOICES = ("twig", "resin", "pebble")


@handler("TRIGGER")
def _trigger(state, step, option, data):
    card_id = step.args[0]
    if card_id == "HISTORIAN":
        return draw(state, step.player, 1)
    if card_id == "SHOPKEEPER":
        return gain(state, step.player, "berry", 1)
    return push(state, Pending("COURTHOUSE_GAIN", step.player))


@handler("COURTHOUSE_GAIN", options=lambda state, step, data: list(COURTHOUSE_CHOICES))
def _courthouse(state, step, option, data):
    return gain(state, step.player, option)


@on_play("CLOCK_TOWER")
def _clock_tower(state, actor, data):
    """The Clock Tower enters with point tokens on it."""
    city = state.player(actor).city
    index = max(i for i, c in enumerate(city) if c.card_id == "CLOCK_TOWER")
    return replace_city_card(state, actor, index, tokens=CLOCK_TOWER_TOKENS)
