# Project Description: Everdell-ML

## Vision
A local tool that simulates the base game of Everdell, trains an agent through self-play, and recommends moves to a human player at a real table.

## Core Philosophy
- **Accuracy first.** The engine is a rules-faithful base game. Every card effect is checked against the printed rulebook before any training starts.
- **Honest measurement.** Win rates carry Wilson 95% intervals, use held-out seeds, rotate through all seats, and are reported against both random and greedy opponents.
- **Clean separation.** `game/` simulates, `ai/` learns, `analysis/` reports, `ui/` interacts. Files stay under about 500 lines.
- **No leaks.** The agent sees only what its player sees.

## Lessons from the first attempt
- `choose_action` looked up Q-values under a key that was never written, so the trained agent played at random.
- Scoring overwrote prosperity points and gave every player points for events anyone claimed.
- Opponents' hands were in the agent's state.
- Game logic, AI and tkinter popups lived in the same files.

## Roadmap
- Phase 1: rules-complete 2-player engine, with tests (this plan, milestones 1 to 6).
- Phase 2: random and greedy baselines, batch runner, statistics.
- Phase 3: afterstate Q-learning with self-play, evaluation and sweeps (following the Fromage design and the Crucible training guide).
- Phase 4: move recommender for live play.
- Phase 5: 3 and 4 player rules and training.
