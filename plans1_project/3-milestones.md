# Milestones

---

## Milestone 1: Data, Types and Loader
- **Focus**: All game data in CSV, enums, typed loader, tests.

### Plan Review
- [x] Verify that the feature plan fully describes the intended feature, ensuring all details are present and unambiguous.
- [x] Confirm that all aspects of the feature plan are adequately addressed and covered by the defined requirements.
- [x] Ensure that all requirements pertinent to the feature are properly organized and allocated to the correct milestones.
- [x] Check that the files designated as outputs for the milestone are capable of completely containing the features planned for that specific milestone.
- [x] Define convenient feature flags.

### Outputs
- `data/cards.csv` (done), `data/locations.csv`, `data/events.csv`
- `src/game/types.py`, `src/game/data_loader.py`
- `tests/test_data_loader.py`

### Coding Tasks
- [x] 1.1 Generate `data/cards.csv`
- [x] 1.2 `data/locations.csv`
- [x] 1.3 `data/events.csv`
- [x] 1.4 `src/game/types.py`
- [x] 1.5 `GameDataLoader`
- [x] 1.6 `tests/test_data_loader.py`

#### Code Review Tasks
- [x] Review if you made any files that are too long, try to keep them below around 500 lines
- [x] Review for duplicated code and try to consolidate and use imports instead
- [x] Review if you made any changes that need to be propagated to requirements, milestones, or plans
- [x] Check to make sure we have explicit imports and minimal coupling

---

## Milestone 2: State and Setup
- **Focus**: Immutable state, 2-player setup, deck and meadow operations, JSON, hidden-information view.

### Plan Review
- [x] Verify that the feature plan fully describes the intended feature, ensuring all details are present and unambiguous.
- [x] Confirm that all aspects of the feature plan are adequately addressed and covered by the defined requirements.
- [x] Ensure that all requirements pertinent to the feature are properly organized and allocated to the correct milestones.
- [x] Check that the files designated as outputs for the milestone are capable of completely containing the features planned for that specific milestone.
- [x] Define convenient feature flags.

### Outputs
- `src/game/state.py`, `src/game/board.py`, `src/game/observation.py`, `src/game/errors.py`
- `tests/test_board.py`

### Coding Tasks
- [x] 2.1 `Resources`, `CityCard`, `PlayerState`, `GameState`
- [x] 2.2 `setup_game`
- [x] 2.3 Reshuffle on empty deck (deterministic in seed and reshuffle count)
- [x] 2.4 `to_json` and `from_json`
- [x] 2.5 `observe` and `Observation`
- [x] Deck, hand-limit and meadow helpers (`draw_from_deck`, `draw_to_hand`, `remove_from_meadow`, `replenish_meadow`)

#### Code Review Tasks
- [x] Review if you made any files that are too long, try to keep them below around 500 lines
- [x] Review for duplicated code and try to consolidate and use imports instead
- [x] Review if you made any changes that need to be propagated to requirements, milestones, or plans
- [x] Check to make sure we have explicit imports and minimal coupling

---

## Milestone 3: Actions and Card Payment
- **Focus**: Action types, the rules for adding a card to a city, every way to pay for a card, and `legal_actions` / `apply_action` for playing a card and passing. Worker placement and Prepare for Season arrive in Milestone 5, card effects in Milestone 4.

### Plan Review
- [x] Verify that the feature plan fully describes the intended feature, ensuring all details are present and unambiguous.
- [x] Confirm that all aspects of the feature plan are adequately addressed and covered by the defined requirements.
- [x] Ensure that all requirements pertinent to the feature are properly organized and allocated to the correct milestones.
- [x] Check that the files designated as outputs for the milestone are capable of completely containing the features planned for that specific milestone.
- [x] Define convenient feature flags.

### Notes for the next milestones
- `apply_action` adds a played card to the city and stops. Milestone 4 inserts triggers (Historian, Shopkeeper, Courthouse) and the played card's own effect after that step.
- Play requirements that depend on card effects (Ruins needs a Construction to discard, for example) are added in Milestone 4. Until then `legal_actions` may offer those plays.
- Inn, Queen, Cemetery and the forest play space call `discount_options` and `free_payment` from Milestone 5.

