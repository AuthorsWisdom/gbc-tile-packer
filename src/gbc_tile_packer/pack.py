"""Pack an analysis into GBDK sources and RGBDS binaries.

Tiles that use too many colors, or that do not fit in the palette budget,
are not written: the bytes would be a guess. A sheet that is only over the
tile budget is still written, and the process exits with an error so it is
not dropped into a ROM by accident.
"""

from __future__ import annotations

from pathlib import Path

from gbc_tile_packer.export_gbdk import gbdk_header, gbdk_source
from gbc_tile_packer.export_rgbds import (
    attrmap_bytes,
    palette_bytes,
    rgbds_include,
    tile_bytes,
    tilemap_bytes,
)
from gbc_tile_packer.model import Analysis
from gbc_tile_packer.symbols import c_symbol

BLOCKING = {"dimensions", "too_many_colors", "palette_overflow"}


def can_export(analysis: Analysis) -> bool:
    if not analysis.dimensions_ok:
        return False
    return not any(issue.code in BLOCKING for issue in analysis.problems)


def write_pack(
    analysis: Analysis,
    out_dir: str | Path,
    *,
    symbol: str | None = None,
    formats: set[str] | None = None,
) -> list[Path]:
    if not can_export(analysis):
        return []
    chosen = formats if formats is not None else {"gbdk", "rgbds"}
    name = symbol or c_symbol(Path(analysis.path).name)
    destination = Path(out_dir)
    destination.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    if "rgbds" in chosen:
        binaries = {
            f"{name}.2bpp": tile_bytes(analysis),
            f"{name}.tilemap": tilemap_bytes(analysis),
            f"{name}.attrmap": attrmap_bytes(analysis),
            f"{name}.pal": palette_bytes(analysis),
        }
        for filename, data in binaries.items():
            path = destination / filename
            path.write_bytes(data)
            written.append(path)
        include = destination / f"{name}.inc"
        include.write_text(rgbds_include(analysis, name), encoding="utf-8")
        written.append(include)
    if "gbdk" in chosen:
        header = destination / f"{name}.h"
        source = destination / f"{name}.c"
        header.write_text(gbdk_header(analysis, name), encoding="utf-8")
        source.write_text(gbdk_source(analysis, name), encoding="utf-8")
        written.extend((header, source))
    return written
