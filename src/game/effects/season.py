"""Prepare for Season: bring workers home, grow the worker population, and the season's bonus."""
from src.game.board import remove_from_meadow, replenish_meadow
from src.game.data_loader import GameDataLoader
from src.game.effects.common import add_to_hand_or_discard, edit
from src.game.effects.core import production_pendings, replace_city_card
from src.game.effects.destination import copyable_locations
from src.game.pending import handler, push
from src.game.state import HAND_LIMIT, GameState, Pending
from src.game.types import LocationKind, Season

NEW_WORKERS = {Season.SPRING: 1, Season.SUMMER: 1, Season.AUTUMN: 2}
PRODUCTION_SEASONS = (Season.SPRING, Season.AUTUMN)
SUMMER_MEADOW_CARDS = 2
CLOCK_TOWER = "CLOCK_TOWER"
DONE = ("done",)


def next_season(season: Season) -> Season | None:
    return None if season is Season.AUTUMN else Season(season + 1)


def prepare_for_season(state: GameState, player_id: int, data: GameDataLoader) -> GameState:
    """Queue the Clock Tower's option, then the season change itself."""
    return push(state, Pending("CLOCK_TOWER", player_id), Pending("SEASON_START", player_id))


USE = "use"
SKIP = ("skip",)


def _clock_tower_options(state, step, data):
    """Return one token to activate a Basic or Forest location where a worker stands."""
    player = state.player(step.player)
    tower = player.find_card(CLOCK_TOWER)
    if tower is None or tower.tokens <= 0:
        return []
    usable = [p for p in dict.fromkeys(player.deployed) if _is_copyable_location(state, p, data)]
    return [(USE, p) for p in usable] + [SKIP] if usable else []


def _is_copyable_location(state: GameState, place: str, data: GameDataLoader) -> bool:
    return place in copyable_locations(state, data)


@handler("CLOCK_TOWER", options=_clock_tower_options)
def _resolve_clock_tower(state, step, option, data):
    if option == SKIP:
        return state
    index = next(i for i, c in enumerate(state.player(step.player).city) if c.card_id == CLOCK_TOWER)
    state = replace_city_card(state, step.player, index, tokens=state.player(step.player).city[index].tokens - 1)
    return push(state, Pending("LOCATION", step.player, (option[1],)))


@handler("SEASON_START")
def _resolve_season_start(state, step, option, data):
    """Recall every worker, enter the next season, and queue that season's bonus."""
    player_id = step.player
    player = state.player(player_id)
    season = next_season(player.season)
    stay = tuple(p for p in player.deployed if p in data.location_by_id and data.location_by_id[p].kind is LocationKind.JOURNEY)
    state = edit(state, player_id, season=season, deployed=stay,
                 workers_total=player.workers_total + NEW_WORKERS[season])
    steps: list[Pending] = []
    if season in PRODUCTION_SEASONS:
        steps.extend(production_pendings(state, player_id, data))
    if season is Season.SUMMER:
        steps.append(Pending("MEADOW_TAKE", player_id, (SUMMER_MEADOW_CARDS,)))
    return push(state, *steps)


def _meadow_options(state, step, data):
    """Meadow cards while the hand has room; the player may stop early ("up to 2 cards")."""
    room = len(state.player(step.player).hand) < HAND_LIMIT
    return (list(dict.fromkeys(state.meadow)) if room else []) + [DONE]


@handler("MEADOW_TAKE", options=_meadow_options)
def _resolve_meadow_take(state, step, option, data):
    """args: (cards still to take,). The meadow is refilled once the taking is over."""
    if option == DONE:
        return replenish_meadow(state)
    state = remove_from_meadow(state, (option,))
    state = add_to_hand_or_discard(state, step.player, option)
    remaining = step.args[0] - 1
    return push(state, Pending("MEADOW_TAKE", step.player, (remaining,))) if remaining else replenish_meadow(state)
