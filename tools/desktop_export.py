"""Write each recorded desktop game under output/desktop/ as a compact recording in
data/games/desktop/. The compact form holds the tables and the log text the importer reads,
and none of the save's account fields.

    python -m tools.desktop_export
"""
import logging
from pathlib import Path

from src.game.data_loader import GameDataLoader
from src.game.desktopsave import DesktopImportError, read_bot_recording, save_recording

logger = logging.getLogger(__name__)
RECORDINGS, EXPORTS = Path("output/desktop"), Path("data/games/desktop")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    data = GameDataLoader()
    for folder in sorted(RECORDINGS.glob("*-*-*-*-*-*")):
        target = EXPORTS / f"game-{folder.name.rsplit('-', 1)[1]}.json"
        try:
            recording = read_bot_recording(folder, data)
        except DesktopImportError as error:
            logger.warning("%s is not exported: %s", folder.name, error)
            continue
        save_recording(target, recording)
        logger.info("%s: %d saves", target, len(recording.tables))


if __name__ == "__main__":
    main()
