"""Find the round blue markers the desktop game hangs over the things a prompt lets the player pick.

A marker is a dark blue disc with a pale yellow icon. `find` returns the centre of each marker in a
capture of the game window, as fractions of the window, left to right.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

STEP, REACH, APART = 3, 30, 50  # pixels of a 1920-wide window: scan step, icon to disc edge, marker spacing


def _yellow(p) -> bool:
    return p[0] > 245 and 215 < p[1] < 240 and 115 < p[2] < 150


def _blue(p) -> bool:
    return p[0] < 60 and 45 < p[1] < 100 and 65 < p[2] < 125 and p[2] > p[0] * 1.8


def find(capture: Path) -> list[tuple[float, float]]:
    image = Image.open(capture).convert("RGB")
    width, height = image.size
    scale = width / 1920
    step, reach, apart = (max(int(v * scale), 1) for v in (STEP, REACH, APART))
    groups: list[list[int]] = []  # sum of x, sum of y, count
    for y in range(0, height, step):
        for x in range(reach, width - reach, step):
            if not _yellow(image.getpixel((x, y))):
                continue
            if not (_blue(image.getpixel((x - reach, y))) or _blue(image.getpixel((x + reach, y)))):
                continue
            for group in groups:
                if abs(group[0] / group[2] - x) < apart and abs(group[1] / group[2] - y) < apart:
                    group[0], group[1], group[2] = group[0] + x, group[1] + y, group[2] + 1
                    break
            else:
                groups.append([x, y, 1])
    spots = [(g[0] / g[2] / width, g[1] / g[2] / height) for g in groups if g[2] >= 3]
    return sorted(spots)
