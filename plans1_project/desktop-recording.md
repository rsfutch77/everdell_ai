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

## Driving the game from a script
`tools/desktop_driver.py` finds the Everdell window, captures only that window to
`output/desktop/screens/`, and sends it mouse input. Before the first input of a session
`tools/takeover_banner.py` shows an amber banner above the game window that counts down and then
stays up while the script has the mouse. A click on the banner stops the script, and so does moving
the mouse to a screen corner.

`tools/desktop_bot.py` plays whole games with a scripted bot:

    python -m tools.desktop_recorder                 # leave running
    python -m tools.desktop_bot --games 10           # from the Local Play screen, or with a game open

Each turn the bot reads the recorder's newest save. The save holds the prompt the human is shown
(attribute 500054 on the human's Player entity: prompt id, counter, valid target entities) and the
list of changes since the save before. The game's log file trails the game by 20 seconds or more,
so the bot does not use it while playing. The engine state is rebuilt from the saves
(`src.game.desktop.track`), the scripted bot picks among the legal moves that the bot knows how to
make on screen, and the input is repeated when no new save follows it. After its pass the bot waits
for the game to end, copies the log into the recording folder, and starts the next game.

Positions are in `tools/desktop_screen.py` as fractions of a 1920 by 1080 window with the camera
where the "move the camera to your city" button leaves it. The bot clicks that button before each
turn, because the camera moves during the opponent's turn and for prompts about its city.

| What | Input |
| --- | --- |
| Local Play to a new game | click Solo Play, then Create Game (keeps the last settings: Hard, no expansions, one AI) |
| Place a worker | drag the waiting worker onto the place's paw print (a click only shows a tooltip) |
| Play a card | drag it from the hand or the Meadow onto open board |
| End the turn, end a choosing | click the tick; no tick is asked after a move that showed hidden cards |
| Prepare for Season, Pass | click the stone button; a "cards you can play" warning may follow, answered Yes |
| Summer Meadow draw | click a Meadow card, tick when done |
| Production order | click the offered card in the city |
| Miner Mole | click the card in the opponent's city; the camera moves there by itself |
| Ruins | click the Construction in the city |
| Woodcarver, Doctor | arrows set the amount, then Confirm; Skip pays nothing |
| "Received Card" notice | click Confirm; it covers the board and is not in the save, so the bot looks for its green button |
| Result panel | click Continue; it leads to the Local Play screen |

The hand is drawn right-aligned and squeezed above 7 cards. The Meadow keeps a card in its slot and
puts a new card in the first empty slot. A city is drawn grouped by colour (Destination, Production,
Governance, Prosperity) and in play order within a colour, 9 cards to a row for the bot's city.

The bot does not yet make: plays with a choice of payment or a target, Haven, Journey, events,
visits to city cards, and any move whose follow-up prompt it does not know. It stops with a capture
in `output/desktop/screens/bot-last.png` at a prompt it does not know. Games 2 and 3 were played to
the end this way (Hard AI 60 to 25 and 52 to 19).

## Recorded games in the repository

`python -m tools.desktop_export` writes each game under `output/desktop/` as a compact recording in
`data/games/desktop/game-<createdAt>.json`. The compact form holds the tables and log text the importer
reads and none of the save's account fields. The raw saves, the bot's screen captures and its logs stay
in `output/`, which git ignores. `load_recording` reads a compact recording back for `import_recording`.

## Desktop bot

`python -m tools.desktop_bot --explore --games N --warn 4` plays N games against the desktop AI from the
Local Play screen, with `tools.desktop_recorder` running beside it. It needs the game in a 1920x1080
window. Explore mode prefers kinds of move not yet listed in `output/desktop/explored.json`. The bot
writes each decision to `output/desktop/bot-decisions.jsonl` and stops with a reason when a prompt is
unknown, an input does nothing, or the same prompt repeats four times. Open work: requirements 7.27 to 7.33.
