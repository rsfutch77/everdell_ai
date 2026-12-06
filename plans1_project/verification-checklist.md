# Verification Checklist

Fill in the last column against the physical cards and rulebook. Write OK, or the
correct value. Anything that differs goes back into `data/*.csv` and `assumptions.md`.

## A. Basic and Forest locations

| Location | Engine says | Shared / exclusive | Correct? |
|---|---|---|---|
| Three Twigs | 3 twig | exclusive | |
| Two Resin | 2 resin | exclusive | |
| One Pebble | 1 pebble | exclusive | |
| One Berry and One Card | 1 berry, 1 card | exclusive | |
| Two Twigs and One Card | 2 twig, 1 card | shared | |
| One Resin and One Card | 1 resin, 1 card | shared | |
| One Berry | 1 berry | shared | |
| Two Cards and One Point | 2 card, 1 point | shared | |
| Forest: Two Berries and One Card | 2 berry, 1 card | forest | |
| Forest: Two Any | 2 any | forest | |
| Forest: Discard Any Then Draw Two Per Card | effect: discard_any_draw_two_each | forest | |
| Forest: One Card and Copy a Basic | 1 card, effect: copy_basic | forest | |
| Forest: One Pebble and Three Cards | 1 pebble, 3 card | forest | |
| Forest: One Twig One Resin One Berry | 1 twig, 1 resin, 1 berry | forest | |
| Forest: Three Berries | 3 berry | forest | |
| Forest: Two Resin and One Twig | 1 twig, 2 resin | forest | |
| Forest: Two Cards and One Any | 2 card, 1 any | forest | |
| Forest: Discard Up To Three for Any Each | effect: discard_up_to_three_gain_any_each | forest | |
| Forest: Take Two From Meadow and Play One For One Less | effect: meadow_two_play_one_discount | forest | |

## B. Events

| Event | Kind | Points | Requires | Correct? |
|---|---|---|---|---|
| Four Production | basic | 3 | 4 production | |
| Three Destination | basic | 3 | 3 destination | |
| Three Governance | basic | 3 | 3 governance | |
| Three Traveler | basic | 3 | 3 traveler | |
| A Brilliant Marketing Plan | special | 0 | Shopkeeper, Post Office | |
| A Wee Run City | special | 4 | Chip Sweep, Clock Tower | |
| An Evening of Fireworks | special | 0 | Lookout, Miner Mole | |
| Ancient Scrolls Discovered | special | 0 | Historian, Ruins | |
| Capture of the Acorn Thieves | special | 0 | Courthouse, Ranger | |
| Croak Wart Cure | special | 6 | Undertaker, Barge Toad | |
| Flying Doctor Service | special | 0 | Doctor, Postal Pigeon | |
| Graduation of Scholars | special | 0 | Teacher, University | |
| Ministering to Miscreants | special | 0 | Monk, Dungeon | |
| Path of the Pilgrims | special | 0 | Monastery, Wanderer | |
| Performer in Residence | special | 0 | Inn, Bard | |
| Pristine Chapel Ceiling | special | 0 | Woodcarver, Chapel | |
| Remembering the Fallen | special | 0 | Cemetery, Shepherd | |
| Tax Relief | special | 3 | Judge, Queen | |
| The Everdell Games | special | 9 | 2 prosperity, 2 governance, 2 production, 2 traveler, 2 destination | |
| Under New Management | special | 0 | Peddler, General Store | |

Also list the **claim effect and end-game points** printed on each special event (for example points per token placed on it). Basic event names printed on the tiles:


## C. Cards (cost, points, copies, pairing)

Pair is the card shown at the top left of the card (Critter shows a Construction and the reverse). Farm should show a Husband/Wife.

