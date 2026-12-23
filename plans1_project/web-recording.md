# Recording a game from the web Everdell

The recorder is `tools/web_recorder.js`. It reads the same JSON the game page already receives and
the game inputs the page sends. It removes every `playerSecret` before logging, and it changes nothing
in the game.

## Steps
1. Start a base-game 2-player game in the forked web game. Do not enable expansions.
2. Open the game page as one player and wait for it to load. If you play both seats, open the other
   seat in a second tab or browser window.
3. Open the browser console (F12), paste the whole of `tools/web_recorder.js`, press Enter. It prints
   "Everdell recorder installed". Do this before taking any action, and again in the other tab.
4. Play the game to the end. Avoid Undo where you can; an undone move is dropped by the importer but
   makes the log harder to read.
5. When the game is over, run `__everdellDownload()` in each tab. Keep both files.
6. Note who played each seat and how strong they are (for example "experienced"), and put the files
   in `data/games/web/`.

## Why both seats
The page shows a player only their own hand until the game ends. With both tabs recorded, the importer
can see every hand at every step, which lets it reproduce the cards drawn.

## Status
The recorder is verified on the live web game: one real Seat A move was captured as `initial`, `action` and `update` entries with no secrets (`data/games/web/sample-seatA-first-move.json`). The importer (`src/game/webimport.py`) is written against these logs.

## Importing
Save one log per seat, put them in `data/games/web/`, then run
`python -m tools.import_web_game <seatA log> <seatB log> --id <name> --player "Seat A:human:<strength>" --player "Seat B:human:<strength>"`.
The record is saved to `data/games/web_games.jsonl` after it replays through the engine.

Supported web inputs: `PLACE_WORKER`, `PLAY_CARD` (base cost, paired free play, Crane, Innkeeper,
Judge and Dungeon payments), `CLAIM_EVENT`, `PREPARE_FOR_SEASON`, `VISIT_DESTINATION_CARD`, and the follow-up
`SELECT_*` and `DISCARD_CARDS` inputs. Every other input stops the import and names itself, so each new
feature is added when a recorded game uses it. Not yet seen in a real game: the Fool target. Game 2 found four rule differences, recorded as A42 to A45 in `assumptions.md`.
Game 3 is a whole game against the web bot. It added `GAME_END` (the engine's pass), the web spelling
"Cemetary", and prompts answered with nothing (a declined Monk or Peddler), which the importer carries
forward until a later answer shows which engine choices they were. It found one more rule difference, A46. The engine's final scores match the web game's score
panel (57 and 25), including 7 points from two Journeys scored at the end.

## Divergence log (requirement 7.6)
- `game1`, 8 steps (worker placements, two Farms played from the Meadow and from hand, two Wives played
  free by occupying the Farm): no divergence. Resources, hands, city, meadow, deck count and discard
  count match the web state after every step.

## Playing against a bot

`tools/web_bot.js` (with `tools/web_bot_data.js`, built by `python -m tools.build_web_bot_data`) plays one seat
from inside that seat's browser tab, so the player secret stays in the browser. Copy the three files to
`public/` in the web game; `_document.tsx` loads them after the recorder. Open Seat B's link and press
"Let the bot play this seat" (bottom right), then play Seat A in its own tab. Adding `&bot=1` to a seat link
starts the bot with the page. The bot also ends the game for its seat when nothing else is left. The bot proposes moves best first
and the server refuses illegal ones, so a refused move changes nothing and is not logged. It stops by itself
at an input it cannot answer. It does not yet visit destination cards. Save both logs as usual.
