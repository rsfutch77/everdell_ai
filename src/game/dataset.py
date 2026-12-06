"""The held-out split of recorded games. A game is held out by a hash of its id, so the split
never changes when games are added, and training code reads records only through `training_records`."""
import hashlib
from pathlib import Path

from src.game.record import GameRecord, load_records

HELDOUT_PERCENT = 20


def is_heldout(record_id: str) -> bool:
    return int(hashlib.sha1(record_id.encode()).hexdigest(), 16) % 100 < HELDOUT_PERCENT


def split_records(records: list[GameRecord]) -> tuple[list[GameRecord], list[GameRecord]]:
    """(training, held out)."""
    train = [r for r in records if not is_heldout(r.record_id)]
    return train, [r for r in records if is_heldout(r.record_id)]


def training_records(path: Path | str) -> list[GameRecord]:
    """Every record in `path` that is not held out."""
    return split_records(load_records(path))[0]


def heldout_records(path: Path | str) -> list[GameRecord]:
    return split_records(load_records(path))[1]
