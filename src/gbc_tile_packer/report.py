"""Text and JSON reports for a finished analysis."""

from __future__ import annotations

import json

from gbc_tile_packer.limits import (
    OAM_OBJECTS,
    OBJECTS_PER_SCANLINE,
    TILES_ADDRESSABLE_PER_BANK,
    TILES_STORED_PER_BANK,
    addressable_tiles,
    color_limit,
    palette_budget,
    stored_tile_capacity,
    vram_banks,
)
from gbc_tile_packer.model import Analysis, Issue

_LIST_CAP = 40


def render_report(analysis: Analysis) -> str:
    console = "Game Boy Color" if analysis.console == "gbc" else "Game Boy"
    kind = "sprites" if analysis.kind == "sprite" else "background"
    lines = [analysis.path, f"  {console} {kind}"]
    if analysis.dimensions_ok:
        lines.append(
            f"  {analysis.width}x{analysis.height} px, "
            f"{analysis.columns}x{analysis.rows} tiles"
        )
    else:
        lines.append(f"  {analysis.width}x{analysis.height} px")

    if analysis.dimensions_ok:
        _tiles_section(lines, analysis)
        _colors_section(lines, analysis)
        _palettes_section(lines, analysis)
    if analysis.kind == "sprite" or analysis.sprite_objects is not None:
        _sprites_section(lines, analysis)

    _issue_section(lines, "Notes", analysis.notes, empty=None)
    _issue_section(lines, "Warnings", analysis.warnings, empty=None)
    _issue_section(lines, "Problems", analysis.problems, empty="none")

    lines.append("")
    if analysis.problems:
        lines.append(f"result: {_count(len(analysis.problems), 'problem')}")
    elif analysis.warnings:
        lines.append(f"result: fits, with {_count(len(analysis.warnings), 'warning')}")
    else:
        lines.append("result: fits")
    return "\n".join(lines) + "\n"


def analysis_to_json(analysis: Analysis) -> dict:
    return {
        "image": {
            "path": analysis.path,
            "width": analysis.width,
            "height": analysis.height,
            "columns": analysis.columns,
            "rows": analysis.rows,
        },
        "target": {
            "console": analysis.console,
            "kind": analysis.kind,
            "flips": analysis.flips,
        },
        "tiles": {
            "cells": analysis.columns * analysis.rows if analysis.dimensions_ok else 0,
            "unique_as_drawn": analysis.raw_unique,
            "stored": analysis.stored_count,
            "not_encoded": sum(1 for cell in analysis.cells if cell.unique_id is None),
            "addressable_budget": addressable_tiles(analysis.console),
            "pattern_storage": stored_tile_capacity(analysis.console),
            "within_budget": (
                analysis.dimensions_ok
                and analysis.stored_count <= addressable_tiles(analysis.console)
            ),
        },
        "colors": {
            "limit": color_limit(analysis.kind),
            "max_in_tile": analysis.max_colors_in_tile,
            "distinct": analysis.distinct_colors,
            "rounded": analysis.rounded_colors,
        },
        "palettes": {
            "count": len(analysis.palettes),
            "budget": palette_budget(analysis.console, analysis.kind),
            "index_order": analysis.index_order,
            "colors": [
                [None if color is None else [color.r, color.g, color.b] for color in palette.colors]
                for palette in analysis.palettes
            ],
        },
        "cells": [
            {
                "column": cell.column,
                "row": cell.row,
                "x": cell.x,
                "y": cell.y,
                "colors": cell.color_count,
                "palette": cell.palette_index,
                "tile": cell.unique_id,
                "bank": None if cell.unique_id is None else cell.unique_id // TILES_ADDRESSABLE_PER_BANK,
                "index": None if cell.unique_id is None else cell.unique_id % TILES_ADDRESSABLE_PER_BANK,
                "x_flip": cell.x_flip,
                "y_flip": cell.y_flip,
            }
            for cell in analysis.cells
        ],
        "sprites": (
            None
            if analysis.sprite_objects is None
            else {
                "objects": analysis.sprite_objects,
                "height": analysis.sprite_height,
                "oam_slots": OAM_OBJECTS,
                "per_scanline": OBJECTS_PER_SCANLINE,
            }
        ),
        "notes": [issue.message for issue in analysis.notes],
        "warnings": [issue.message for issue in analysis.warnings],
        "problems": [
            {
                "code": issue.code,
                "message": issue.message,
                "x": issue.x,
                "y": issue.y,
                "column": issue.column,
                "row": issue.row,
            }
            for issue in analysis.problems
        ],
        "ok": analysis.ok,
    }


def dumps_analysis(analysis: Analysis) -> str:
    return json.dumps(analysis_to_json(analysis), indent=2) + "\n"


