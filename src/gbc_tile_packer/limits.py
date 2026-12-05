"""Hardware limits, checked against Pan Docs rather than folklore.

Tile storage and addressing:
    https://gbdev.io/pandocs/Tile_Data
    The region $8000-$97FF holds 384 tiles of 16 bytes. One background
    addressing mode (LCDC bit 4) can see 256 of them. Objects always use
    $8000 addressing, so they also see 256 tiles, and never the block at
    $9000-$97FF.

    CGB mode has a second VRAM bank (768 stored patterns). Background
    attribute bit 3 and OAM attribute bit 3 choose the bank:
    https://gbdev.io/pandocs/Tile_Maps
    https://gbdev.io/pandocs/OAM

Palettes:
    https://gbdev.io/pandocs/Palettes
    https://gbdev.io/pandocs/Specifications
    DMG: 1 background palette of 4 shades, 2 object palettes.
    CGB: 8 background palettes and 8 object palettes, 4 colors each.
    Specifications lists object palettes as 2x3 (DMG) and 8x3 (CGB) because
    color 0 is stored but never drawn.

Objects:
    https://gbdev.io/pandocs/OAM
    40 objects in OAM, 10 selected per scanline. X and Y flip exist on DMG
    and CGB. Background X/Y flip exists only as a CGB map attribute.

Maps:
    https://gbdev.io/pandocs/Tile_Maps
    Each hardware map is 32x32 tiles. The LCD shows 160x144 pixels.
"""

from __future__ import annotations

TILE_SIZE = 8
BYTES_PER_TILE = 16
COLORS_PER_PALETTE = 4

TILES_ADDRESSABLE_PER_BANK = 256
TILES_STORED_PER_BANK = 384

PALETTES_CGB = 8
PALETTES_DMG_BACKGROUND = 1
PALETTES_DMG_OBJECT = 2

OBJECT_OPAQUE_COLORS = 3

OAM_OBJECTS = 40
OBJECTS_PER_SCANLINE = 10

SCREEN_WIDTH = 160
SCREEN_HEIGHT = 144
OBJECT_WIDTH = 8
MAP_WIDTH_TILES = 32
MAP_HEIGHT_TILES = 32

Console = str
Kind = str


def vram_banks(console: Console) -> int:
    if console not in {"dmg", "gbc"}:
        raise ValueError(f"unknown console {console!r}")
    return 2 if console == "gbc" else 1


def addressable_tiles(console: Console) -> int:
    """Tiles one image can reference at the same time.

    Background and objects both top out at 256 patterns per VRAM bank.
    They are not additive: both layers read the same banks.
    """

    return TILES_ADDRESSABLE_PER_BANK * vram_banks(console)


def stored_tile_capacity(console: Console) -> int:
    """Physical pattern slots, including ones the current map mode cannot see."""

    return TILES_STORED_PER_BANK * vram_banks(console)


def palette_budget(console: Console, kind: Kind) -> int:
    if console == "gbc":
        return PALETTES_CGB
    if kind == "sprite":
        return PALETTES_DMG_OBJECT
    return PALETTES_DMG_BACKGROUND


def color_limit(kind: Kind) -> int:
    """Opaque colors one tile may use.

    Background tiles use all 4 indexes. Object index 0 is transparent, so a
    sprite tile can show 3 colors.
    """

    if kind == "sprite":
        return OBJECT_OPAQUE_COLORS
    return COLORS_PER_PALETTE


def palette_capacity(kind: Kind) -> int:
    """Color slots a palette can devote to drawn pixels."""

    return color_limit(kind)


def flips_allowed(console: Console, kind: Kind) -> bool:
    """True when the hardware can mirror this kind of tile.

    Object OAM has had X and Y flip since the DMG. Background flip lives in
    the CGB attribute map, so a DMG background must store both orientations.
    """

    if kind == "sprite":
        return True
    return console == "gbc"
