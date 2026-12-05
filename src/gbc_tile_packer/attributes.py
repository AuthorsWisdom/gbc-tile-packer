"""One attribute byte per cell.

Background bytes match the CGB map in VRAM bank 1 (and what rgbgfx writes):
bits 0-2 palette, bit 3 bank, bit 5 horizontal flip, bit 6 vertical flip.
https://gbdev.io/pandocs/Tile_Maps

Object bytes match OAM byte 3. On DMG the palette is bit 4 (OBP0 or OBP1).
On GBC the palette is bits 0-2, and bit 3 selects the VRAM bank. Flip bits
are the same on both consoles.
https://gbdev.io/pandocs/OAM
"""

from __future__ import annotations


def attribute_byte(
    *,
    kind: str,
    console: str,
    palette: int,
    bank: int,
    x_flip: bool,
    y_flip: bool,
) -> int:
    value = palette & 0x07
    if bank:
        value |= 1 << 3
    # DMG objects select OBP with bit 4. Palette indexes are only 0 or 1 there,
    # so bit 4 and bit 0 agree. GBC ignores bit 4 and reads bits 0-2.
    if kind == "sprite" and console == "dmg" and palette & 1:
        value |= 1 << 4
    if x_flip:
        value |= 1 << 5
    if y_flip:
        value |= 1 << 6
    return value


def hardware_bank(unique_id: int, console: str) -> int:
    """Bank bit stored in the attribute. Extra tiles past the last bank clamp."""

    bank = unique_id // 256
    if console != "gbc":
        return 0
    return min(bank, 1)


def hardware_index(unique_id: int) -> int:
    return unique_id % 256
