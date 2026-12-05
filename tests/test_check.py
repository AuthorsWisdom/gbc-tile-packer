"""Checker reports: tiles, colors, palettes, flips, and sprite scanlines."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from gbc_tile_packer.analyze import analyze
from gbc_tile_packer.cli import main
from gbc_tile_packer.color import Rgb555, parse_hex_color
from gbc_tile_packer.report import render_report
from tests.images import exact, hstack, quadrant, solid, vstack, write_png

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
RED = (255, 0, 0)
GREEN = (0, 255, 0)
BLUE = (0, 0, 255)
YELLOW = (255, 255, 0)
MAGENTA = (255, 0, 255)


def test_solid_tile_fits_on_both_consoles(tmp_path: Path):
    path = tmp_path / "room.png"
    write_png(path, solid(16, 8, BLACK))
    result = analyze(path, console="gbc", kind="background")
    assert result.ok
    assert result.raw_unique == 1
    assert result.stored_count == 1
    assert result.cells[0].unique_id == result.cells[1].unique_id == 0
    assert len(result.palettes) == 1
    text = render_report(result)
    assert "result: fits" in text
    assert "addressable budget: 512" in text
    assert "pattern storage: 768" in text
    assert "384 per bank" in text


def test_horizontal_mirrors_dedupe_only_when_hardware_can_flip(tmp_path: Path):
    path = tmp_path / "mirror.png"
    left = [[BLACK if x < 4 else WHITE for x in range(8)] for _ in range(8)]
    right = [[WHITE if x < 4 else BLACK for x in range(8)] for _ in range(8)]
    write_png(path, hstack([left, right]))

    gbc = analyze(path, console="gbc", kind="background")
    assert gbc.stored_count == 1
    assert gbc.raw_unique == 2
    assert gbc.cells[0].x_flip is False
    assert gbc.cells[1].x_flip is True
    assert gbc.cells[0].unique_id == gbc.cells[1].unique_id
    assert "mirrored pattern shares a tile" in render_report(gbc)

    dmg = analyze(path, console="dmg", kind="background")
    assert dmg.stored_count == 2
    assert dmg.flips is False
    assert all(not cell.x_flip and not cell.y_flip for cell in dmg.cells)
    assert "cannot flip" in render_report(dmg)

    dmg_sprite = analyze(path, console="dmg", kind="sprite")
    assert dmg_sprite.stored_count == 1
    assert dmg_sprite.cells[1].x_flip is True


def test_vertical_mirror_sets_y_flip(tmp_path: Path):
    path = tmp_path / "vmirror.png"
    top = [[BLACK] * 8 for _ in range(4)] + [[WHITE] * 8 for _ in range(4)]
    bottom = [[WHITE] * 8 for _ in range(4)] + [[BLACK] * 8 for _ in range(4)]
    write_png(path, vstack([top, bottom]))
    result = analyze(path, console="gbc", kind="background")
    assert result.stored_count == 1
    assert result.cells[0].y_flip is False
    assert result.cells[1].y_flip is True
    assert result.cells[1].x_flip is False


def test_five_colors_names_the_tile_origin(tmp_path: Path):
    path = tmp_path / "busy.png"
    colors = [BLACK, RED, GREEN, BLUE, YELLOW]
    rows = [[colors[(x + y) % 5] for x in range(8)] for y in range(8)]
    write_png(path, rows)
    result = analyze(path)
    assert not result.ok
    problem = result.problems[0]
    assert problem.code == "too_many_colors"
    assert (problem.x, problem.y) == (0, 0)
    assert "pixel (0, 0): 5 colors (limit 4)" in render_report(result)


def test_sprite_with_four_opaque_colors_is_rejected(tmp_path: Path):
    path = tmp_path / "hero.png"
    colors = [BLACK, RED, GREEN, BLUE]
    rows = [[colors[(x + y) % 4] for x in range(8)] for y in range(8)]
    write_png(path, rows)
    result = analyze(path, kind="sprite")
    assert result.problems[0].code == "too_many_colors"
    assert "4 opaque colors" in result.problems[0].message
    assert "transparent" in result.problems[0].message


def test_sprite_keeps_three_opaque_colors_and_transparency(tmp_path: Path):
    path = tmp_path / "hero.png"
    clear = (0, 0, 0, 0)
    rows = []
    for y in range(8):
        row = []
        for x in range(8):
            if x == 0:
                row.append(clear)
            else:
                row.append((RED, GREEN, BLUE)[(x + y) % 3])
        rows.append(row)
    write_png(path, rows)
    result = analyze(path, kind="sprite")
    assert result.ok
    assert result.palettes[0].colors[0] == Rgb555(0, 0, 0)
    assert result.max_colors_in_tile == 3


def test_magenta_key_is_transparent_for_sprites(tmp_path: Path):
    path = tmp_path / "hero.png"
    rows = [[MAGENTA if x < 2 else RED for x in range(8)] for _ in range(8)]
    write_png(path, rows)
    result = analyze(path, kind="sprite", transparent=MAGENTA)
    assert result.ok
    assert result.max_colors_in_tile == 1
    assert result.palettes[0].colors[0] == Rgb555(31, 0, 31)


def test_nine_disjoint_palettes_overflow_the_ninth_tile(tmp_path: Path):
    path = tmp_path / "rainbow.png"
    tiles = []
    for tile in range(9):
        colors = tuple(exact(1 + tile * 4 + offset) for offset in range(4))
        tiles.append(quadrant(colors))
    write_png(path, hstack(tiles))
    result = analyze(path, console="gbc", kind="background")
    overflow = [issue for issue in result.problems if issue.code == "palette_overflow"]
    assert len(result.palettes) == 8
    assert len(overflow) == 1
    assert overflow[0].x is not None
    text = render_report(result)
    assert "tiles that did not fit: 1" in text
    assert "does not fit in 8 palettes" in text


def test_dmg_background_has_one_palette_of_four(tmp_path: Path):
    path = tmp_path / "shades.png"
    tiles = [solid(8, 8, exact(index + 1)) for index in range(5)]
    write_png(path, hstack(tiles))
    result = analyze(path, console="dmg", kind="background")
    assert len(result.palettes) == 1
    assert sum(issue.code == "palette_overflow" for issue in result.problems) == 1

    fitting = tmp_path / "four.png"
    write_png(fitting, hstack(tiles[:4]))
    assert analyze(fitting, console="dmg", kind="background").ok


def test_dmg_sprites_have_two_palettes_of_three(tmp_path: Path):
    def sprite(start: int):
        colors = [exact(start), exact(start + 1), exact(start + 2)]
        return [[colors[x % 3] for x in range(8)] for _ in range(8)]

    fitting = tmp_path / "two.png"
    write_png(fitting, hstack([sprite(1), sprite(10)]))
    fit = analyze(fitting, console="dmg", kind="sprite")
    assert fit.ok
    assert len(fit.palettes) == 2

    crowded = tmp_path / "three.png"
    write_png(crowded, hstack([sprite(1), sprite(10), sprite(20)]))
    over = analyze(crowded, console="dmg", kind="sprite")
    assert sum(issue.code == "palette_overflow" for issue in over.problems) == 1


def test_indexed_png_keeps_palette_order(tmp_path: Path):
    path = tmp_path / "indexed.png"
    image = Image.new("P", (8, 8))
    # White is palette index 0, black is index 1. Luminance would reverse that.
    image.putpalette([255, 255, 255, 0, 0, 0] + [0] * (768 - 6))
    image.putpixel((0, 0), 1)
    image.save(path, "PNG")
    result = analyze(path)
    assert result.index_order == "png"
    assert result.palettes[0].colors[0] == Rgb555(31, 31, 31)
    assert result.palettes[0].colors[1] == Rgb555(0, 0, 0)


def test_rgb_png_orders_darkest_first(tmp_path: Path):
    path = tmp_path / "rgb.png"
    rows = [[WHITE] * 8 for _ in range(8)]
    rows[0][0] = BLACK
    write_png(path, rows)
    result = analyze(path)
    assert result.index_order == "luminance"
    assert result.palettes[0].colors[0] == Rgb555(0, 0, 0)
    assert result.palettes[0].colors[1] == Rgb555(31, 31, 31)


def test_inexact_rgb555_is_a_note_not_a_failure(tmp_path: Path):
    path = tmp_path / "off.png"
    write_png(path, solid(8, 8, (7, 0, 0)))
    result = analyze(path)
    assert result.ok
    assert result.palettes[0].colors[0] == Rgb555(0, 0, 0)
    assert result.rounded_colors == 1
    assert "1 source color is not exact RGB555" in render_report(result)
    assert "result: fits\n" in render_report(result)

    # #ffffff is the 8-bit expansion of hardware white, not a rounding error.
    # #f8f8f8 collapses to that same white.
    white = tmp_path / "white.png"
    write_png(white, solid(8, 8, WHITE))
    assert analyze(white).rounded_colors == 0
    near = tmp_path / "near.png"
    write_png(near, solid(8, 8, (248, 248, 248)))
    near_result = analyze(near)
    assert near_result.rounded_colors == 1
    assert near_result.palettes[0].colors[0] == Rgb555(31, 31, 31)


def test_partial_alpha_warns_and_strict_fails(tmp_path: Path):
    path = tmp_path / "fade.png"
    write_png(path, solid(8, 8, (255, 0, 0, 128)))
    result = analyze(path, kind="background")
    assert result.ok
    assert result.warnings[0].code == "partial_alpha"
    # 255 * 128 / 255 = 128, which is an exact 5-bit channel (16).
    assert result.palettes[0].colors[0] == Rgb555(16, 0, 0)
    assert main(["check", str(path)]) == 0
    assert main(["check", str(path), "--strict"]) == 1


def test_background_does_not_treat_clear_pixels_as_holes(tmp_path: Path):
    path = tmp_path / "hole.png"
    write_png(path, solid(8, 8, (0, 0, 255, 0)))
    result = analyze(path, kind="background")
    assert result.warnings[0].code == "background_alpha"
    assert result.palettes[0].colors[0] == Rgb555(0, 0, 31)


def test_scanline_warning_counts_offscreen_x_and_not_offscreen_y(tmp_path: Path):
    path = tmp_path / "sheet.png"
    write_png(path, solid(8, 8, RED))
    crowded = tmp_path / "crowded.json"
    objects = [{"x": 0, "y": 0} for _ in range(10)]
    objects.append({"x": 200, "y": 0})
    crowded.write_text(json.dumps({"height": 8, "objects": objects}), encoding="utf-8")
    result = analyze(path, kind="sprite", sprites=_sprites(crowded))
    assert result.ok
    assert result.warnings[0].code == "scanline"
    assert "scanlines 0-7: 11 objects" in result.warnings[0].message

    parked = tmp_path / "parked.json"
    parked_objects = [{"x": 0, "y": 0} for _ in range(10)]
    parked_objects.append({"x": 0, "y": 200})
    parked.write_text(json.dumps({"objects": parked_objects}), encoding="utf-8")
    quiet = analyze(path, kind="sprite", sprites=_sprites(parked))
    assert quiet.ok
    assert quiet.warnings == []
    assert quiet.sprite_objects == 11


def test_sixteen_pixel_objects_cover_sixteen_lines(tmp_path: Path):
    path = tmp_path / "sheet.png"
    write_png(path, solid(8, 8, RED))
    meta = tmp_path / "tall.json"
    meta.write_text(
        json.dumps({"height": 16, "objects": [{"x": 0, "y": 0} for _ in range(11)]}),
        encoding="utf-8",
    )
    result = analyze(path, kind="sprite", sprites=_sprites(meta))
    assert "scanlines 0-15: 11 objects" in result.warnings[0].message


def test_forty_first_object_is_a_problem_even_off_screen(tmp_path: Path):
    path = tmp_path / "sheet.png"
    write_png(path, solid(8, 8, RED))
    meta = tmp_path / "too-many.json"
    meta.write_text(
        json.dumps({"objects": [{"x": 0, "y": 200} for _ in range(41)]}),
        encoding="utf-8",
    )
    result = analyze(path, kind="sprite", sprites=_sprites(meta))
    assert [issue.code for issue in result.problems] == ["oam_capacity"]
    assert "41 objects exceeds the 40 OAM slots" in render_report(result)


def test_map_larger_than_32_by_32_warns(tmp_path: Path):
    path = tmp_path / "wide.png"
    write_png(path, solid(33 * 8, 8, BLACK))
    result = analyze(path)
    assert result.ok
    assert result.stored_count == 1
    assert any(issue.code == "map_size" for issue in result.warnings)


def test_dimensions_must_be_multiples_of_eight(tmp_path: Path):
    path = tmp_path / "odd.png"
    write_png(path, solid(7, 8, BLACK))
    result = analyze(path)
    assert result.problems[0].code == "dimensions"
    assert "7x8" in result.problems[0].message
    assert result.cells == []


def test_sprite_sheet_without_placements_says_so(tmp_path: Path):
    path = tmp_path / "hero.png"
    write_png(path, solid(8, 8, RED))
    text = render_report(analyze(path, kind="sprite"))
    assert "placement not checked" in text
    assert "--sprites" in text


def test_cli_json_and_exit_codes(tmp_path: Path, capsys):
    good = tmp_path / "good.png"
    write_png(good, solid(8, 8, WHITE))
    assert main(["check", str(good), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["tiles"]["stored"] == 1
    assert payload["palettes"]["budget"] == 8
    assert payload["cells"][0]["x"] == 0

    bad = tmp_path / "bad.png"
    colors = [BLACK, RED, GREEN, BLUE, YELLOW]
    write_png(bad, [[colors[(x + y) % 5] for x in range(8)] for y in range(8)])
    assert main(["check", str(bad), "--console", "dmg"]) == 1
    assert "pixel (0, 0)" in capsys.readouterr().out

    assert main(["check", str(tmp_path / "missing.png")]) == 2
    assert "no such image" in capsys.readouterr().err
    assert main(["check", str(good), "--transparent", "#ff00ff"]) == 2
    assert main(["check", str(good), "--kind", "sprite", "--transparent", "nope"]) == 2


def test_cli_help_mentions_the_limits(capsys):
    try:
        main(["check", "--help"])
    except SystemExit as exc:
        assert exc.code == 0
    text = capsys.readouterr().out
    assert "10 per scanline" in text
    assert "256" in text


def test_parse_hex_color():
    assert parse_hex_color("#f0a") == (255, 0, 170)
    assert parse_hex_color("00ff00") == (0, 255, 0)


def _sprites(path: Path):
    from gbc_tile_packer.sprites import load_sprites

    return load_sprites(path)
