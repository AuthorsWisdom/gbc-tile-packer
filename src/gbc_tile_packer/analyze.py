"""Slice a PNG into 8x8 tiles and score it against the hardware.

Palette packing is greedy and not optimal. Tile patterns are deduped after
colors have been given indexes, so the unique-tile count is the number of
2bpp patterns the packer will actually store, including mirrors when the
hardware has a flip bit.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, UnidentifiedImageError

from gbc_tile_packer.color import (
    Rgb555,
    flatten_over_black,
    quantize,
    sort_key,
    was_rounded,
)
from gbc_tile_packer.errors import UserError
from gbc_tile_packer.limits import (
    MAP_HEIGHT_TILES,
    MAP_WIDTH_TILES,
    OAM_OBJECTS,
    TILE_SIZE,
    addressable_tiles,
    color_limit,
    flips_allowed,
    palette_budget,
    palette_capacity,
)
from gbc_tile_packer.model import Analysis, Cell, Grid, Issue, Palette
from gbc_tile_packer.sprites import SpriteList, scanline_issues

# Alpha below this, on a sprite, is transparent. The PPU has no translucency.
SPRITE_ALPHA_CUTOFF = 128


def analyze(
    path: str | Path,
    *,
    console: str = "gbc",
    kind: str = "background",
    transparent: tuple[int, int, int] | None = None,
    sprites: SpriteList | None = None,
) -> Analysis:
    if console not in {"dmg", "gbc"}:
        raise UserError("--console must be dmg or gbc")
    if kind not in {"background", "sprite"}:
        raise UserError("--kind must be background or sprite")
    if transparent is not None and kind != "sprite":
        raise UserError(
            "--transparent is for --kind sprite; background color 0 is drawn"
        )

    width, height, pixels, embedded = _load(path)
    dimensions_ok = width > 0 and height > 0 and width % TILE_SIZE == 0 and height % TILE_SIZE == 0
    columns = width // TILE_SIZE if dimensions_ok else 0
    rows = height // TILE_SIZE if dimensions_ok else 0
    analysis = Analysis(
        path=str(path),
        width=width,
        height=height,
        columns=columns,
        rows=rows,
        console=console,
        kind=kind,
        flips=flips_allowed(console, kind),
        dimensions_ok=dimensions_ok,
        index_order="png" if embedded else "luminance",
        sprite_objects=None if sprites is None else len(sprites.objects),
        sprite_height=None if sprites is None else sprites.height,
    )

    if width <= 0 or height <= 0:
        analysis.issues.append(
            Issue(
                "problem",
                "dimensions",
                f"image is {width}x{height}; there are no pixels to pack",
            )
        )
    elif not dimensions_ok:
        analysis.issues.append(
            Issue(
                "problem",
                "dimensions",
                f"image is {width}x{height}; both dimensions must be multiples of 8",
            )
        )
    else:
        _score_tiles(
            analysis,
            pixels,
            embedded,
            transparent=transparent,
        )

    if sprites is not None:
        _score_sprites(analysis, sprites)
    return analysis


def _load(
    path: str | Path,
) -> tuple[int, int, list[tuple[int, int, int, int]], dict[Rgb555, int]]:
    try:
        with Image.open(path) as image:
            image.load()
            embedded = _embedded_palette(image)
            rgba = image.convert("RGBA")
            width, height = rgba.size
            pixels = _rgba_pixels(rgba)
    except FileNotFoundError as exc:
        raise UserError(f"no such image: {path}") from exc
    except UnidentifiedImageError as exc:
        raise UserError(f"could not read {path}: not a PNG this tool understands") from exc
    except OSError as exc:
        raise UserError(f"could not read {path}: {exc}") from exc
    return width, height, pixels, embedded


def _rgba_pixels(image: Image.Image) -> list[tuple[int, int, int, int]]:
    data = image.tobytes()
    return [
        (data[index], data[index + 1], data[index + 2], data[index + 3])
        for index in range(0, len(data), 4)
    ]


def _embedded_palette(image: Image.Image) -> dict[Rgb555, int]:
    if image.mode not in {"P", "PA"}:
        return {}
    raw = image.getpalette() or []
    found: dict[Rgb555, int] = {}
    for index in range(len(raw) // 3):
        red, green, blue = raw[index * 3 : index * 3 + 3]
        color = quantize(red, green, blue)
        if color not in found:
            found[color] = index
    return found


def _score_tiles(
    analysis: Analysis,
    pixels: list[tuple[int, int, int, int]],
    embedded: dict[Rgb555, int],
    *,
    transparent: tuple[int, int, int] | None,
) -> None:
    limit = color_limit(analysis.kind)
    capacity = palette_capacity(analysis.kind)
    budget = palette_budget(analysis.console, analysis.kind)
    partial_alpha = False
    clear_background = False
    rounded: set[tuple[int, int, int]] = set()
    distinct: set[Rgb555] = set()
    transparent_color = Rgb555(0, 0, 0)
    saw_transparent = False

    tiles: list[_Tile] = []
    for row in range(analysis.rows):
        for column in range(analysis.columns):
            samples, colors, flags = _read_cell(
                pixels,
                analysis.width,
                column,
                row,
                kind=analysis.kind,
                transparent=transparent,
            )
            partial_alpha = partial_alpha or flags.partial_alpha
            clear_background = clear_background or flags.clear_background
            rounded |= flags.rounded
            distinct |= colors
            if flags.transparent_rgb is not None and not saw_transparent:
                transparent_color = flags.transparent_rgb
                saw_transparent = True
            tiles.append(
                _Tile(
                    column=column,
                    row=row,
                    x=column * TILE_SIZE,
                    y=row * TILE_SIZE,
                    samples=samples,
                    colors=colors,
                )
            )

    analysis.distinct_colors = len(distinct)
    analysis.max_colors_in_tile = max((len(tile.colors) for tile in tiles), default=0)
    analysis.rounded_colors = len(rounded)

    if rounded:
        amount = len(rounded)
        if amount == 1:
            lead = "1 source color is not exact RGB555 and was rounded"
        else:
            lead = f"{amount} source colors are not exact RGB555 and were rounded"
        analysis.issues.append(
            Issue(
                "note",
                "rgb555",
                f"{lead} (the low 3 bits are dropped, same as GBDK RGB8)",
            )
        )
    if partial_alpha and analysis.kind == "sprite":
        analysis.issues.append(
            Issue(
                "warning",
                "partial_alpha",
                (
                    "partial alpha was treated as transparent below 128 and opaque "
                    "otherwise; objects have no translucency"
                ),
            )
        )
    if partial_alpha and analysis.kind == "background":
        analysis.issues.append(
            Issue(
                "warning",
                "partial_alpha",
                "partial alpha was flattened over black; background tiles have no translucency",
            )
        )
    if clear_background:
        analysis.issues.append(
            Issue(
                "warning",
                "background_alpha",
                "fully transparent pixels kept their RGB color; background tiles cannot be transparent",
            )
        )
    if analysis.columns > MAP_WIDTH_TILES or analysis.rows > MAP_HEIGHT_TILES:
        analysis.issues.append(
            Issue(
                "warning",
                "map_size",
                (
                    f"image is {analysis.columns}x{analysis.rows} tiles; "
                    f"a hardware tile map is {MAP_WIDTH_TILES}x{MAP_HEIGHT_TILES}"
                ),
            )
        )

    encoded: list[_Tile] = []
    for tile in tiles:
        cell = Cell(
            column=tile.column,
            row=tile.row,
            x=tile.x,
            y=tile.y,
            color_count=len(tile.colors),
        )
        analysis.cells.append(cell)
        tile.cell = cell
        if len(tile.colors) > limit:
            if analysis.kind == "sprite":
                message = (
                    f"pixel ({tile.x}, {tile.y}): {len(tile.colors)} opaque colors "
                    f"(limit {limit}; object color 0 is transparent)"
                )
            else:
                message = f"pixel ({tile.x}, {tile.y}): {len(tile.colors)} colors (limit {limit})"
            analysis.issues.append(
                Issue(
                    "problem",
                    "too_many_colors",
                    message,
                    x=tile.x,
                    y=tile.y,
                    column=tile.column,
                    row=tile.row,
                )
            )
            continue
        encoded.append(tile)

    color_sets = [tile.colors for tile in encoded]
    raw_palettes, assignment = _assign_palettes(color_sets, capacity, budget)
    analysis.palettes = [
        _freeze_palette(
            colors,
            kind=analysis.kind,
            transparent=transparent_color,
            embedded=embedded,
        )
        for colors in raw_palettes
    ]

    grids: list[tuple[_Tile, Grid]] = []
    for tile in encoded:
        palette_index = assignment[tile.colors]
        if palette_index is None:
            analysis.issues.append(
                Issue(
                    "problem",
                    "palette_overflow",
                    f"pixel ({tile.x}, {tile.y}): does not fit in {budget} palettes",
                    x=tile.x,
                    y=tile.y,
                    column=tile.column,
                    row=tile.row,
                )
            )
            continue
        tile.cell.palette_index = palette_index
        grids.append((tile, _index_grid(tile.samples, analysis.palettes[palette_index], analysis.kind)))

    _dedupe(analysis, grids)

    budget_tiles = addressable_tiles(analysis.console)
    if analysis.stored_count > budget_tiles:
        analysis.issues.append(
            Issue(
                "problem",
                "tile_budget",
                (
                    f"{analysis.stored_count} stored tiles exceeds "
                    f"{budget_tiles} addressable tiles"
                ),
            )
        )


def _score_sprites(analysis: Analysis, sprites: SpriteList) -> None:
    if len(sprites.objects) > OAM_OBJECTS:
        analysis.issues.append(
            Issue(
                "problem",
                "oam_capacity",
                f"{len(sprites.objects)} objects exceeds the {OAM_OBJECTS} OAM slots",
            )
        )
    analysis.issues.extend(scanline_issues(sprites))


class _Flags:
    def __init__(self) -> None:
        self.partial_alpha = False
        self.clear_background = False
        self.rounded: set[tuple[int, int, int]] = set()
        self.transparent_rgb: Rgb555 | None = None


class _Tile:
    def __init__(
        self,
        *,
        column: int,
        row: int,
        x: int,
        y: int,
        samples: list[list[Rgb555 | None]],
        colors: frozenset[Rgb555],
    ) -> None:
        self.column = column
        self.row = row
        self.x = x
        self.y = y
        self.samples = samples
        self.colors = colors
        self.cell: Cell


def _read_cell(
    pixels: list[tuple[int, int, int, int]],
    width: int,
    column: int,
    row: int,
    *,
    kind: str,
    transparent: tuple[int, int, int] | None,
) -> tuple[list[list[Rgb555 | None]], frozenset[Rgb555], _Flags]:
    flags = _Flags()
    samples: list[list[Rgb555 | None]] = []
    colors: set[Rgb555] = set()
    origin_x = column * TILE_SIZE
    origin_y = row * TILE_SIZE
    for y in range(TILE_SIZE):
        line: list[Rgb555 | None] = []
        for x in range(TILE_SIZE):
            red, green, blue, alpha = pixels[(origin_y + y) * width + origin_x + x]
            hidden = _is_transparent(
                red, green, blue, alpha, kind=kind, key=transparent, flags=flags
            )
            if hidden:
                if flags.transparent_rgb is None:
                    flags.transparent_rgb = quantize(red, green, blue)
                line.append(None)
                continue
            red, green, blue = _apply_background_alpha(red, green, blue, alpha, kind=kind)
            if was_rounded(red, green, blue):
                flags.rounded.add((red, green, blue))
            color = quantize(red, green, blue)
            colors.add(color)
            line.append(color)
        samples.append(line)
    return samples, frozenset(colors), flags


def _is_transparent(
    red: int,
    green: int,
    blue: int,
    alpha: int,
    *,
    kind: str,
    key: tuple[int, int, int] | None,
    flags: _Flags,
) -> bool:
    if kind != "sprite":
        if 0 < alpha < 255:
            flags.partial_alpha = True
            # The caller still wants a color; flattening happens there.
        if alpha == 0:
            flags.clear_background = True
        return False
    if 0 < alpha < 255:
        flags.partial_alpha = True
    if key is not None and (red, green, blue) == key:
        return True
    return alpha < SPRITE_ALPHA_CUTOFF


def _apply_background_alpha(
    red: int, green: int, blue: int, alpha: int, *, kind: str
) -> tuple[int, int, int]:
    if kind == "background" and 0 < alpha < 255:
        return flatten_over_black(red, green, blue, alpha)
    return red, green, blue


# The first draft of _read_cell forgot to flatten. Do it inside _read_cell
# by rewriting the function body cleanly below... wait, I already wrote
# _read_cell without flatten. I need to fix _read_cell to call
# _apply_background_alpha. I'll patch it.


def _assign_palettes(
    color_sets: list[frozenset[Rgb555]],
    capacity: int,
    budget: int,
) -> tuple[list[set[Rgb555]], dict[frozenset[Rgb555], int | None]]:
    """Largest sets first. A set joins the palette it overlaps most, else a new one."""

    order = sorted(set(color_sets), key=lambda colors: (-len(colors), tuple(sorted(colors))))
    palettes: list[set[Rgb555]] = []
    assignment: dict[frozenset[Rgb555], int | None] = {}
    for colors in order:
        best_index: int | None = None
        best_rank: tuple[int, ...] | None = None
        for index, palette in enumerate(palettes):
            if colors <= palette:
                rank = (0, len(palette), index)
            else:
                merged = palette | colors
                if len(merged) > capacity:
                    continue
                rank = (1, -len(palette & colors), -len(merged), index)
            if best_rank is None or rank < best_rank:
                best_rank = rank
                best_index = index
        if best_index is None:
            if len(palettes) >= budget:
                assignment[colors] = None
            else:
                palettes.append(set(colors))
                assignment[colors] = len(palettes) - 1
        else:
            palettes[best_index].update(colors)
            assignment[colors] = best_index
    return palettes, assignment


def _freeze_palette(
    colors: set[Rgb555],
    *,
    kind: str,
    transparent: Rgb555,
    embedded: dict[Rgb555, int],
) -> Palette:
    ordered = sorted(colors, key=lambda color: sort_key(color, embedded))
    slots: list[Rgb555 | None] = [None, None, None, None]
    if kind == "sprite":
        slots[0] = transparent
        for index, color in enumerate(ordered):
            slots[index + 1] = color
    else:
        for index, color in enumerate(ordered):
            slots[index] = color
    return Palette(colors=(slots[0], slots[1], slots[2], slots[3]))


def _index_grid(samples: list[list[Rgb555 | None]], palette: Palette, kind: str) -> Grid:
    lookup: dict[Rgb555, int] = {}
    for index, color in enumerate(palette.colors):
        if color is None:
            continue
        if kind == "sprite" and index == 0:
            continue
        lookup[color] = index
    rows: list[tuple[int, ...]] = []
    for line in samples:
        indexes: list[int] = []
        for sample in line:
            if sample is None:
                indexes.append(0)
            else:
                indexes.append(lookup[sample])
        rows.append(tuple(indexes))
    return tuple(rows)


def _dedupe(analysis: Analysis, grids: list[tuple[_Tile, Grid]]) -> None:
    raw: set[Grid] = set()
    stored_ids: dict[Grid, int] = {}
    for tile, grid in grids:
        raw.add(grid)
        stored, x_flip, y_flip = _canonical(grid, analysis.flips)
        if stored not in stored_ids:
            stored_ids[stored] = len(analysis.unique)
            analysis.unique.append(stored)
        tile.cell.unique_id = stored_ids[stored]
        tile.cell.x_flip = x_flip
        tile.cell.y_flip = y_flip
    analysis.raw_unique = len(raw)


def _canonical(grid: Grid, allow_flips: bool) -> tuple[Grid, bool, bool]:
    """Pick the orientation whose indexes sort first.

    The returned flips are what the hardware must apply to that stored tile
    to get `grid` back. Flipping twice is the identity, so storing the flipped
    grid and setting the same flip bits reproduces the source.
    """

    best: tuple[tuple, bool, bool, Grid] | None = None
    for y_flip in (False, True):
        for x_flip in (False, True):
            if not allow_flips and (x_flip or y_flip):
                continue
            stored = _flip(grid, x_flip, y_flip)
            rank = (stored, int(x_flip) + int(y_flip), int(y_flip), int(x_flip))
            if best is None or rank < best[0]:
                best = (rank, x_flip, y_flip, stored)
    assert best is not None
    return best[3], best[1], best[2]


def _flip(grid: Grid, x_flip: bool, y_flip: bool) -> Grid:
    rows = list(grid)
    if y_flip:
        rows.reverse()
    if x_flip:
        rows = [tuple(reversed(row)) for row in rows]
    return tuple(tuple(row) for row in rows)
