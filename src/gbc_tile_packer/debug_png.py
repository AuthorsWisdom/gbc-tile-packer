"""A PNG that paints the tiles the checker rejected.

Too many colors is red. A tile that does not fit in the palette budget is
orange. The border of the tile is solid, and the inside is a tint, so the
original pixels stay readable. A legend is drawn under the picture because
an 8x8 tile is easy to miss without one.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from gbc_tile_packer.errors import UserError
from gbc_tile_packer.limits import TILE_SIZE
from gbc_tile_packer.model import Analysis

TOO_MANY_COLORS = (220, 32, 67)
PALETTE_OVERFLOW = (242, 148, 25)
FILL_ALPHA = 110
LEGEND_HEIGHT = 44
LEGEND_MIN_WIDTH = 280
BACKDROP = (32, 32, 36, 255)

_OUTLINE = {
    "too_many_colors": TOO_MANY_COLORS,
    "palette_overflow": PALETTE_OVERFLOW,
}
_PRIORITY = {"too_many_colors": 0, "palette_overflow": 1}


def write_debug_png(
    source: str | Path,
    dest: str | Path,
    analysis: Analysis,
    *,
    scale: int = 1,
) -> int:
    """Write `dest` and return how many tiles were marked."""

    if scale < 1 or scale > 8:
        raise UserError("--debug-scale must be from 1 to 8")
    marks = _marks(analysis)
    try:
        with Image.open(source) as image:
            rgba = image.convert("RGBA")
    except OSError as exc:
        raise UserError(f"could not read {source}: {exc}") from exc

    backdrop = Image.new("RGBA", rgba.size, BACKDROP)
    backdrop.alpha_composite(rgba)
    picture = backdrop.convert("RGB")
    _paint(picture, marks)
    if scale != 1:
        nearest = Image.Resampling.NEAREST
        picture = picture.resize((picture.width * scale, picture.height * scale), nearest)

    canvas = _with_legend(picture, len(marks))
    destination = Path(dest)
    if destination.parent and not destination.parent.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(destination, "PNG")
    return len(marks)


def _marks(analysis: Analysis) -> dict[tuple[int, int], str]:
    found: dict[tuple[int, int], str] = {}
    for issue in analysis.problems:
        if issue.code not in _OUTLINE or issue.column is None or issue.row is None:
            continue
        key = (issue.column, issue.row)
        current = found.get(key)
        if current is None or _PRIORITY[issue.code] < _PRIORITY[current]:
            found[key] = issue.code
    return found


def _paint(picture: Image.Image, marks: dict[tuple[int, int], str]) -> None:
    pixels = picture.load()
    width, height = picture.size
    for (column, row), code in marks.items():
        color = _OUTLINE[code]
        x0 = column * TILE_SIZE
        y0 = row * TILE_SIZE
        for y in range(TILE_SIZE):
            for x in range(TILE_SIZE):
                px = x0 + x
                py = y0 + y
                if px >= width or py >= height:
                    continue
                if x in {0, TILE_SIZE - 1} or y in {0, TILE_SIZE - 1}:
                    pixels[px, py] = color
                else:
                    pixels[px, py] = _blend(pixels[px, py], color, FILL_ALPHA)


def _blend(source: tuple[int, int, int], color: tuple[int, int, int], alpha: int) -> tuple[int, int, int]:
    inverse = 255 - alpha
    return tuple(
        (source[channel] * inverse + color[channel] * alpha + 127) // 255 for channel in range(3)
    )


def _with_legend(picture: Image.Image, marked: int) -> Image.Image:
    width = max(picture.width, LEGEND_MIN_WIDTH)
    canvas = Image.new("RGB", (width, picture.height + LEGEND_HEIGHT), (24, 24, 28))
    canvas.paste(picture, (0, 0))
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default()
    top = picture.height
    draw.rectangle((8, top + 6, 18, top + 16), fill=TOO_MANY_COLORS)
    draw.text((24, top + 6), "too many colors", fill=(230, 230, 230), font=font)
    draw.rectangle((140, top + 6, 150, top + 16), fill=PALETTE_OVERFLOW)
    draw.text((156, top + 6), "palette does not fit", fill=(230, 230, 230), font=font)
    if marked == 0:
        summary = "no tiles marked"
    elif marked == 1:
        summary = "1 tile marked"
    else:
        summary = f"{marked} tiles marked"
    draw.text((8, top + 24), summary, fill=(180, 180, 180), font=font)
    return canvas
