# Scripted bot baselines

Conditions: 2 players, base game, engine at the commit that added this file, 100 games per ordered
pairing with seeds 0 to 99 (seat 0 is the first named bot, seat 1 the second), `tools/bot_matchup.py`.
Raw numbers are written to `output/bot_matchup.json`; behaviour counts to `output/bot_behaviour.json`
(`tools/bot_behaviour.py`, 100 games against the points bot).

## Tuning 1: card economy, resource need, event chase

Changes: a drawn card is worth less the fuller the hand is; a resource is worth more when cards in
hand need it and less once 5 are held; playing a card has a bigger bonus; a card that moves the city
toward an unclaimed event gets a bonus (strongest for the events bot).

| Bot | Win rate vs random, before | after | Mean margin vs random, before | after |
|---|---|---|---|---|
| points | 0.88 | 0.97 | +10.7 | +22.6 |
| engine | 0.93 | 0.98 | +15.2 | +21.9 |
| events | 0.90 | 1.00 | +14.8 | +26.4 |
| traveler | 0.79 | 0.96 | +8.0 | +18.1 |

Behaviour, mean per game for the first bot: city cards 7 to 10 before, 11 to 14 after; cards left in
hand 6 to 7 before, 4 to 6 after; events claimed 0.1 to 0.8 before, 1.2 to 2.3 after.

Order after tuning (win rate as first player against the others): events strongest, points and
engine close behind, traveler weakest. Each pairing is within about 0.1 of even except against
traveler, so the four styles stay distinct without one dominating.

The yardstick check from the Crucible guide: every bot now beats random almost every game, so random
no longer separates the bots from each other. Pairings between bots are the useful comparison.
