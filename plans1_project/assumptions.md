# Assumptions and Open Verification

Every item here is something the engine relies on that has not been confirmed against the printed rulebook or physical cards. Check an item off when verified.

## Sources
- Source of truth (owner, 2026-12-23): the desktop Everdell game. Where it differs from the rulebook text or the web game, the engine follows the desktop game, and an item is verified once a recorded desktop game shows it.
- Rulebook: Everdell 2nd printing, base game (text read from a third-party hosted PDF copy; not committed to the repo).
- Card stats: `data/cards.csv`, generated from the structured fields of the MIT-licensed web implementation at github.com/rsfutch77/everdell (a fork of ymichael/everdell). Total 48 cards and 128 copies, which matches the rulebook's 128 card count.

## To verify
- [x] A1 Card stats. 35 cards agree with the old engine table (Crane and Palace differences resolved by the owner: 3 Crane copies, Palace 4 points). The other 12 (Cemetery, Chapel, Dungeon, Husband, Inn, Monastery, Post Office, Queen, Shepherd, Storehouse, University, Wife) were checked for cost, points and unique or common against the card images on Dized. Copies per card are not printed there and rest on the 128 card total.
- [x] A2 (owner confirmed) The pair column, Critter to its Construction. Dized card images also show the paired card in each corner.
- [x] A3 (owner confirmed) Wife bonus: rulebook says 3 points at game end when paired with a Husband. The source implementation scores it outside `baseVP`.
- [x] A4 (owner confirmed) Journey location rules beyond the printed discard cost and points.
- [x] A5 (owner confirmed) Special event list and requirements.
- [x] A6 (confirmed on Dized setup page: 3 forest locations, 4 special events, 4 basic events) The 2-player forest count (3 cards) and 4 special events in play, from the rulebook setup text.
- [x] A7 (owner) A player may Prepare for Season at any time before autumn, even with workers left. The rulebook says a turn is one of three actions: place a worker, play a card, or prepare.
- [x] A8 (owner confirmed) Basic and forest location rewards.
- [x] A9 (owner confirmed) Event requirements and points; the rulebook's Grand Tour is Three Destination.
- [x] A10 (owner) Husband and Wife pairs are computed as min(Husbands, Wives) in the city.
- [x] A11 (owner confirmed) The discard pile is face down; players see only its size. The Cemetery reveals from it.
- [x] A12 (owner) Free play by pairing works one way only: a Critter is free when its paired Construction is in the city and unoccupied, and the Construction becomes occupied. A Construction is never free because of its Critter.
- [x] A13 (owner) Judge, Crane, Innkeeper, Dungeon and the paired free play are each used alone, never combined with another discount, an Inn, a Queen or a forest card-play space.
- [x] A14 (owner confirmed) Crane and Dungeon reduce the cost by exactly 3 (or the whole cost if smaller), spread over any resources the player chooses. Innkeeper reduces berries only.
- [x] A15 (owner confirmed) A used-up Crane or Innkeeper goes to the discard pile. A Dungeon prisoner leaves the city and its space is freed.
- [x] A16 (owner) A player can pass only when they have no other action; there is no voluntary pass. After passing a player is out of turn order and the others play on until they pass too.
- [x] A17 (owner confirmed: a visited place must take its action when one is available) A decision with a single option is taken automatically and a decision with no options is skipped, so the agent is never asked a forced question.
- [x] A18 (Dized timing page, supplied by the owner) Playing a card runs in this order: card playing ability, payment, meadow refill, placement in the city (a card removed by the played card's effect leaves first), the played card's own effect, then triggered effects (Courthouse, Shopkeeper, Historian). A card never triggers itself, and a Fool played into an opponent city still sets off the actor's triggers.
- [x] A19 (owner confirmed) Undertaker: pick 3 meadow cards to discard, the meadow refills, then take 1 meadow card if the hand has room.
- [x] A20 (owner) Ruins needs a Construction in the city and ignores the space limit; it cannot discard itself. Tokens on the discarded card are lost. A worker kept on it permanently (Cemetery, Monastery) is lost. A worker standing there for the season stays deployed and comes home at the next Prepare for Season. A Dungeon's prisoners are discarded with it.
- [x] A21 Superseded: the Ranger is implemented in Milestone 5 (see A30).
- [x] A22 (owner confirmed) Special event rewards match the cards.
- [x] A23 Forest locations hold one worker in 2 and 3 player games (Dized forest page).
- [x] A24 (owner confirmed) Journey locations cost a fixed number of discarded cards equal to their points and are available in autumn only.
- [x] A25 (rulebook, confirmed earlier) Haven: discard any number of cards, gain one resource of choice per two cards discarded.
- [x] A26 (confirmed on the Dized season pages; Dized says summer draws up to 2 meadow cards, the engine always takes 2) Prepare for Season: spring adds 1 worker and activates Production, summer adds 1 worker and takes 2 meadow cards, autumn adds 2 workers and activates Production, giving 6 workers in total. Offered only when every worker is placed and the player is not yet in autumn. Not checked against the printed rulebook.
- [x] A27 Clock Tower (card text supplied by the project owner): 3 point tokens when played; before workers are brought back in Prepare for Season, may return 1 token to the supply and activate one Basic or Forest location where a worker is deployed; tokens left at game end score. Not implemented yet (requirement 5.7).
- [x] A28 A shared location may hold several workers, including several of one player (Dized place-a-worker page).
- [x] A29 (owner, The Archive forest card text) Draw 2 Meadow cards and you may play 1 for 1 less of any resource; this is a card-playing ability. You may keep both cards instead, with no later discount. Either card may be played, the Fool into an opponent city included. The card you do not play goes to your hand (a full hand discards it).
- [x] A30 Ranger (owner and Dized): when played, move one deployed worker to a new location by the normal placement rules; unlocks the Dungeon's second cell; the Ranger itself cannot be put in the second cell.
- [x] A31 Destination cards, checked on Dized card images: Inn and Post Office carry the OPEN sign, so only they are open and pay the owner 1 point. Every Destination shows one worker slot except Cemetery and Monastery, which hold two when an Undertaker or Monk is in the city, with the worker staying permanently. The Storehouse also has a worker slot. Effects as in the card text.
- [x] A32 Tie-break order from the Dized end game page: most events, then most leftover resources.
- [x] A33 (owner confirmed) Pristine Chapel Ceiling: draw 1 card and take 1 resource of choice per point token on your Chapel; 2 points per token at game end.
- [x] A34 Event rewards from the project owner: Remembering the Fallen 3 points per buried worker; Tax Relief 3 points and activates Production; Everdell Games 9 points for 2 cards of each of the 5 types; Under New Management places up to 5 resources for 1 point per twig or berry and 2 per resin or pebble.
- [x] A35 (owner confirmed for events and the Dungeon) Cards put under an event (Acorn Thieves, Graduation, Ancient Scrolls) stay under it for the rest of the game, like Dungeon prisoners: they are kept in `PlayerState.tucked`, never reshuffled, and count in card conservation. Resources placed on an event are spent.
- [x] A36 (owner confirmed) Ancient Scrolls: reveal 5 cards, each kept in hand or put under the event for 1 point. Croak Wart Cure: pay 2 berries and discard 2 city cards, worth 6 points.
- [x] A37 (Dized card image shows a worker slot) The Storehouse counts as a place for a worker even though it is a Production card, and is closed to opponents.
- [x] A38 Workers on Destination cards come home at Prepare for Season; Cemetery and Monastery workers stay. A University discard moves a temporary worker to the University and loses a permanent one (University card text on Dized).
- [x] A39 The 3 berries paid for a Shepherd go to an opponent instead of the supply (printed on the card). With more than one opponent the next opponent who has not passed receives them; if all have passed they are lost. Applies to the final berry cost after any discount.
- [x] A40 The Farm (and any Construction) lets one paired Critter be played free once: the occupied token is used up by either the Husband or the Wife.
- [ ] A41 Tie-break after equal points: most achieved events, then most leftover resources (twig, resin, pebble, berry); still tied players share the win. Taken from requirement 6.2, not yet checked against the printed rulebook.
- [x] A42 (owner confirmed, web game 1) A draw that overfills the hand is drawn, then the cards past 8 are discarded; cards are not left in the deck.
- [x] A43 (web game 2) The summer Meadow take is "up to 2 cards": the player may stop early, and with a full hand the take is skipped.
- [x] A44 (web game 2, matches the printed Journey text) A worker on a Journey location stays there for the rest of the game, and its points are scored at the end, not when the cards are discarded.
- [x] A45 (web game 2) The player chooses the order in which interactive Production cards activate at Prepare for Season; cards that need no decision activate first.
- [x] A46 (web game 3) In autumn a player may pass while moves remain; before autumn a pass is only for a player with nothing else to do. The scripted bots still pass only as a last resort.
- [ ] A47 (desktop game 1, not checked against the printed rulebook) The summer Meadow take refills the Meadow once, after the taking is over. The second card is chosen from the 7 cards left, not from a refilled Meadow.
- [ ] A48 (desktop game 1, not checked against the printed rulebook) Ranger: the moved worker may come off an event, and the event stays claimed. The worker may also go to an event the player can claim. The worker stands in its old place until the new place is chosen.
- [ ] A49 (desktop game 1, not checked against the printed rulebook) Evertree: any Critter may be played free by occupying an unoccupied Evertree, once. A Critter with its own pair in the city may use either.
- [x] A50 (desktop game 1) The desktop game does not check its own AI's Peddler trade. Its log shows the AI giving 1 berry and taking 2 pebbles, and later giving 4 resources and taking 2 twigs. The engine keeps the card text: give up to 2, take the same number. Judged a fault of the desktop game, not a rule. The importer cuts the record at each such trade.
- [x] A51 (desktop game 1) The desktop game's 48 cards and 128 copies have the same cost, base points, type, uniqueness, category and copy count as `data/cards.csv`. It names Wife and Husband "Gatherer" and "Harvester", spells "Theater", and names the basic events Grand Tour (3 Destination), City Monument (3 Governance), Cartographer's Expedition (3 Traveler) and Harvest Festival (4 Production).
- [ ] A52 The desktop save has a board place named `Market` that no worker used in game 1. What it is has not been found; a worker standing there stops the import.
- [x] A53 (owner confirmed) The desktop AI "Gale" has `aiLevel` 2 in the save, and level 2 is the strongest opponent the desktop game offers.
- [x] A54 (owner, 2026-12-23, after the desktop game) A card that would be drawn with a full hand is not drawn and stays in the deck, as in the desktop game. The web game draws it and discards it; a state built from a web game sets `discard_overdraw` so its imports keep that behaviour. The owner holds the web game is probably wrong here (requirement 7.25).
- [ ] A55 (desktop game 2, unchecked) Each copy of a Destination card in a city holds its own worker: with two Inns in a city the desktop AI placed a worker on each.
- [ ] A56 (desktop game 3, unchecked) When a card with a visiting opponent's worker on it leaves a city, the worker moves with it as the owner's would (the desktop game shows it on the Ruins that replaced an Inn) and comes home at that player's next Prepare for Season.
- [x] A57 (desktop games 2 and 3) A Wife played onto a Husband is held under the Husband in the save and is in the city; Critters under the Dungeon are not. A worker on the Cemetery or Monastery is listed as deployed in the save and is counted on the card in the engine.
- [ ] A58 (desktop games 2 and 3, bot only) The desktop game draws a city grouped by colour in the order Destination, Production, Governance, Prosperity. No Traveler was seen in the bot's city; the bot places it last. This holds for the bot's own city only: an opponent's city seen in the Miner Mole prompt is drawn in another order (University, Clock Tower, Twig Barge, Monk, Shopkeeper, Historian, Shepherd, King in one game), which is not worked out.
- [ ] A59 (desktop bot batch of 2026-12-23) The order of the Meadow cards in the desktop save is not always the order on screen: after several cards change between two saves, two cards were seen swapped. The bot treats its slot for a Meadow card as a first guess.
- [ ] A60 (desktop bot, 2026-12-23, unchecked) The desktop game refuses a worker on the forest place "draw 2 Meadow cards, play 1 for 1 less" while the player holds 8 cards; the engine allows it.

## Known rule differences from the old engine (replaced by this rewrite)
- Forest locations were placeholders granting a single resource.
- Husband, Wife, Queen, University, Monastery, Cemetery, Storehouse, Chapel, Post Office, Inn, Dungeon, Shepherd were missing or stubbed.
- Special events, Haven, Journey and the Construction and Critter free-play pairing were missing.
- Scoring gave every player 3 points per event anyone claimed, and overwrote prosperity scores instead of summing them.
- The agent saw opponents' hands, and its learned values were never used when choosing a move.
