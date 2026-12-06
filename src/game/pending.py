"""The stack of effect steps and decisions waiting to run.

Effects push `Pending` steps. A handler either runs automatically (no options
function) or asks the acting player to choose among the options it lists. When a
decision has one option it is taken at once and when it has none it is skipped, so the
agent is only asked real questions."""
from dataclasses import replace
from typing import Callable

from src.game.actions import Choose
from src.game.data_loader import GameDataLoader
from src.game.errors import IllegalActionError
from src.game.state import GameState, Pending

Option = int | str | tuple
OptionsFn = Callable[[GameState, Pending, GameDataLoader], list[Option]]
ResolveFn = Callable[[GameState, Pending, "Option | None", GameDataLoader], GameState]

_HANDLERS: dict[str, tuple[OptionsFn | None, ResolveFn]] = {}


def handler(kind: str, options: OptionsFn | None = None) -> Callable[[ResolveFn], ResolveFn]:
    """Register the resolve function for `kind`. With no `options`, the step runs automatically.

    The resolve function receives the state with the step already removed from the stack."""
    def register(resolve: ResolveFn) -> ResolveFn:
        if kind in _HANDLERS:
            raise ValueError(f"pending kind registered twice: {kind}")
        _HANDLERS[kind] = (options, resolve)
        return resolve
    return register


def push(state: GameState, *steps: Pending) -> GameState:
    """Put `steps` on top of the stack; the first of them resolves first."""
    return replace(state, pending=tuple(steps) + state.pending)


def _pop(state: GameState) -> GameState:
    return replace(state, pending=state.pending[1:])


def options(state: GameState, data: GameDataLoader) -> list[Option] | None:
    """The options for the top step, or None when it runs automatically or nothing is pending."""
    if not state.pending:
        return None
    options_fn, _ = _HANDLERS[state.pending[0].kind]
    return None if options_fn is None else options_fn(state, state.pending[0], data)


def settle(state: GameState, data: GameDataLoader) -> GameState:
    """Run steps until one needs a real decision or the stack is empty."""
    while state.pending:
        step = state.pending[0]
        options_fn, resolve = _HANDLERS[step.kind]
        if options_fn is None:
            state = resolve(_pop(state), step, None, data)
            continue
        found = options_fn(state, step, data)
        if not found:
            state = _pop(state)
        elif len(found) == 1:
            state = resolve(_pop(state), step, found[0], data)
        else:
            return state
    return state


def choices(state: GameState, data: GameDataLoader) -> list[Choose]:
    return [Choose(o) for o in (options(state, data) or [])]


def apply_choice(state: GameState, choice: Choose, data: GameDataLoader) -> GameState:
    """Answer the decision on top of the stack, then run on to the next one."""
    legal = options(state, data)
    if not legal or choice.option not in legal:
        raise IllegalActionError(f"illegal choice {choice.option!r} for {state.pending[0].kind if state.pending else 'nothing'}")
    step = state.pending[0]
    _, resolve = _HANDLERS[step.kind]
    return settle(resolve(_pop(state), step, choice.option, data), data)
