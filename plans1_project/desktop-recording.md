# Recording a game from the desktop Everdell

The desktop game (Dire Wolf Digital, Steam) plays against built-in AI opponents. It writes its whole
state to disk while a game is in progress, so a game against its AI can be recorded with no access
to the game's memory or network.

## What the game writes
Folder: `%USERPROFILE%\AppData\LocalLow\Dire Wolf Digital\Everdell`.
- `savedgames\<gameID>.json`: the whole table, rewritten each time the human answers a prompt. It holds
  every hand, the deck in order, the discard pile, the Meadow, each player's city, resources, point
  tokens, season and workers, and the events. The game deletes this file when the game ends.
- `output_log_fresh.txt`: one line per decision by either player, naming the card or place chosen,
  and one line per save.

## Steps
1. Start the recorder before the game: `python -m tools.desktop_recorder`. It copies each new version
   of the save and the log to `output/desktop/<gameID>-<createdAt>/` and logs to `output/desktop/recorder.log`.
2. Start a base-game 2-player game against one AI at the hardest setting (`aiLevel` 2 in the save, A53). The first save is taken at the human's first
   prompt, which is where the record starts.
3. Play to the end. Leave the recorder running until the final scores show.
4. Note the final scores. The last save is taken before the closing passes, so the scores on screen
   are the check on the import.
5. Import: `python -m tools.import_desktop_game output/desktop/<folder> --id desktop-gameN --player "<AI name>:bot:desktop-ai-<level>" --player "<your name>:human:<strength>"`.
   Players are given in seat order, which is the order the save lists them.

The import reduces the folder (about 100 MB) to `data/games/desktop/<id>.json` (about 200 KB: one table
per save in engine ids, and the decisions between saves) and writes the records to
`data/games/desktop_games.jsonl`. Passing the reduced file in place of the folder imports it again.

## How the import works
The engine starts from the first save. For each later save the importer searches the engine's legal
moves, limited to the cards and places the log names for that stretch, for the moves that turn one
save into the next. Hands, cities, resources, point tokens, seasons, workers, events, the Meadow and
the deck and discard counts must all match. A save taken in the middle of an action (a card chosen
but not paid for) has no engine state; its decisions are carried to the next save. The moves after
the last save come from the log alone and are played only while one legal move fits.

Where the desktop game's resource counts cannot be reached by legal moves, the record is cut: it ends
there, and a new record `<id>-partN` starts from the engine state with the save's resource counts.
Any other mismatch stops the import with the save number, the decisions and the fields that differ.

## Divergence log (requirement 7.6)
- `desktop-game1`: 2 players, the AI "Gale" (AI level 2) against an experienced human, 94 saves.
  Gale won 59 to 46, and the engine's final scores are 59 and 46. Three rule differences were found
  and the engine follows the desktop game on each: A47 (Meadow refill after the summer take), A48
  (Ranger and events), A49 (any Critter may occupy the Evertree). The desktop AI made two Peddler
  trades the card does not allow (A50), so the game is three records: 45, 46 and 35 steps.

## Open points
- The `Market` place on the board (A52).
- Only 2-player games against one AI have been recorded. With three AIs the save format is the same;
  the importer has not been run on one.
