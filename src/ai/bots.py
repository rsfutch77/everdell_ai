"""Scripted strategy bots. Each sees only an `Observation` and the legal actions, scores every
action with a weighted heuristic, and picks the best after adding noise.

The bots stand in for human games (Crucible step 1) and as fixed opponents for evaluation."""
import random
from dataclasses import dataclass, field

from src.game.actions import Action, ClaimEvent, Choose, Pass, PlaceWorker, PlayCard, PrepareForSeason
from src.game.data_loader import GameDataLoader
from src.game.locations import parse_card_place
from src.game.observation import Observation
from src.game.state import HAND_LIMIT
from src.game.types import CardCategory, CardKind, EventKind, Resource, Season

FOOL = "FOOL"
FOOL_SCORE = -50.0
PASS_SCORE = -100.0
DISCARD_WORDS = ("DISCARD", "GIVE", "STORE", "TRADE")


@dataclass(frozen=True)
class Style:
    """Weights that make one bot different from another."""

    name: str
    category: dict = field(default_factory=dict)  # bonus per card category
    kind: dict = field(default_factory=dict)  # bonus per card kind
    resource: dict = field(default_factory=lambda: {"twig": 1.0, "resin": 1.4, "pebble": 1.6, "berry": 1.0})
    card: float = 1.2  # value of drawing a card
    point: float = 1.5  # value of a point token
    event: float = 1.0  # multiplier on event points; claiming itself is worth `event_base`
    event_base: float = 4.0
    journey: float = 1.0
    cost: float = 0.6  # penalty per resource paid
    early_production: float = 0.0  # extra value of Production cards in spring and summer
    prepare: float = 0.3
    noise: float = 0.5
    play_bonus: float = 3.0  # playing a card beats most worker moves
    event_chase: float = 1.0  # bonus for a card that moves the city toward an unclaimed event


STYLES = {
    "points": Style("points", point=2.0, cost=0.4, noise=0.4),
    "engine": Style(
        "engine", category={CardCategory.PRODUCTION: 2.5, CardCategory.GOVERNANCE: 1.0},
        card=1.0, early_production=3.0, cost=0.5, noise=0.5),
    "events": Style(
        "events", category={CardCategory.PROSPERITY: 2.0, CardCategory.GOVERNANCE: 1.5},
        event=1.6, event_base=6.0, point=1.2, event_chase=3.0, noise=0.5),
    "traveler": Style(
        "traveler", category={CardCategory.TRAVELER: 2.0, CardCategory.DESTINATION: 1.5},
        kind={CardKind.CRITTER: 0.8}, card=1.8, journey=1.5, resource={"twig": 0.8, "resin": 1.0, "pebble": 1.2, "berry": 0.8},
        noise=0.7),
}


class ScriptedBot:
    """Plays by `style`. `rng` supplies the noise, so a seeded bot repeats its choices."""

    def __init__(self, style: Style, data: GameDataLoader, seed: int = 0):
        self.style = style
        self.data = data
        self.rng = random.Random(seed)

    @property
    def name(self) -> str:
        return self.style.name

    def act(self, obs: Observation, actions: list[Action]) -> Action:
        scored = [(self.score(obs, a) + self.style.noise * self.rng.random(), i) for i, a in enumerate(actions)]
        return actions[max(scored)[1]]

    def score(self, obs: Observation, action: Action) -> float:
        if isinstance(action, PlayCard):
            return self._play_value(obs, action.card_id, action.payment.cost.total, action.target)
        if isinstance(action, PlaceWorker):
            return self._place_value(obs, action.location_id)
        if isinstance(action, ClaimEvent):
            return self.style.event_base + self.style.event * self.data.event_by_id[action.event_id].points
        if isinstance(action, PrepareForSeason):
            return self.style.prepare + (4.0 if _free_workers(obs) == 0 else 0.0)
        if isinstance(action, Pass):
            return PASS_SCORE
        return self._choice_value(obs, action)

    def _play_value(self, obs: Observation, card_id: str, paid: int, target) -> float:
        if card_id == FOOL or target is not None:
            return FOOL_SCORE
        card, style = self.data.card_by_id[card_id], self.style
        value = card.base_points + style.category.get(card.category, 0.0) + style.kind.get(card.kind, 0.0)
        if card.category is CardCategory.PRODUCTION and obs.players[obs.viewer].season in (Season.WINTER, Season.SPRING):
            value += style.early_production
        value += style.event_chase * self._event_progress(obs, card)
        return value - style.cost * paid + style.play_bonus

    def _event_progress(self, obs: Observation, card) -> float:
        """How many unclaimed events this card brings the city closer to."""
        city = obs.players[obs.viewer].city
        claimed = {event_id for event_id, _ in obs.claimed_events}
        events = [e for e in self.data.events_of(EventKind.BASIC)] + [self.data.event_by_id[e] for e in obs.special_events]
        progress = 0.0
        for event in events:
            if event.event_id in claimed:
                continue
            if card.card_id in event.req_cards and all(c.card_id != card.card_id for c in city):
                progress += 1.0
            for category, needed in event.req_categories:
                have = sum(1 for c in city if self.data.card_by_id[c.card_id].category is category)
                if card.category is category and have < needed:
                    progress += 1.0
        return progress

    def _resource_value(self, obs: Observation, resource: str) -> float:
        """A resource is worth more when cards in hand need it and less once plenty is held."""
        me = obs.players[obs.viewer]
        held = me.resources.get(resource)
        need = sum(self.data.card_by_id[c].cost_of(Resource(resource)) for c in obs.hand)
        factor = 1.5 if need > held else (0.5 if held >= 5 else 1.0)
        return self.style.resource[resource] * factor

    def _place_value(self, obs: Observation, place_id: str) -> float:
        style = self.style
        if parse_card_place(place_id) is not None:
            owner, _ = parse_card_place(place_id)
            return 2.5 + (1.0 if owner == obs.viewer else 0.0)
        loc = self.data.location_by_id[place_id]
        hand = len(obs.hand)
        cards = sum(max(0.0, 1.0 - (hand + i) / HAND_LIMIT) for i in range(loc.gain_card))
        value = sum(self._resource_value(obs, res.value) * n for res, n in loc.gains)
        value += style.card * cards + style.point * loc.gain_vp + 1.2 * loc.gain_any
        value += style.journey * loc.journey_cost * 1.2
        if loc.effect:
            value += 1.5
        return value

    def _choice_value(self, obs: Observation, action: Choose) -> float:
        """Options are ids, resources, plays and flags; prefer cards and resources worth having,
        and the cheapest to lose when the decision gives something up."""
        giving = any(w in obs.pending_kind for w in DISCARD_WORDS)
        value = 0.0
        for part in _flatten(action.option):
            if part in self.data.card_by_id:
                card = self.data.card_by_id[part]
                value += card.base_points + self.style.category.get(card.category, 0.0)
            elif part in {r.value for r in Resource}:
                value += self.style.resource[part]
            elif part == "play":
                value += 3.0
            elif part in ("done", "none", "GONE"):
                value -= 2.0
        return -value if giving else value


def _flatten(option):
    if isinstance(option, (tuple, list)):
        for item in option:
            yield from _flatten(item)
    elif isinstance(option, str):
        yield option


def _free_workers(obs: Observation) -> int:
    me = obs.players[obs.viewer]
    return me.workers_total - len(me.deployed) - sum(c.workers for c in me.city)


def make_bot(name: str, data: GameDataLoader, seed: int = 0) -> ScriptedBot:
    return ScriptedBot(STYLES[name], data, seed)
