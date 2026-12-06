"""Write plans1_project/verification-checklist.md from the CSV data.

Usage: python tools/make_checklist.py
"""
import logging
from pathlib import Path

from src.game.data_loader import GameDataLoader
from src.game.types import EventKind, LocationKind

logger = logging.getLogger(__name__)

HEADER = """# Verification Checklist

Fill in the last column against the physical cards and rulebook. Write OK, or the
correct value. Anything that differs goes back into `data/*.csv` and `assumptions.md`.

"""

RULE_QUESTIONS = """## E. Rules questions

1. **Prepare for Season with workers left.** Can you take Prepare for Season while you still have unplaced workers but no legal place to put them? The 2nd printing text says only "after you have placed all of your current worker population".
2. **Passing.** Is passing a separate choice, or do you simply have no action left? (The engine treats it as a permanent pass.)
3. **Husband and Wife.** Do a Husband and Wife share one city space only when played as a pair? Can a second Husband later pair with a second Wife, and can one Wife be paired with two Husbands over time?
4. **Free play by pairing.** The "occupied" token goes on the Construction. A Critter's free play uses the Construction; does a Construction's free play use a Critter in the same way? Is it once per paired card in your city?
5. **Journey.** Autumn only, discard cards equal to the points. Does the worker count as deployed (returns on a later Prepare for Season, which autumn never has)?
6. **Inn, Queen, Cemetery, forest "play a card" spaces.** Can any of these be combined with Crane, Innkeeper, Judge or Dungeon? (The rulebook says Crane, Innkeeper and Dungeon cannot be combined with card-playing abilities. What about Judge?)
7. **Fool.** If every opponent city is full or already has a Fool, can the Fool still be played?
8. **Hand limit when you gain cards from an Inn or Queen.** Does the card come into your hand or into your city?
9. **Ties.** Most events, then most leftover resources. Do point tokens or cards matter after that?
"""


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    data = GameDataLoader()
    out = [HEADER]

    out.append("## A. Basic and Forest locations\n\n")
    out.append("| Location | Engine says | Shared / exclusive | Correct? |\n|---|---|---|---|\n")
    for loc in data.locations:
        if loc.kind not in (LocationKind.BASIC, LocationKind.FOREST):
            continue
        parts = [f"{n} {r.value}" for r, n in loc.gains]
        if loc.gain_card:
            parts.append(f"{loc.gain_card} card")
        if loc.gain_vp:
            parts.append(f"{loc.gain_vp} point")
        if loc.gain_any:
            parts.append(f"{loc.gain_any} any")
        if loc.effect:
            parts.append(f"effect: {loc.effect}")
        out.append(f"| {loc.name} | {', '.join(parts)} | {loc.occupancy.value} | |\n")

    out.append("\n## B. Events\n\n")
    out.append("| Event | Kind | Points | Requires | Correct? |\n|---|---|---|---|---|\n")
    for ev in data.events:
        req = [data.card_by_id[c].name for c in ev.req_cards]
        req += [f"{n} {c.value}" for c, n in ev.req_categories]
        out.append(f"| {ev.name} | {ev.kind.value} | {ev.points} | {', '.join(req)} | |\n")
    out.append("\nAlso list the **claim effect and end-game points** printed on each special event "
               "(for example points per token placed on it). Basic event names printed on the tiles:\n\n")

    out.append("\n## C. Cards (cost, points, copies, pairing)\n\n")
    out.append("Pair is the card shown at the top left of the card (Critter shows a Construction and "
               "the reverse). Farm should show a Husband/Wife.\n\n")
    out.append("| Card | Color | Kind | Unique | Copies | Cost | Pts | Pair | Correct? |\n"
               "|---|---|---|---|---|---|---|---|---|\n")
    for c in data.cards:
        cost = ", ".join(f"{n} {r.value}" for r, n in c.cost) or "free"
        pair = data.card_by_id[c.pair].name if c.pair in data.card_by_id else c.pair
        out.append(f"| {c.name} | {c.category.value} | {c.kind.value} | {'U' if c.unique else 'C'} | "
                   f"{c.copies} | {cost} | {c.base_points} | {pair} | |\n")

    out.append("\n## D. Special events in the box\n\n")
    out.append(f"The engine has {len(data.events_of(EventKind.SPECIAL))} special events and plays 4 per game. "
               "Confirm the count in your box.\n\n")
    out.append(RULE_QUESTIONS)

    path = Path("plans1_project/verification-checklist.md")
    path.write_text("".join(out), encoding="utf-8")
    logger.info("wrote %s", path)


if __name__ == "__main__":
    main()
