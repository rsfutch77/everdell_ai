"""Action types a player can take, and the payment attached to playing a card."""
from dataclasses import dataclass
from enum import Enum

from src.game.state import Resources


class CardSource(str, Enum):
    HAND = "hand"
    MEADOW = "meadow"


class PaymentKind(str, Enum):
    BASE = "base"  # pay the printed cost
    PAIRED = "paired"  # free, by occupying the paired card already in the city
    CRANE = "crane"  # discard a Crane, cost reduced by 3 of any resource
    INNKEEPER = "innkeeper"  # discard an Innkeeper, berry cost reduced by 3
    JUDGE = "judge"  # swap one resource of the cost for another
    DUNGEON = "dungeon"  # tuck a Critter under a Dungeon, cost reduced by 3 of any
    DISCOUNT = "discount"  # a location or card grants a reduction of any resources
    FREE = "free"  # a location or card plays the card for nothing


@dataclass(frozen=True)
class Payment:
    """How a card is paid for.

    `cost` is the resources actually spent. `use_card` is the city card consumed or
    marked by the payment: the occupied card for PAIRED, the discarded card for CRANE
    and INNKEEPER, the Dungeon for DUNGEON. `tuck` is the Critter put under the Dungeon."""

    kind: PaymentKind
    cost: Resources
    use_card: str = ""
    tuck: str = ""


@dataclass(frozen=True)
class PlayCard:
    """Play a card from hand or meadow. `target` is the player whose city receives the
    card, set only for the Fool (an opponent); None means the acting player's own city."""

    card_id: str
    source: CardSource
    payment: Payment
    target: int | None = None


@dataclass(frozen=True)
class Pass:
    """Finish the game for this player. A passed player takes no further turns."""


@dataclass(frozen=True)
class PlaceWorker:
    """Send a worker to a basic, forest, Haven or Journey location."""

    location_id: str


@dataclass(frozen=True)
class ClaimEvent:
    """Put a worker on a basic or special event whose requirements the player meets."""

    event_id: str


@dataclass(frozen=True)
class PrepareForSeason:
    """Bring all workers home and move to the next season. Needs every worker placed."""


@dataclass(frozen=True)
class Choose:
    """Answer the decision at the top of `GameState.pending`. `option` is one of the
    values `src.game.pending.options` lists for it."""

    option: int | str | tuple


Action = PlayCard | PlaceWorker | ClaimEvent | PrepareForSeason | Pass | Choose