### Outputs
- `src/game/actions.py`: `PlayCard`, `Pass`, `Payment`, `PaymentKind`, `CardSource`
- `src/game/city.py`: space counting, unique rule, pairing, adding a card
- `src/game/payment.py`: `payment_options`, `discount_options`, `free_payment`, `city_after_payment`
- `src/game/engine.py`: `legal_actions`, `apply_action`
- `tests/test_city.py`, `tests/test_payment.py`, `tests/test_engine.py`

### Coding Tasks
- [x] 3.1 Action and payment dataclasses
- [x] 3.2 `legal_actions` and `apply_action` (play card, pass), `IllegalActionError` on illegal input
- [x] 3.3 Payment options: base, paired free play, Crane, Innkeeper, Judge, Dungeon; discount and free modes for Inn, Queen and forest locations
- [x] 3.4 City limit 15, unique rule, Husband and Wife sharing, Wanderer takes no space, Fool played into an opponent city
- [x] 3.5 Meadow card played is replaced immediately

#### Code Review Tasks
- [x] Review if you made any files that are too long, try to keep them below around 500 lines
- [x] Review for duplicated code and try to consolidate and use imports instead
- [x] Review if you made any changes that need to be propagated to requirements, milestones, or plans
- [x] Check to make sure we have explicit imports and minimal coupling

---

## Milestone 4: Card Effects
- **Focus**: A pending-decision mechanism so effects that need a choice stay inside the pure engine, then every effect that does not depend on worker placement: Production, Traveler, Governance triggers, and Prosperity scoring. Destination effects and Ranger move to Milestone 5 with worker placement.

### Plan Review
- [x] Verify that the feature plan fully describes the intended feature, ensuring all details are present and unambiguous.
- [x] Confirm that all aspects of the feature plan are adequately addressed and covered by the defined requirements.
- [x] Ensure that all requirements pertinent to the feature are properly organized and allocated to the correct milestones.
- [x] Check that the files designated as outputs for the milestone are capable of completely containing the features planned for that specific milestone.
- [x] Define convenient feature flags.

### Outputs
- `src/game/pending.py`: decision stack, `Choose`, settle loop
- `src/game/effects/`: `core.py`, `common.py`, `production.py`, `traveler.py`, `triggers.py`
- `src/game/rules.py`: `can_play` (unique, space, Ruins requirement)
- `src/game/scoring.py`: card points and Prosperity bonuses
- `src/game/engine.py` updated: pending choices, after-play effects, turn advances only when no decision is pending
- `tests/test_pending.py`, `tests/test_production.py`, `tests/test_traveler.py`, `tests/test_triggers.py`, `tests/test_scoring.py`

### Coding Tasks
- [x] 4.1 Production cards (activate on play; `production_pendings` for Prepare for Season in Milestone 5)
- [x] 4.2 Traveler cards except Ranger
- [x] 4.3 Governance triggers (Historian, Shopkeeper, Courthouse) and Clock Tower tokens
- [x] 4.5 Prosperity end-of-game bonuses
- [x] 4.6 Pending choices for Teacher, Peddler, Doctor, Monk, Woodcarver, Undertaker, Postal Pigeon, Bard, Ruins, Chip Sweep, Miner Mole, Storehouse, Husband and Courthouse

#### Code Review Tasks
- [x] Review if you made any files that are too long, try to keep them below around 500 lines
- [x] Review for duplicated code and try to consolidate and use imports instead
- [x] Review if you made any changes that need to be propagated to requirements, milestones, or plans
- [x] Check to make sure we have explicit imports and minimal coupling

---

## Milestone 5: Locations, Events, Journey, Seasons (requirements 5.x)
- **Focus**: Worker placement and everything a worker can visit, then Prepare for Season. Built in two slices so each stays testable: 5A covers placement, basic, forest, Haven and Journey locations, seasons and the Ranger; 5B covers events and Destination cards.

### Plan Review
- [x] Verify that the feature plan fully describes the intended feature, ensuring all details are present and unambiguous.
- [x] Confirm that all aspects of the feature plan are adequately addressed and covered by the defined requirements.
- [x] Ensure that all requirements pertinent to the feature are properly organized and allocated to the correct milestones.
- [x] Check that the files designated as outputs for the milestone are capable of completely containing the features planned for that specific milestone.
- [x] Define convenient feature flags.