| Card | Color | Kind | Unique | Copies | Cost | Pts | Pair | Correct? |
|---|---|---|---|---|---|---|---|---|
| Architect | prosperity | critter | U | 2 | 4 berry | 2 | Crane | |
| Bard | traveler | critter | U | 2 | 3 berry | 0 | Theatre | |
| Barge Toad | production | critter | C | 3 | 2 berry | 1 | Twig Barge | |
| Castle | prosperity | construction | U | 2 | 2 twig, 3 resin, 3 pebble | 4 | King | |
| Cemetery | destination | construction | U | 2 | 2 pebble | 0 | Undertaker | |
| Chapel | destination | construction | U | 2 | 2 twig, 1 resin, 1 pebble | 2 | Shepherd | |
| Chip Sweep | production | critter | C | 3 | 3 berry | 2 | Resin Refinery | |
| Clock Tower | governance | construction | U | 3 | 3 twig, 1 pebble | 0 | Historian | |
| Courthouse | governance | construction | U | 2 | 1 twig, 1 resin, 2 pebble | 2 | Judge | |
| Crane | governance | construction | U | 3 | 1 pebble | 1 | Architect | |
| Doctor | production | critter | U | 2 | 4 berry | 4 | University | |
| Dungeon | governance | construction | U | 2 | 1 resin, 2 pebble | 0 | Ranger | |
| Evertree | prosperity | construction | U | 2 | 3 twig, 3 resin, 3 pebble | 5 |  | |
| Fairgrounds | production | construction | U | 3 | 1 twig, 2 resin, 1 pebble | 3 | Fool | |
| Farm | production | construction | C | 8 | 2 twig, 1 resin | 1 | HUSBAND_WIFE | |
| Fool | traveler | critter | U | 2 | 3 berry | -2 | Fairgrounds | |
| General Store | production | construction | C | 3 | 1 resin, 1 pebble | 1 | Shopkeeper | |
| Historian | governance | critter | U | 3 | 2 berry | 1 | Clock Tower | |
| Husband | production | critter | C | 4 | 3 berry | 2 | Farm | |
| Inn | destination | construction | C | 3 | 2 twig, 1 resin | 2 | Innkeeper | |
| Innkeeper | governance | critter | U | 3 | 1 berry | 1 | Inn | |
| Judge | governance | critter | U | 2 | 3 berry | 2 | Courthouse | |
| King | prosperity | critter | U | 2 | 6 berry | 4 | Castle | |
| Lookout | destination | construction | U | 2 | 1 twig, 1 resin, 1 pebble | 2 | Wanderer | |
| Mine | production | construction | C | 3 | 1 twig, 1 resin, 1 pebble | 2 | Miner Mole | |
| Miner Mole | production | critter | C | 3 | 3 berry | 1 | Mine | |
| Monastery | destination | construction | U | 2 | 1 twig, 1 resin, 1 pebble | 1 | Monk | |
| Monk | production | critter | U | 2 | 1 berry | 0 | Monastery | |
| Palace | prosperity | construction | U | 2 | 2 twig, 3 resin, 3 pebble | 4 | Queen | |
| Peddler | production | critter | C | 3 | 2 berry | 1 | Ruins | |
| Post Office | destination | construction | C | 3 | 1 twig, 2 resin | 2 | Postal Pigeon | |
| Postal Pigeon | traveler | critter | C | 3 | 2 berry | 0 | Post Office | |
| Queen | destination | critter | U | 2 | 5 berry | 4 | Palace | |
| Ranger | traveler | critter | U | 2 | 2 berry | 1 | Dungeon | |
| Resin Refinery | production | construction | C | 3 | 1 resin, 1 pebble | 1 | Chip Sweep | |
| Ruins | traveler | construction | C | 3 | free | 0 | Peddler | |
| School | prosperity | construction | U | 2 | 2 twig, 2 resin | 2 | Teacher | |
| Shepherd | traveler | critter | U | 2 | 3 berry | 1 | Chapel | |
| Shopkeeper | governance | critter | U | 3 | 2 berry | 1 | General Store | |
| Storehouse | production | construction | C | 3 | 1 twig, 1 resin, 1 pebble | 2 | Woodcarver | |
| Teacher | production | critter | C | 3 | 2 berry | 2 | School | |
| Theatre | prosperity | construction | U | 2 | 3 twig, 1 resin, 1 pebble | 3 | Bard | |
| Twig Barge | production | construction | C | 3 | 1 twig, 1 pebble | 1 | Barge Toad | |
| Undertaker | traveler | critter | U | 2 | 2 berry | 1 | Cemetery | |
| University | destination | construction | U | 2 | 1 resin, 2 pebble | 3 | Doctor | |
| Wanderer | traveler | critter | C | 3 | 2 berry | 1 | Lookout | |
| Wife | prosperity | critter | C | 4 | 2 berry | 2 | Farm | |
| Woodcarver | production | critter | C | 3 | 2 berry | 2 | Storehouse | |

## D. Special events in the box

The engine has 16 special events and plays 4 per game. Confirm the count in your box.

## E. Rules questions

1. **Prepare for Season with workers left.** Can you take Prepare for Season while you still have unplaced workers but no legal place to put them? The 2nd printing text says only "after you have placed all of your current worker population".
2. **Passing.** Is passing a separate choice, or do you simply have no action left? (The engine treats it as a permanent pass.)
3. **Husband and Wife.** Do a Husband and Wife share one city space only when played as a pair? Can a second Husband later pair with a second Wife, and can one Wife be paired with two Husbands over time?
4. **Free play by pairing.** The "occupied" token goes on the Construction. A Critter's free play uses the Construction; does a Construction's free play use a Critter in the same way? Is it once per paired card in your city?
5. **Journey.** Autumn only, discard cards equal to the points. Does the worker count as deployed (returns on a later Prepare for Season, which autumn never has)?
6. **Inn, Queen, Cemetery, forest "play a card" spaces.** Can any of these be combined with Crane, Innkeeper, Judge or Dungeon? (The rulebook says Crane, Innkeeper and Dungeon cannot be combined with card-playing abilities. What about Judge?)
7. **Fool.** If every opponent city is full or already has a Fool, can the Fool still be played?
8. **Hand limit when you gain cards from an Inn or Queen.** Does the card come into your hand or into your city?
9. **Ties.** Most events, then most leftover resources. Do point tokens or cards matter after that?
