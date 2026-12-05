"""The numbers the checker enforces, taken from Pan Docs."""

from gbc_tile_packer.limits import (
    OAM_OBJECTS,
    OBJECTS_PER_SCANLINE,
    addressable_tiles,
    color_limit,
    flips_allowed,
    palette_budget,
    stored_tile_capacity,
)


def test_tile_storage_and_addressing():
    # $8000-$97FF is 384 tiles. One LCDC bit 4 mode, and objects, see 256.
    # CGB doubles both figures with the second VRAM bank.
    assert stored_tile_capacity("dmg") == 384
    assert stored_tile_capacity("gbc") == 768
    assert addressable_tiles("dmg") == 256
    assert addressable_tiles("gbc") == 512


def test_palettes_and_object_transparency():
    assert palette_budget("dmg", "background") == 1
    assert palette_budget("dmg", "sprite") == 2
    assert palette_budget("gbc", "background") == 8
    assert palette_budget("gbc", "sprite") == 8
    assert color_limit("background") == 4
    assert color_limit("sprite") == 3


def test_flips_match_the_hardware_that_actually_has_them():
    assert flips_allowed("dmg", "background") is False
    assert flips_allowed("gbc", "background") is True
    assert flips_allowed("dmg", "sprite") is True
    assert flips_allowed("gbc", "sprite") is True


def test_oam_counts():
    assert OAM_OBJECTS == 40
    assert OBJECTS_PER_SCANLINE == 10
