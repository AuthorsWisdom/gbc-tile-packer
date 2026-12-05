"""RGB555 colors and the hex keys artists pass on the command line.

CGB color RAM stores 5 bits per channel. GBDK's RGB8() drops the low 3 bits
(value >> 3), and this tool does the same so a packed palette matches what
set_bkg_palette will load.
"""

from __future__ import annotations

from dataclasses import dataclass

from gbc_tile_packer.errors import UserError


@dataclass(frozen=True, order=True)
class Rgb555:
    """One CGB color. Channels are 0-31."""

    r: int
    g: int
    b: int

    def luminance(self) -> int:
        # Same weights rgbgfx uses, applied to the 5-bit channels.
        return 2126 * self.r + 7152 * self.g + 722 * self.b

    def word(self) -> int:
        """Little-endian RGB555 with bit 15 clear, as a Python int."""

        return (self.b << 10) | (self.g << 5) | self.r


def quantize(r: int, g: int, b: int) -> Rgb555:
    return Rgb555(r >> 3, g >> 3, b >> 3)


def expand_channel(five: int) -> int:
    """8-bit form of a 5-bit channel. 0 stays 0 and 31 becomes 255."""

    return (five << 3) | (five >> 2)


def was_rounded(r: int, g: int, b: int) -> bool:
    """True when >> 3 would change the color away from its 5-bit expansion.

    Pure white (#ffffff) is the expansion of 31, so it is exact even though
    its low 3 bits are set. A near-white such as #f8f8f8 collapses to the
    same hardware color and is reported.
    """

    return any(expand_channel(channel >> 3) != channel for channel in (r, g, b))


def flatten_over_black(r: int, g: int, b: int, alpha: int) -> tuple[int, int, int]:
    """Composite a pixel onto black. Background tiles have no translucency."""

    return (
        (r * alpha + 127) // 255,
        (g * alpha + 127) // 255,
        (b * alpha + 127) // 255,
    )


def parse_hex_color(text: str) -> tuple[int, int, int]:
    """Parse #rgb or #rrggbb into an 8-bit RGB triple."""

    raw = text.strip().lower()
    if raw.startswith("#"):
        raw = raw[1:]
    if len(raw) == 3 and all(ch in "0123456789abcdef" for ch in raw):
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) != 6 or any(ch not in "0123456789abcdef" for ch in raw):
        raise UserError(f"color must look like #ff00aa or #f0a, not {text!r}")
    return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))


def sort_key(color: Rgb555, embedded: dict[Rgb555, int]) -> tuple[int, ...]:
    """PNG palette order when the file has one, otherwise darkest first."""

    if color in embedded:
        return (0, embedded[color])
    return (1, color.luminance(), color.r, color.g, color.b)
