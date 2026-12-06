"""Generate data/cards.csv from a local copy of the ymichael/everdell card.ts.

Usage: python tools/build_card_data.py PATH_TO_card.ts [OUT_CSV]

Only structured fields are read (name, type, cost, copies, points, unique,
construction, associated card). Effects are implemented by hand in
src/game/effects.py and verified against the printed rulebook, not parsed.
Expansion cards (any entry with an `expansion:` field) are skipped.
"""
import csv
import logging
import re
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

ENTRY = re.compile(r"^  \[CardName\.(\w+)\]: new Card\(\{$", re.M)
RES = {"TWIG": "twig", "RESIN": "resin", "PEBBLE": "pebble", "BERRY": "berry"}
FIELDS = [
    "card_id", "name", "category", "kind", "unique", "copies", "cost_twig",
    "cost_resin", "cost_pebble", "cost_berry", "base_points", "pair",
]


def _blocks(text: str):
    matches = list(ENTRY.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        yield m.group(1), text[m.end():end]


def _cost(body: str) -> dict:
    m = re.search(r"baseCost:\s*\{(.*?)\},?\n", body, re.S)
    cost = {v: 0 for v in RES.values()}
    if m:
        for key, num in re.findall(r"ResourceType\.(\w+)\]:\s*(\d+)", m.group(1)):
            cost[RES[key]] = int(num)
    return cost


def _fix(card_id: str) -> str:
    return "CEMETERY" if card_id == "CEMETARY" else card_id


def _pair(body: str) -> str:
    m = re.search(r"associatedCard:\s*\{\s*type:\s*\"(\w+)\"(?:,\s*cardName:\s*CardName\.(\w+))?", body)
    if not m:
        return ""
    return "HUSBAND_WIFE" if m.group(1) == "HUSBAND_WIFE" else _fix(m.group(2) or "")


def parse(text: str) -> list[dict]:
    rows = []
    for card_id, body in _blocks(text):
        if re.search(r"^\s*expansion:", body, re.M):
            continue
        cost = _cost(body)
        rows.append({
            "card_id": _fix(card_id),
            "name": _fix(card_id).replace("_", " ").title(),
            "category": re.search(r"cardType:\s*CardType\.(\w+)", body).group(1).lower(),
            "kind": "construction" if re.search(r"isConstruction:\s*true", body) else "critter",
            "unique": int(bool(re.search(r"isUnique:\s*true", body))),
            "copies": int(re.search(r"numInDeck:\s*(\d+)", body).group(1)),
            "cost_twig": cost["twig"], "cost_resin": cost["resin"],
            "cost_pebble": cost["pebble"], "cost_berry": cost["berry"],
            "base_points": int(re.search(r"baseVP:\s*(-?\d+)", body).group(1)),
            "pair": _pair(body),
        })
    return rows


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("data/cards.csv")
    rows = parse(src.read_text(encoding="utf-8"))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    logger.info("wrote %d cards, %d copies, to %s", len(rows), sum(r["copies"] for r in rows), out)


if __name__ == "__main__":
    main()