### Design notes
- New actions `PlaceWorker(place_id)`, `ClaimEvent(event_id)` and `PrepareForSeason`. All three end the turn like `PlayCard` once `pending` is empty.
- `PlayerState.deployed` already lists every place holding a worker. A worker standing on a Destination card or in a Cemetery or Monastery is tracked on the `CityCard`, not in `deployed`.
- Location effects are pending-stack handlers like card effects, keyed by the `effect` column in `data/locations.csv`. Fixed gains use the `gain_*` columns.
- Special event rewards are not in `events.csv`; they become hand-written effects keyed by `event_id` in `src/game/effects/events.py`, with points stored on the event as tokens (`PlayerState.event_tokens`) so they score in Milestone 6.
- Forest locations hold one worker with fewer than 4 players. Haven and Journey 2 are unlimited.
- Rules data for events and forest cards comes from a third-party implementation (ymichael/everdell, MIT) and must be checked against the printed rulebook; every difference goes in `assumptions.md`.
- Not yet sourced: Destination visit effects, Ranger, and the Prepare for Season rules per season. These are written from the rulebook text already read and logged as assumptions.

### Outputs
- `src/game/actions.py`: `PlaceWorker`, `ClaimEvent`, `PrepareForSeason`
- `src/game/locations.py`: occupancy checks and fixed gains
- `src/game/effects/locations.py`, `effects/destination.py`, `effects/events.py`, `effects/season.py`
- `src/game/engine.py` updated: new actions in `legal_actions` and `apply_action`
- `tests/test_locations.py`, `tests/test_season.py`, `tests/test_events.py`, `tests/test_destination.py`

### Coding Tasks
- [x] 5.1 Basic and forest locations, `PlaceWorker`
- [x] 5.2 Haven and Journey
- [x] 5.3 Basic and special events, `ClaimEvent`
- [x] 5.4 Prepare for Season: worker growth, Production activation, summer meadow draw 
- [x] 5.5 Ranger and Clock Tower season effect
- [x] 5.6 Destination effects

#### Code Review Tasks
- [x] Review if you made any files that are too long, try to keep them below around 500 lines
- [x] Review for duplicated code and try to consolidate and use imports instead
- [x] Review if you made any changes that need to be propagated to requirements, milestones, or plans
- [x] Check to make sure we have explicit imports and minimal coupling

---

## Milestone 6: Scoring, End Game, Random Simulation (requirements 6.x)

- **Focus**: The final score of each player, the winner with tie-breaks, the end of the game, and a random-play simulation that proves the whole engine runs to the end without an exception.

### Plan Review
- [x] Verify that the feature plan fully describes the intended feature, ensuring all details are present and unambiguous.
- [x] Confirm that all aspects of the feature plan are adequately addressed and covered by the defined requirements.
- [x] Ensure that all requirements pertinent to the feature are properly organized and allocated to the correct milestones.
- [x] Check that the files designated as outputs for the milestone are capable of completely containing the features planned for that specific milestone.
- [x] Define convenient feature flags.

### Design notes
- `final_score` = card base points + point tokens (held and on cards) + Prosperity bonuses + events (`events_points`). Journey points are already point tokens.
- `rank_players` orders by score, then most events, then most leftover resources. Players still tied share the win.
- The game ends when every player has passed (`GameState.game_over`); passed players receive nothing (`give_*` skip them).
- The simulation lives in `src/game/simulate.py` (`random_playout`, `run_many`). The pytest run uses a small number of seeds; the thousands-of-seeds run is a command-line entry that writes to `output/`.

### Outputs
- `src/game/scoring.py`: `final_score`, `score_breakdown`, `rank_players`, `winners`
- `src/game/simulate.py`: random playout and batch runner
- `tests/test_scoring.py` extended, `tests/test_simulate.py`

### Coding Tasks
- [x] 6.1 `final_score` and `score_breakdown`
- [x] 6.2 Tie-breakers
- [x] 6.3 Game end and passed players
- [x] 6.4 Random-play simulation over thousands of seeds
- [x] 6.5 Hand-scored replay example

