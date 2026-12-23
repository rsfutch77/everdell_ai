"""Names and inputs of the web Everdell, translated for the engine."""
import json
from collections import Counter
from dataclasses import dataclass

from src.game.actions import Action, CardSource, ClaimEvent, Pass, PaymentKind, PlaceWorker, PlayCard, PrepareForSeason
from src.game.data_loader import GameDataLoader
from src.game.locations import card_place
from src.game.state import Resources
from src.game.types import LocationKind, Resource, Season

SEASONS = {"Winter": Season.WINTER, "Spring": Season.SPRING, "Summer": Season.SUMMER, "Autumn": Season.AUTUMN}
NUMBER_WORDS = {"3": "three", "4": "four"}
PAYMENT_CARD_KINDS = {"Crane": PaymentKind.CRANE, "Innkeeper": PaymentKind.INNKEEPER, "Judge": PaymentKind.JUDGE}
RESOURCE_WORDS = {r.value.upper(): r.value for r in Resource}
WEB_SPELLINGS = {"Cemetary": "Cemetery"}  # the web game's spelling: the printed card name
SIMPLE_INPUTS = ("PLACE_WORKER", "PLAY_CARD", "CLAIM_EVENT", "PREPARE_FOR_SEASON", "VISIT_DESTINATION_CARD", "GAME_END")


class WebImportError(Exception):
    """The logs cannot be turned into a faithful record. The message says where and why."""


class Names:
    """Web names to engine ids."""

    def __init__(self, data: GameDataLoader):
        self.card = {c.name: c.card_id for c in data.cards}
        self.card.update({web: self.card[name] for web, name in WEB_SPELLINGS.items()})
        self.location = {}
        for loc in data.locations:
            kinds = (LocationKind.BASIC, LocationKind.FOREST)
            web = loc.location_id.split("_", 1)[1] if loc.kind in kinds else loc.location_id
            self.location[web] = loc.location_id
        self.event = {e.name.lower(): e.event_id for e in data.events}

    def card_id(self, name: str) -> str:
        if name not in self.card:
            raise WebImportError(f"unknown card name {name!r}")
        return self.card[name]

    def location_id(self, name: str) -> str:
        if name not in self.location:
            raise WebImportError(f"unknown location {name!r}")
        return self.location[name]

    def event_id(self, name: str) -> str:
        count, _, rest = name.partition(" ")
        key = f"{NUMBER_WORDS[count]} {rest}".lower() if count in NUMBER_WORDS else name.lower()
        if key not in self.event:
            raise WebImportError(f"unknown event {name!r}")
        return self.event[key]

    def atoms(self, value) -> set[str]:
        """Engine ids and resource names mentioned anywhere in a web selection."""
        found: set[str] = set()
        if isinstance(value, dict):
            for key, item in value.items():
                if key in RESOURCE_WORDS and item:
                    found.add(RESOURCE_WORDS[key])
                found |= self.atoms(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                found |= self.atoms(item)
        elif isinstance(value, str):
            if value in RESOURCE_WORDS:  # a resource picked from a list of options (Husband)
                found.add(RESOURCE_WORDS[value])
            for table in (self.card, self.location):
                if value in table:
                    found.add(table[value])
        return found


def resources_of(web: dict) -> Resources:
    return Resources(twig=web.get("TWIG", 0), resin=web.get("RESIN", 0), pebble=web.get("PEBBLE", 0),
                     berry=web.get("BERRY", 0))


def head_action(web_input: dict, legal: list[Action], names: Names, player_ids: list[str]) -> Action:
    """The engine action for a web input that starts something (a worker, a card, an event, a season)."""
    kind, options = web_input["inputType"], web_input.get("clientOptions") or {}
    if kind == "PREPARE_FOR_SEASON":
        wanted: list[Action] = [PrepareForSeason()]
    elif kind == "GAME_END":
        wanted = [Pass()]
    elif kind == "PLACE_WORKER":
        wanted = [PlaceWorker(names.location_id(options["location"]))]
    elif kind == "VISIT_DESTINATION_CARD":
        card = options["playedCard"]
        wanted = [PlaceWorker(card_place(player_ids.index(card["cardOwnerId"]), names.card_id(card["cardName"])))]
    elif kind == "CLAIM_EVENT":
        wanted = [ClaimEvent(names.event_id(options["event"]))]
    elif kind == "PLAY_CARD":
        wanted = _play_candidates(options, names, legal)
    else:
        raise WebImportError(f"unsupported web input {kind}")
    found = [a for a in legal if a in wanted]
    if not found:
        raise WebImportError(f"{kind} {json.dumps(options)[:160]} is not legal in the engine")
    if len(found) > 1:
        raise WebImportError(f"{kind} matches {len(found)} engine actions: {found[:3]}")
    return found[0]


def _play_candidates(options: dict, names: Names, legal: list[Action]) -> list[Action]:
    card_id = names.card_id(options["card"])
    source = CardSource.MEADOW if options.get("source") == "MEADOW" else CardSource.HAND
    pay = options["paymentOptions"]
    cost = resources_of(pay.get("resources") or {})
    matches = [a for a in legal if isinstance(a, PlayCard) and a.card_id == card_id and a.source is source
               and a.payment.cost == cost]
    if pay.get("useAssociatedCard"):
        return [a for a in matches if a.payment.kind is PaymentKind.PAIRED]
    if pay.get("cardToDungeon"):
        return [a for a in matches if a.payment.kind is PaymentKind.DUNGEON]
    if pay.get("cardToUse"):
        return [a for a in matches if a.payment.kind is PAYMENT_CARD_KINDS.get(pay["cardToUse"])]
    return [a for a in matches if a.payment.kind is PaymentKind.BASE]


def option_atoms(option) -> list[str]:
    """Engine ids and resource names inside one `Choose` option."""
    if isinstance(option, str):
        return [option]
    if isinstance(option, (tuple, list)):
        return [a for item in option for a in option_atoms(item)]
    use = [getattr(option, name, "") for name in ("use_card", "tuck")]
    return [u for u in use if u]


def option_fits(option, allowed: set[str], vocabulary: set[str]) -> bool:
    """False when the option names a card, place or resource the web player did not pick."""
    return all(atom in allowed for atom in option_atoms(option) if atom in vocabulary)


def counter_gains(before: Counter, after: Counter) -> list[str]:
    return sorted((after - before).elements())
