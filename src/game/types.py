"""Enums shared by the game engine."""
from enum import Enum


class Resource(str, Enum):
    TWIG = "twig"
    RESIN = "resin"
    PEBBLE = "pebble"
    BERRY = "berry"


class CardCategory(str, Enum):
    """Card color. Traveler is tan, Production green, Destination red,
    Governance blue, Prosperity purple."""

    TRAVELER = "traveler"
    PRODUCTION = "production"
    DESTINATION = "destination"
    GOVERNANCE = "governance"
    PROSPERITY = "prosperity"


class CardKind(str, Enum):
    CRITTER = "critter"
    CONSTRUCTION = "construction"


class LocationKind(str, Enum):
    BASIC = "basic"
    FOREST = "forest"
    HAVEN = "haven"
    JOURNEY = "journey"


class Occupancy(str, Enum):
    """EXCLUSIVE holds one worker, SHARED any number. FOREST holds one worker
    with 2 or 3 players and two workers from different players with 4."""

    EXCLUSIVE = "exclusive"
    SHARED = "shared"
    FOREST = "forest"


class EventKind(str, Enum):
    BASIC = "basic"
    SPECIAL = "special"


class Season(int, Enum):
    WINTER = 0
    SPRING = 1
    SUMMER = 2
    AUTUMN = 3
