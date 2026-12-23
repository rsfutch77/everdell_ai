"""Write tools/web_bot_data.js: card costs and points by web card name, for tools/web_bot.js."""
import json
from pathlib import Path

from src.game.data_loader import GameDataLoader
from src.game.types import Resource
from src.game.webmap import WEB_SPELLINGS

OUT = Path("tools/web_bot_data.js")


def main() -> None:
    data = GameDataLoader()
    names = {c.card_id: c.name for c in data.cards}
    cards = {}
    for c in data.cards:
        cards[c.name] = {
            "twig": c.cost_of(Resource.TWIG), "resin": c.cost_of(Resource.RESIN),
            "pebble": c.cost_of(Resource.PEBBLE), "berry": c.cost_of(Resource.BERRY),
            "points": c.base_points, "category": c.category.value, "kind": c.kind.value,
            "pair": names.get(c.pair, c.pair) if c.pair else "",
        }
    for web, name in WEB_SPELLINGS.items():
        cards[web] = cards[name]
    OUT.write_text("window.__everdellCards = " + json.dumps(cards, sort_keys=True) + ";\n", encoding="utf-8")


if __name__ == "__main__":
    main()
