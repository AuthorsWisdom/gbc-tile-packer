"""2bpp encoding and the GBDK / RGBDS exporters."""

from __future__ import annotations

import json
from pathlib import Path

from gbc_tile_packer.cli import main
from gbc_tile_packer.encode import encode_tile
from gbc_tile_packer.symbols import c_symbol
from tests.images import hstack, solid, vstack, write_png

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
RED = (255, 0, 0)

# Pan Docs, Tile Data: the worked example.
PAN_DOCS_TILE = bytes.fromhex("3C7E4242424242427E5E7E0A7C56387C")


def test_pan_docs_bitplanes_round_trip():
    grid = _decode(PAN_DOCS_TILE)
    assert grid[0] == (0, 2, 3, 3, 3, 3, 2, 0)
    assert encode_tile(grid) == PAN_DOCS_TILE


def test_bit_order_of_a_single_pixel():
    rows = [[0] * 8 for _ in range(8)]
    rows[0][0] = 1
    assert encode_tile(tuple(tuple(row) for row in rows))[:2] == bytes((0x80, 0x00))
    rows[0][0] = 0
    rows[0][7] = 2
    assert encode_tile(tuple(tuple(row) for row in rows))[:2] == bytes((0x00, 0x01))
    rows[0][7] = 3
    assert encode_tile(tuple(tuple(row) for row in rows))[:2] == bytes((0x01, 0x01))


def test_pack_writes_rgbds_and_gbdk(tmp_path: Path):
    image = tmp_path / "room.png"
    write_png(image, solid(8, 8, RED))
    out = tmp_path / "build"
    assert main(["pack", str(image), "--out", str(out), "--name", "Room"]) == 0
    names = {path.name for path in out.iterdir()}
    assert names == {
        "room.2bpp",
        "room.tilemap",
        "room.attrmap",
        "room.pal",
        "room.inc",
        "room.h",
        "room.c",
    }
    # One solid tile is sixteen zero bytes. Red is RGB555 (31, 0, 0) = $001F.
    assert (out / "room.2bpp").read_bytes() == bytes(16)
    assert (out / "room.tilemap").read_bytes() == bytes([0])
    assert (out / "room.attrmap").read_bytes() == bytes([0])
    assert (out / "room.pal").read_bytes()[:4] == bytes([0x1F, 0x00, 0xFF, 0xFF])
    header = (out / "room.h").read_text(encoding="utf-8")
    source = (out / "room.c").read_text(encoding="utf-8")
    assert "#define ROOM_TILE_COUNT 1u" in header
    assert "set_bkg_palette(0, ROOM_PALETTE_COUNT, room_palettes);" in header
    assert "RGB(31, 0, 0)" in source
    assert "RGB(31, 31, 31) /* unused */" in source
    include = (out / "room.inc").read_text(encoding="utf-8")
    assert "DEF ROOM_TILE_COUNT EQU 1" in include
    assert 'INCBIN "room.2bpp"' in include


def test_mirror_is_one_tile_with_the_flip_bit(tmp_path: Path):
    image = tmp_path / "mirror.png"
    left = [[BLACK if x < 4 else WHITE for x in range(8)] for _ in range(8)]
    right = [[WHITE if x < 4 else BLACK for x in range(8)] for _ in range(8)]
    write_png(image, hstack([left, right]))
    out = tmp_path / "out"
    assert main(["pack", str(image), "--out", str(out), "--console", "gbc"]) == 0
    # Stored tile is black on the left: indexes 0,0,0,0,1,1,1,1 → low bits 0x0F.
    assert (out / "mirror.2bpp").read_bytes() == bytes([0x0F, 0x00] * 8)
    assert (out / "mirror.tilemap").read_bytes() == bytes([0, 0])
    assert (out / "mirror.attrmap").read_bytes() == bytes([0x00, 0x20])
    assert (out / "mirror.pal").read_bytes()[:4] == bytes([0x00, 0x00, 0xFF, 0x7F])


def test_dmg_object_palette_uses_oam_bit_4(tmp_path: Path):
    image = tmp_path / "actors.png"
    write_png(image, hstack([_ranked_tile(1), _ranked_tile(8)]))
    out = tmp_path / "out"
    assert (
        main(
            [
                "pack",
                str(image),
                "--out",
                str(out),
                "--console",
                "dmg",
                "--kind",
                "sprite",
            ]
        )
        == 0
    )
    # Same index pattern, two DMG palettes. Bit 4 is OBP1, bit 0 agrees with it.
    assert (out / "actors.2bpp").read_bytes() == _encode_ranked()
    assert (out / "actors.attrmap").read_bytes() == bytes([0x00, 0x11])
    gbc = tmp_path / "gbc"
    assert (
        main(
            [
                "pack",
                str(image),
                "--out",
                str(gbc),
                "--console",
                "gbc",
                "--kind",
                "sprite",
            ]
        )
        == 0
    )
    assert (gbc / "actors.attrmap").read_bytes() == bytes([0x00, 0x01])


