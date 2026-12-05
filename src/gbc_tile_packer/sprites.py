"""OAM placement files and the 10-objects-per-scanline check.

Screen coordinates are the sprite's top-left pixel on the 160x144 LCD, which
is OAM X minus 8 and OAM Y minus 16. Hardware picks objects by Y only, so an
object with X = 0 or X >= 168 is invisible and still uses one of the ten
slots on every line it covers. Parking an object at Y = 0 or Y >= 160 in OAM
terms (screen Y <= -16 or screen Y >= 144 for an 8px sprite, adjusted for
height) keeps it out of the scanline count. It still uses one of the 40 slots.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from gbc_tile_packer.errors import UserError
from gbc_tile_packer.limits import OBJECTS_PER_SCANLINE, SCREEN_HEIGHT
from gbc_tile_packer.model import Issue


@dataclass(frozen=True)
class SpriteObject:
    x: int
    y: int


@dataclass(frozen=True)
class SpriteList:
    height: int
    objects: tuple[SpriteObject, ...]


def load_sprites(path: str | Path) -> SpriteList:
    file = Path(path)
    try:
        text = file.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise UserError(f"no such sprite file: {path}") from exc
    except OSError as exc:
        raise UserError(f"could not read {path}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise UserError(f"{path} is not valid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise UserError(
            f"{path} must be an object with a height and an objects list"
        )
    height = data.get("height", 8)
    if isinstance(height, bool) or not isinstance(height, int) or height not in {8, 16}:
        raise UserError(f"{path}: height must be 8 or 16 (it is one LCDC bit for every object)")
    raw_objects = data.get("objects")
    if not isinstance(raw_objects, list):
        raise UserError(f"{path}: objects must be a list")
    objects: list[SpriteObject] = []
    for index, item in enumerate(raw_objects):
        if not isinstance(item, dict):
            raise UserError(f"{path}: objects[{index}] must be an object with x and y")
        x = _coord(file, index, item, "x")
        y = _coord(file, index, item, "y")
        objects.append(SpriteObject(x, y))
    return SpriteList(height=height, objects=tuple(objects))


def _coord(path: Path, index: int, item: dict, name: str) -> int:
    if name not in item:
        raise UserError(f"{path}: objects[{index}] is missing {name}")
    value = item[name]
    if isinstance(value, bool) or not isinstance(value, int):
        raise UserError(f"{path}: objects[{index}].{name} must be an integer pixel")
    return value


def scanline_issues(sprites: SpriteList) -> list[Issue]:
    """Warnings for lines that drop objects, in list order (OAM order)."""

    counts = [0] * SCREEN_HEIGHT
    for obj in sprites.objects:
        start = max(0, obj.y)
        end = min(SCREEN_HEIGHT, obj.y + sprites.height)
        for line in range(start, end):
            counts[line] += 1

    issues: list[Issue] = []
    line = 0
    while line < SCREEN_HEIGHT:
        count = counts[line]
        if count <= OBJECTS_PER_SCANLINE:
            line += 1
            continue
        end = line
        while end + 1 < SCREEN_HEIGHT and counts[end + 1] == count:
            end += 1
        where = f"scanline {line}" if line == end else f"scanlines {line}-{end}"
        dropped = count - OBJECTS_PER_SCANLINE
        issues.append(
            Issue(
                severity="warning",
                code="scanline",
                message=(
                    f"{where}: {count} objects (limit {OBJECTS_PER_SCANLINE}; "
                    f"{dropped} dropped if this list order is the OAM order)"
                ),
            )
        )
        line = end + 1
    return issues
