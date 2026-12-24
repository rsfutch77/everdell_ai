# Everdell-ML: Claude Instructions

## Bash Tool Rules
- Do NOT write Python code inside Bash tool calls (no `python -c`, no inline scripts)
- To run Python: create a dedicated `.py` file, then call it with `python path/to/file.py`

## Code Style
- Keep files under ~500 lines where possible
- Dependency direction is strict: `game/` <- `ai/` <- `analysis/` <- `ui/`; never import upward
- No wildcard imports (`from module import *`)
- Raise `IllegalActionError` for illegal game states, never silently ignore them
- Use Python `logging`, not bare `print`, for all diagnostic output
- No tkinter or matplotlib imports under `src/game/` or `src/ai/`

## Workflow
- Milestone workflow: write milestone, plan review, implement, check off, code review, user test
- All card, location and event data lives in `data/` as CSVs; load via `GameDataLoader`, never hardcode game constants
- Card effects are code in `src/game/effects.py`, keyed by `card_id`, and each is checked against the printed rulebook
- Config lives in `config/` as JSON files
- State is never mutated in place: all game functions return new `GameState` instances
- Entry points: `src/train.py`, `src/recommend.py`, `src/analyze.py`
- Run tests with `pytest` from the project root (config in `pytest.ini`)
- Follow-ups become `[ ]` items in `plans1_project/2-requirements.md`, under the section they belong to, with the next free number there. Not in prose, not only in a chat message.
- Comments and docs state present-tense facts about the code, not a record of how it got there. No em-dashes in new text.
- Long runs go in the background and write to `output/`, never to the terminal.
- Tests write only to temporary directories, never to `output/` or `models/`.
- Anything unverified against the desktop game or the rulebook goes in `plans1_project/assumptions.md`.

## Key Design Decisions
- Base game only, no expansions. 2 players first, then 3 and 4 as follow-ups.
- Rules source of truth: the desktop Everdell game (Steam). Where it and the printed 2nd printing rulebook or the web game differ, the engine follows the desktop game. Card stats are generated from structured fields by `tools/build_card_data.py`; effects are hand-written, rulebook-checked, and corrected where a recorded desktop game shows otherwise.
- The agent never sees an opponent's hand or the deck order. Move previews that draw cards sample from unseen cards.
- Opponents' turns alternate clockwise, one action per turn. Passing is permanent.
- Follow the Fromage project (`../../fromage_workspace/fromage`) for the agent, evaluation and training design, and `../../crucible_workspace/crucible/docs/board-game-training-guide.md` for the training steps.