def test_second_vram_bank_sets_attribute_bit_3(tmp_path: Path):
    image = tmp_path / "sheet.png"
    write_png(image, _bank_image())
    out = tmp_path / "out"
    code = main(["pack", str(image), "--out", str(out), "--console", "gbc", "--name", "sheet"])
    assert code == 0
    assert len((out / "sheet.2bpp").read_bytes()) == 257 * 16
    attr = (out / "sheet.attrmap").read_bytes()
    assert attr[0] & 0x08 == 0
    assert attr[256] & 0x08
    header = (out / "sheet.h").read_text(encoding="utf-8")
    assert "#define SHEET_TILE_COUNT 257u" in header
    assert "#define SHEET_TILE_COUNT_BANK_0 256u" in header
    assert "#define SHEET_TILE_COUNT_BANK_1 1u" in header
    assert "set_bkg_data(0, 255, sheet_tiles);" in header
    assert "VBK_REG = VBK_BANK_1;" in header

    dmg = tmp_path / "dmg"
    assert main(["pack", str(image), "--out", str(dmg), "--console", "dmg", "--name", "sheet"]) == 1
    assert len((dmg / "sheet.2bpp").read_bytes()) == 257 * 16
    assert "DMG has one VRAM bank" in (dmg / "sheet.h").read_text(encoding="utf-8")


def test_broken_tiles_are_not_written(tmp_path: Path, capsys):
    image = tmp_path / "busy.png"
    colors = [BLACK, RED, (0, 255, 0), (0, 0, 255), (255, 255, 0)]
    write_png(image, [[colors[(x + y) % 5] for x in range(8)] for y in range(8)])
    out = tmp_path / "out"
    assert main(["pack", str(image), "--out", str(out)]) == 1
    assert not out.exists()
    assert "not writing output" in capsys.readouterr().err


def test_format_gbdk_skips_the_binaries(tmp_path: Path):
    image = tmp_path / "coin.png"
    write_png(image, solid(8, 8, BLACK))
    out = tmp_path / "out"
    assert main(["pack", str(image), "--out", str(out), "--format", "gbdk"]) == 0
    assert {path.name for path in out.iterdir()} == {"coin.h", "coin.c"}


def test_pack_json_lists_files(tmp_path: Path, capsys):
    image = tmp_path / "coin.png"
    write_png(image, solid(8, 8, BLACK))
    out = tmp_path / "out"
    assert main(["pack", str(image), "--out", str(out), "--format", "rgbds", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert "coin.2bpp" in payload["wrote"]
    assert "coin.h" not in payload["wrote"]


def test_sprite_header_uses_sprite_calls(tmp_path: Path):
    image = tmp_path / "hero.png"
    write_png(image, solid(8, 8, RED))
    out = tmp_path / "out"
    assert main(["pack", str(image), "--out", str(out), "--kind", "sprite"]) == 0
    header = (out / "hero.h").read_text(encoding="utf-8")
    assert "set_sprite_palette" in header
    assert "set_sprite_data" in header
    assert "OAM byte" in header


def test_vertical_flip_bit(tmp_path: Path):
    image = tmp_path / "vmirror.png"
    top = [[BLACK] * 8 for _ in range(4)] + [[WHITE] * 8 for _ in range(4)]
    bottom = [[WHITE] * 8 for _ in range(4)] + [[BLACK] * 8 for _ in range(4)]
    write_png(image, vstack([top, bottom]))
    out = tmp_path / "out"
    assert main(["pack", str(image), "--out", str(out)]) == 0
    assert (out / "vmirror.attrmap").read_bytes() == bytes([0x00, 0x40])
    assert len((out / "vmirror.2bpp").read_bytes()) == 16


def test_symbol_names():
    assert c_symbol("/tmp/My-Room.PNG") == "my_room"
    assert c_symbol("int") == "int_art"
    assert c_symbol("2coins.png") == "art_2coins"


def _decode(data: bytes) -> tuple[tuple[int, ...], ...]:
    rows = []
    for y in range(8):
        low = data[y * 2]
        high = data[y * 2 + 1]
        row = []
        for x in range(8):
            bit = 7 - x
            row.append((((high >> bit) & 1) << 1) | ((low >> bit) & 1))
        rows.append(tuple(row))
    return tuple(rows)


def _ranked_tile(start: int):
    """Three grays, darkest at x % 3 == 0, so two tiles share one index pattern."""

    shades = [(start * 8, 0, 0), ((start + 1) * 8, 0, 0), ((start + 2) * 8, 0, 0)]
    return [[shades[x % 3] for x in range(8)] for _ in range(8)]


def _encode_ranked() -> bytes:
    # Opaque colors land in indexes 1, 2, 3. Index 0 is the unused transparent slot.
    row = []
    for x in range(8):
        row.append((x % 3) + 1)
    grid = tuple(tuple(row) for _ in range(8))
    return encode_tile(grid)


def _marker_tile(n: int):
    grid = [[BLACK for _ in range(8)] for _ in range(8)]
    grid[0][7] = WHITE
    grid[7][0] = WHITE
    grid[7][7] = WHITE
    for bit in range(16):
        if n & (1 << bit):
            y, x = divmod(bit, 8)
            grid[1 + y][x] = WHITE
    return grid


def _bank_image():
    columns = 16
    rows = []
    for row in range(17):
        tiles = []
        for column in range(columns):
            number = row * columns + column
            tiles.append(_marker_tile(0 if number > 256 else number))
        rows.append(hstack(tiles))
    return vstack(rows)
