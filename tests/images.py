"""Tiny PNGs built in the test process, so the fixtures stay readable."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

Rgb = tuple[int, int, int]
Rgba = tuple[int, int, int, int]
Pixel = Rgb | Rgba


def write_png(path: Path, rows: list[list[Pixel]]) -> None:
    height = len(rows)
    width = len(rows[0])
    image = Image.new("RGBA", (width, height))
    flat: list[Rgba] = []
    for row in rows:
        for pixel in row:
            if len(pixel) == 3:
                flat.append((pixel[0], pixel[1], pixel[2], 255))
            else:
                flat.append(pixel)  # type: ignore[arg-type]
    image.putdata(flat)
    image.save(path, "PNG")


def solid(width: int, height: int, color: Pixel) -> list[list[Pixel]]:
    return [[color for _ in range(width)] for _ in range(height)]


def hstack(tiles: list[list[list[Pixel]]]) -> list[list[Pixel]]:
    height = len(tiles[0])
    rows: list[list[Pixel]] = []
    for y in range(height):
        row: list[Pixel] = []
        for tile in tiles:
            row.extend(tile[y])
        rows.append(row)
    return rows


def vstack(tiles: list[list[list[Pixel]]]) -> list[list[Pixel]]:
    rows: list[list[Pixel]] = []
    for tile in tiles:
        rows.extend(tile)
    return rows


def quadrant(colors: tuple[Pixel, Pixel, Pixel, Pixel]) -> list[list[Pixel]]:
    """Four 4x4 blocks: top-left, top-right, bottom-left, bottom-right."""

    rows: list[list[Pixel]] = []
    for y in range(8):
        row: list[Pixel] = []
        for x in range(8):
            index = (0 if x < 4 else 1) + (0 if y < 4 else 2)
            row.append(colors[index])
        rows.append(row)
    return rows


def exact(index: int) -> Rgb:
    """An 8-bit color that survives the RGB555 round trip as a unique value."""

    return ((index & 31) << 3, ((index >> 5) & 31) << 3, ((index >> 10) & 31) << 3)
