"""Every way a player can pay for a card.

Each ability (paired free play, Crane, Innkeeper, Judge, Dungeon, a discount from a
location) is used alone and never combined with another."""
from dataclasses import replace

from src.game.actions import Payment, PaymentKind
from src.game.city import remove_from_city
from src.game.data_loader import CardDef, GameDataLoader
from src.game.state import CityCard, PlayerState, Resources
from src.game.types import CardKind, Resource

CRANE = "CRANE"
INNKEEPER = "INNKEEPER"
JUDGE = "JUDGE"
DUNGEON = "DUNGEON"
RANGER = "RANGER"
REDUCTION = 3
DUNGEON_CELLS = 1
DUNGEON_CELLS_WITH_RANGER = 2

Vec = tuple[int, int, int, int]


def _cost_vec(card: CardDef) -> Vec:
    return (card.cost_of(Resource.TWIG), card.cost_of(Resource.RESIN),
            card.cost_of(Resource.PEBBLE), card.cost_of(Resource.BERRY))


def reduced_costs(cost: Vec, amount: int) -> list[Vec]:
    """Every cost reachable by removing `min(amount, total)` units from `cost`, in any split."""
    left = min(amount, sum(cost))
    found: set[Vec] = set()

    def walk(i: int, remaining: int, current: tuple[int, ...]) -> None:
        if i == len(cost):
            if remaining == 0:
                found.add(_as_vec(current))
            return
        for take in range(min(cost[i], remaining) + 1):
            walk(i + 1, remaining - take, current + (cost[i] - take,))

    walk(0, left, ())
    return sorted(found)


def _as_vec(values: tuple[int, ...]) -> Vec:
    return (values[0], values[1], values[2], values[3])


def dungeon_cells(player: PlayerState) -> int:
    return DUNGEON_CELLS_WITH_RANGER if player.find_card(RANGER) else DUNGEON_CELLS


def _free_cell(player: PlayerState) -> bool:
    dungeon = player.find_card(DUNGEON)
    return dungeon is not None and len(dungeon.prisoners) < dungeon_cells(player)


ANY_CRITTER_HOST = "EVERTREE"


def _paired_enablers(player: PlayerState, card: CardDef) -> list[str]:
    """The unoccupied Constructions in the city that make the Critter `card` free: its own pair, and the
    Evertree, which any Critter may occupy."""
    if card.kind is not CardKind.CRITTER:
        return []
    free = {c.card_id for c in player.city if not c.occupied}
    return [host for host in (card.pair, ANY_CRITTER_HOST) if host and host in free]


class _Collector:
    """Collects distinct affordable payments in the order they are added."""

    def __init__(self, player: PlayerState):
        self.player = player
        self.options: list[Payment] = []
        self._seen: set[Payment] = set()

    def add(self, kind: PaymentKind, vec: Vec, use: str = "", tuck: str = "") -> None:
        payment = Payment(kind, Resources(*vec), use, tuck)
        if payment not in self._seen and self.player.resources.covers(payment.cost):
            self._seen.add(payment)
            self.options.append(payment)


def payment_options(player: PlayerState, card: CardDef, data: GameDataLoader) -> list[Payment]:
    """All legal ways for `player` to pay for `card` when playing it normally.

    The city space check is not made here; see `settle_payment`."""
    cost = _cost_vec(card)
    out = _Collector(player)
    out.add(PaymentKind.BASE, cost)
    for enabler in _paired_enablers(player, card):
        out.add(PaymentKind.PAIRED, (0, 0, 0, 0), use=enabler)
    if card.kind is CardKind.CONSTRUCTION and player.find_card(CRANE):
        for vec in reduced_costs(cost, REDUCTION):
            out.add(PaymentKind.CRANE, vec, use=CRANE)
    if card.kind is CardKind.CRITTER and player.find_card(INNKEEPER) and cost[3] > 0:
        out.add(PaymentKind.INNKEEPER,
                (cost[0], cost[1], cost[2], max(0, cost[3] - REDUCTION)), use=INNKEEPER)
    if player.find_card(JUDGE):
        for i in range(4):
            for j in range(4):
                if i != j and cost[i] > 0:
                    swapped = list(cost)
                    swapped[i] -= 1
                    swapped[j] += 1
                    out.add(PaymentKind.JUDGE, _as_vec(tuple(swapped)), use=JUDGE)
    if _free_cell(player):
        second_cell = len(player.find_card(DUNGEON).prisoners) >= 1
        critters = sorted({c.card_id for c in player.city
                           if data.card_by_id[c.card_id].kind is CardKind.CRITTER
                           and not (second_cell and c.card_id == RANGER)})  # the Ranger cannot fill the second cell
        for tucked in critters:
            for vec in reduced_costs(cost, REDUCTION):
                out.add(PaymentKind.DUNGEON, vec, use=DUNGEON, tuck=tucked)
    return out.options


def discount_options(player: PlayerState, card: CardDef, amount: int) -> list[Payment]:
    """Ways to pay when a location or card takes `amount` of any resources off the cost."""
    out = _Collector(player)
    for vec in reduced_costs(_cost_vec(card), amount):
        out.add(PaymentKind.DISCOUNT, vec)
    return out.options


def free_payment() -> Payment:
    return Payment(PaymentKind.FREE, Resources())


def settle_payment(player: PlayerState, payment: Payment) -> tuple[PlayerState, tuple[str, ...]]:
    """Apply a payment to `player`. Returns the new player and any cards sent to the discard pile.

    Resources are spent, a paired card is marked occupied, a Crane or Innkeeper is
    discarded, and a tucked Critter moves from the city to the Dungeon."""
    player = replace(player, resources=player.resources.minus(payment.cost))
    discarded: tuple[str, ...] = ()
    if payment.kind is PaymentKind.PAIRED:
        player = _mark_occupied(player, payment.use_card)
    elif payment.kind in (PaymentKind.CRANE, PaymentKind.INNKEEPER):
        player = remove_from_city(player, payment.use_card)
        discarded = (payment.use_card,)
    elif payment.kind is PaymentKind.DUNGEON:
        player = remove_from_city(player, payment.tuck)
        city = tuple(
            replace(c, prisoners=c.prisoners + (payment.tuck,)) if c.card_id == DUNGEON else c
            for c in player.city
        )
        player = replace(player, city=city)
    return player, discarded


def _mark_occupied(player: PlayerState, card_id: str) -> PlayerState:
    city: list[CityCard] = list(player.city)
    for i, c in enumerate(city):
        if c.card_id == card_id and not c.occupied:
            city[i] = replace(c, occupied=True)
            return replace(player, city=tuple(city))
    raise ValueError(f"no unoccupied {card_id} in the city")