#### Code Review Tasks
- [x] Review if you made any files that are too long, try to keep them below around 500 lines
- [x] Review for duplicated code and try to consolidate and use imports instead
- [x] Review if you made any changes that need to be propagated to requirements, milestones, or plans
- [x] Check to make sure we have explicit imports and minimal coupling

---

## Milestone 7: Human Games, Bots and Replay (requirements 7.x)
- **Focus**: Crucible steps 1 and 2. Collect about 10 recorded human games from the forked web game, script bot players for the bulk of the dataset, and prove the engine replays every game without divergence. Nothing is trained yet.

### Plan Review
- [ ] Verify that the feature plan fully describes the intended feature, ensuring all details are present and unambiguous.
- [ ] Confirm that all aspects of the feature plan are adequately addressed and covered by the defined requirements.
- [ ] Ensure that all requirements pertinent to the feature are properly organized and allocated to the correct milestones.
- [ ] Check that the files designated as outputs for the milestone are capable of completely containing the features planned for that specific milestone.
- [ ] Define convenient feature flags.

### Design notes
- The web game (a fork of ymichael/everdell, TypeScript) already exposes a JSON game state (`toJSON({includePrivate: true})`) and typed game inputs (`PLAY_CARD`, `PLACE_WORKER`, `VISIT_DESTINATION_CARD`, `CLAIM_EVENT`, `PREPARE_FOR_SEASON`, then `SELECT_*` follow-ups). The user records these from browser variables while playing; the importer maps them to engine `Action` and `Choose`.
- A record stores the web inputs as played and the private state after each input, so a divergence can be located by comparing the engine's state with the web state at the same step. It never needs the web code to run.
- The web game is an unverified rules source. When it disagrees with the engine, the printed rulebook decides, and the difference is logged (7.6). It has an `UNDO` and a `GAME_END` input, and expansions; the importer drops undone steps and rejects expansion cards.
- A human game starts from the web game's own deal, not an engine seed, so records carry the starting deck order, meadow and hands and `setup_from_record` builds the first state from them.
- Bots are scripted, not learned: a greedy points bot, an engine builder (production focus), an events and prosperity bot, and a traveler/discard bot. They are the stand-in source the guide allows, and each is labelled in the record.
- `tools/web_recorder.js` is done and tested on a mock page; the importer waits for one real recorded game (steps in `plans1_project/web-recording.md`).
- Records go to `data/games/` as JSON lines. Held-out games are listed in `data/games/heldout.json` and training code must refuse to read them.

### Outputs
- `src/game/record.py`: record dataclasses, action codec, JSON-lines load and save (a record carries a seed or an initial state, and per-step expected state as a digest or partial snapshot)
- `src/game/replay.py`: replay and divergence report
- `src/game/webimport.py`: web game to engine mapping
- `src/game/preview.py`: `sample_state`, `preview`, `preview_many` (hidden cards dealt from the unseen pool)
- `src/ai/bots.py` and `src/ai/play.py`: scripted bots and the game runner; `tools/bot_matchup.py`: round-robin against each other and random
- `tools/generate_bot_games.py`: bulk generation to `data/games/`
- `tools/web_recorder.js`: browser snippet that logs inputs and private state
- `tests/test_record.py`, `tests/test_replay.py`, `tests/test_bots.py`, `tests/test_webimport.py`

### Coding Tasks
- [x] 7.1 Record format and `setup_from_record`
- [x] 7.2 Replay tool with divergence report
- [x] 7.4 Scripted bots
- [x] 7.5 Bot game generation and held-out split
- [x] 7.7 Sampled move previews
- [x] 7.3 Web importer and recorder snippet (supported inputs listed in `plans1_project/web-recording.md`)
- [ ] 7.6 Divergence log from the first recorded human games

#### Code Review Tasks
- [ ] Review if you made any files that are too long, try to keep them below around 500 lines
- [ ] Review for duplicated code and try to consolidate and use imports instead
- [ ] Review if you made any changes that need to be propagated to requirements, milestones, or plans
- [ ] Check to make sure we have explicit imports and minimal coupling
