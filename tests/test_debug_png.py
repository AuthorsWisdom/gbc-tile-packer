"""The debug PNG outlines the tiles the checker rejected."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from gbc_tile_packer.analyze import analyze
from gbc_tile_packer.cli import main
from gbc_tile_packer.debug_png import (
    LEGEND_HEIGHT,
    PALETTE_OVERFLOW,
    TOO_MANY_COLORS,
    write_debug_png,
)
from tests.images import exact, hstack, quadrant, solid, write_png

BLACK = (0, 0, 0)
RED = (255, 0, 0)


def test_color_violation_gets_a_solid_outline(tmp_path: Path):
    image = tmp_path / "busy.png"
    colors = [BLACK, RED, (0, 255, 0), (0, 0, 255), (255, 255, 0)]
    bad = [[colors[(x + y) % 5] for x in range(8)] for y in range(8)]
    good = solid(8, 8, BLACK)
    write_png(image, hstack([good, bad]))
    dest = tmp_path / "debug.png"
    result = analyze(image)
    marked = write_debug_png(image, dest, result)
    assert marked == 1
    painted = Image.open(dest).convert("RGB")
    assert painted.size == (max(16, 280), 8 + LEGEND_HEIGHT)
    assert painted.getpixel((0, 0)) == BLACK
    assert painted.getpixel((8, 0)) == TOO_MANY_COLORS
    # Interior of the bad tile is tinted, so the original pixel is no longer there.
    assert painted.getpixel((11, 3)) != colors[(3 + 3) % 5]


def test_palette_overflow_uses_the_other_color(tmp_path: Path):
    image = tmp_path / "rainbow.png"
    tiles = []
    for tile in range(9):
        colors = tuple(exact(1 + tile * 4 + offset) for offset in range(4))
        tiles.append(quadrant(colors))
    write_png(image, hstack(tiles))
    dest = tmp_path / "debug.png"
    result = analyze(image)
    assert write_debug_png(image, dest, result) == 1
    painted = Image.open(dest).convert("RGB")
    origins = [painted.getpixel((tile * 8, 0)) for tile in range(9)]
    assert origins.count(PALETTE_OVERFLOW) == 1
    assert TOO_MANY_COLORS not in origins


def test_clean_image_is_copied_with_no_marks(tmp_path: Path):
    image = tmp_path / "room.png"
    write_png(image, solid(8, 8, BLACK))
    dest = tmp_path / "nested" / "debug.png"
    result = analyze(image)
    assert write_debug_png(image, dest, result, scale=2) == 0
    painted = Image.open(dest).convert("RGB")
    assert painted.size[1] == 16 + LEGEND_HEIGHT
    assert painted.getpixel((0, 0)) == BLACK
    assert painted.getpixel((1, 1)) == BLACK


def test_cli_writes_the_debug_png(tmp_path: Path, capsys):
    image = tmp_path / "busy.png"
    colors = [BLACK, RED, (0, 255, 0), (0, 0, 255), (255, 255, 0)]
    write_png(image, [[colors[(x + y) % 5] for x in range(8)] for y in range(8)])
    dest = tmp_path / "debug.png"
    assert main(["check", str(image), "--debug-png", str(dest)]) == 1
    assert dest.is_file()
    assert Image.open(dest).getpixel((0, 0)) == TOO_MANY_COLORS
    assert f"wrote {dest} (1 tile marked)" in capsys.readouterr().out
    assert main(["check", str(image), "--debug-scale", "2"]) == 2
