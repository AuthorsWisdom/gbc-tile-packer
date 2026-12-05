"""Game Boy 2bpp, the same layout Pan Docs shows for tile data.

Each row is two bytes. The first byte holds the low bit of each pixel and
the second holds the high bit. Bit 7 is the leftmost pixel. Color 0 is
transparent when the tile is used as an object.
https://gbdev.io/pandocs/Tile_Data
"""

from __future__ import annotations

from gbc_tile_packer.model import Grid


def encode_tile(grid: Grid) -> bytes:
    """Encode one 8x8 index grid into 16 bytes of native 2bpp."""

    if len(grid) != 8 or any(len(row) != 8 for row in grid):
        raise ValueError("a tile is 8x8 pixels")
    out = bytearray()
    for row in grid:
        low = 0
        high = 0
        for x, index in enumerate(row):
            if index not in {0, 1, 2, 3}:
                raise ValueError(f"color index {index} does not fit in 2 bits")
            shift = 7 - x
            low |= (index & 1) << shift
            high |= (index >> 1) << shift
        out.append(low)
        out.append(high)
    return bytes(out)


def encode_tiles(grids: list[Grid]) -> bytes:
    return b"".join(encode_tile(grid) for grid in grids)