def _tiles_section(lines: list[str], analysis: Analysis) -> None:
    banks = vram_banks(analysis.console)
    span = "1 bank" if banks == 1 else f"{banks} banks"
    lines.append("")
    lines.append("Tiles")
    lines.append(f"  cells: {analysis.columns * analysis.rows}")
    lines.append(f"  unique as drawn: {analysis.raw_unique}")
    lines.append(f"  stored: {analysis.stored_count}{_flip_clause(analysis)}")
    unencoded = sum(1 for cell in analysis.cells if cell.unique_id is None)
    if unencoded:
        lines.append(f"  not encoded: {unencoded}")
    budget = addressable_tiles(analysis.console)
    storage = stored_tile_capacity(analysis.console)
    if analysis.kind == "sprite":
        bank_clause = ""
        if analysis.console == "gbc":
            bank_clause = "; OAM bit 3 selects the bank"
        lines.append(
            f"  addressable budget: {budget} "
            f"(256 per bank at $8000-$8FFF, {span}{bank_clause})"
        )
        lines.append(
            f"  pattern storage: {storage} "
            "(384 per bank; objects cannot use the 128 tiles at $9000-$97FF)"
        )
    else:
        lines.append(
            f"  addressable budget: {budget} "
            f"(256 per bank, {span}; LCDC bit 4 selects which 256 of the "
            f"{TILES_STORED_PER_BANK} stored patterns)"
        )
        lines.append(
            f"  pattern storage: {storage} "
            f"({TILES_STORED_PER_BANK} per bank at $8000-$97FF)"
        )
    if unencoded and analysis.stored_count == 0:
        lines.append("  nothing stored")
    elif analysis.stored_count > budget:
        lines.append("  over budget")
    else:
        lines.append("  within budget")


def _flip_clause(analysis: Analysis) -> str:
    if not analysis.flips:
        return " (DMG background maps cannot flip tiles)"
    where = "object attributes" if analysis.kind == "sprite" else "GBC background attributes"
    saved = analysis.raw_unique - analysis.stored_count
    if saved == 0:
        return f" (no mirrored copies; {where} can store X/Y flip)"
    if saved == 1:
        return f" (1 mirrored pattern shares a tile; {where} store X/Y flip)"
    return f" ({saved} mirrored patterns share a tile; {where} store X/Y flip)"


def _colors_section(lines: list[str], analysis: Analysis) -> None:
    limit = color_limit(analysis.kind)
    lines.append("")
    lines.append("Colors")
    if analysis.kind == "sprite":
        lines.append(f"  opaque colors per object tile: {limit} (index 0 is transparent)")
    else:
        lines.append(f"  colors per tile: {limit}")
    lines.append(f"  most colors in one tile: {analysis.max_colors_in_tile}")
    over = [issue for issue in analysis.problems if issue.code == "too_many_colors"]
    if over:
        lines.append(f"  tiles over the limit: {len(over)}")
    else:
        lines.append("  no tile is over the limit")


def _palettes_section(lines: list[str], analysis: Analysis) -> None:
    budget = palette_budget(analysis.console, analysis.kind)
    label = "object" if analysis.kind == "sprite" else "background"
    lines.append("")
    lines.append("Palettes")
    lines.append(f"  distinct colors: {analysis.distinct_colors}")
    lines.append(f"  {len(analysis.palettes)} / {budget} {label} palettes")
    if analysis.kind == "sprite":
        order = (
            "PNG palette, after transparent index 0"
            if analysis.index_order == "png"
            else "darkest first, after transparent index 0"
        )
    else:
        order = "PNG palette" if analysis.index_order == "png" else "darkest first"
    lines.append(f"  index order: {order}")
    overflow = [issue for issue in analysis.problems if issue.code == "palette_overflow"]
    unencoded = any(cell.unique_id is None for cell in analysis.cells)
    if overflow:
        lines.append(f"  tiles that did not fit: {len(overflow)}")
    elif unencoded and not analysis.palettes:
        lines.append("  nothing encoded")
    else:
        lines.append("  within budget")


def _sprites_section(lines: list[str], analysis: Analysis) -> None:
    lines.append("")
    lines.append("Sprites")
    if analysis.sprite_objects is None:
        lines.append(
            "  placement not checked (pass --sprites file.json for the "
            f"{OAM_OBJECTS}-per-screen and {OBJECTS_PER_SCANLINE}-per-scanline limits)"
        )
        return
    lines.append(
        f"  {analysis.sprite_objects} objects, height {analysis.sprite_height} "
        f"({OAM_OBJECTS} OAM slots, {OBJECTS_PER_SCANLINE} per scanline)"
    )
    lines.append("  x is ignored for the per-line count; an off-screen x still counts")


def _issue_section(
    lines: list[str],
    title: str,
    issues: list[Issue],
    *,
    empty: str | None,
) -> None:
    if not issues and empty is None:
        return
    lines.append("")
    lines.append(title)
    if not issues:
        lines.append(f"  {empty}")
        return
    shown = issues[:_LIST_CAP]
    for issue in shown:
        lines.append(f"  {issue.message}")
    hidden = len(issues) - len(shown)
    if hidden:
        lines.append(f"  and {hidden} more (use --json for the full list)")


def _count(amount: int, word: str) -> str:
    if amount == 1:
        return f"1 {word}"
    return f"{amount} {word}s"
