"""Command line for gbc-tile-packer.

check scores a PNG. pack writes the GBDK and RGBDS files for the same image.
"""

from __future__ import annotations

import argparse
import json
import sys

from gbc_tile_packer import __version__
from gbc_tile_packer.analyze import analyze
from gbc_tile_packer.color import parse_hex_color
from gbc_tile_packer.debug_png import write_debug_png
from gbc_tile_packer.errors import UserError
from gbc_tile_packer.pack import can_export, write_pack
from gbc_tile_packer.report import analysis_to_json, render_report
from gbc_tile_packer.sprites import load_sprites
from gbc_tile_packer.symbols import c_symbol


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except UserError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gbc-tile-packer",
        description=(
            "Check Game Boy and Game Boy Color art against tile, palette, "
            "and sprite limits, and pack it for GBDK and RGBDS."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser(
        "check",
        help="score a PNG and print a report",
        description=(
            "Slice a PNG into 8x8 tiles, dedupe mirrors when the hardware can "
            "flip them, and report tile, color, palette, and sprite limits."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  gbc-tile-packer check room.png\n"
            "  gbc-tile-packer check room.png --console dmg\n"
            "  gbc-tile-packer check hero.png --kind sprite --sprites hero.json\n"
            "  gbc-tile-packer check room.png --debug-png room-debug.png\n"
            "\n"
            "limits follow Pan Docs: 8x8 tiles, 4 colors, object color 0\n"
            "transparent, 8+8 CGB palettes, 256 addressable tiles per VRAM\n"
            "bank (384 stored), 40 objects, 10 per scanline.\n"
            "\n"
            "Christopher Espinoza, Seven Swords Productions."
        ),
    )
    _add_image_options(check)
    check.add_argument(
        "--sprites",
        metavar="FILE",
        help="JSON placements to check against 40 objects and 10 per scanline",
    )
    check.add_argument("--json", action="store_true", help="print the report as JSON")
    check.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 when the report has warnings as well as problems",
    )
    check.add_argument(
        "--debug-png",
        metavar="FILE",
        help="write a PNG that outlines tiles over the color or palette limit",
    )
    check.add_argument(
        "--debug-scale",
        type=int,
        default=1,
        help="integer scale for --debug-png, from 1 to 8 (default: 1)",
    )
    check.set_defaults(func=cmd_check)

    pack = sub.add_parser(
        "pack",
        help="dedupe tiles and write GBDK and RGBDS files",
        description=(
            "Deduplicate tiles, assign palettes, and write 2bpp tile data, "
            "a tilemap, attributes, and palettes."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  gbc-tile-packer pack room.png --out build/\n"
            "  gbc-tile-packer pack hero.png --kind sprite --format gbdk --out build/\n"
            "\n"
            "RGBDS files match rgbgfx: .2bpp .tilemap .attrmap .pal\n"
            "GBDK files are a .h and a .c using set_bkg_data / set_sprite_data and RGB().\n"
            "\n"
            "Christopher Espinoza, Seven Swords Productions."
        ),
    )
    _add_image_options(pack)
    pack.add_argument("--out", required=True, metavar="DIR", help="directory to write into")
    pack.add_argument(
        "--format",
        choices=("gbdk", "rgbds", "both"),
        default="both",
        help="gbdk, rgbds, or both (default: both)",
    )
    pack.add_argument(
        "--name",
        help="C identifier and file stem (default: the image file name)",
    )
    pack.add_argument("--json", action="store_true", help="print the report as JSON")
    pack.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 when the report has warnings as well as problems",
    )
    pack.set_defaults(func=cmd_pack)
    return parser


def _add_image_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("image", help="PNG sprite sheet or background")
    parser.add_argument(
        "--console",
        choices=("dmg", "gbc"),
        default="gbc",
        help="dmg or gbc (default: gbc)",
    )
    parser.add_argument(
        "--kind",
        choices=("background", "sprite"),
        default="background",
        help="background map or object sheet (default: background)",
    )
    parser.add_argument(
        "--transparent",
        metavar="COLOR",
        help="sprite key color, #rrggbb or #rgb, treated as object color 0",
    )


def cmd_check(args: argparse.Namespace) -> int:
    key = parse_hex_color(args.transparent) if args.transparent else None
    sprites = load_sprites(args.sprites) if args.sprites else None
    result = analyze(
        args.image,
        console=args.console,
        kind=args.kind,
        transparent=key,
        sprites=sprites,
    )
    marked = _maybe_debug(args, result)
    if args.json:
        payload = analysis_to_json(result)
        if marked is not None:
            payload["debug_png"] = {"path": args.debug_png, "marked": marked}
        sys.stdout.write(dumps_payload(payload))
    else:
        sys.stdout.write(render_report(result))
        if marked is not None:
            noun = "tile" if marked == 1 else "tiles"
            print(f"wrote {args.debug_png} ({marked} {noun} marked)")
    return _status(result, strict=args.strict)


def _maybe_debug(args: argparse.Namespace, result) -> int | None:
    if not getattr(args, "debug_png", None):
        if getattr(args, "debug_scale", 1) not in {None, 1}:
            raise UserError("--debug-scale applies to --debug-png")
        return None
    return write_debug_png(args.image, args.debug_png, result, scale=args.debug_scale)


def cmd_pack(args: argparse.Namespace) -> int:
    key = parse_hex_color(args.transparent) if args.transparent else None
    result = analyze(
        args.image,
        console=args.console,
        kind=args.kind,
        transparent=key,
    )
    symbol = c_symbol(args.name) if args.name else c_symbol(args.image)
    formats = {"gbdk", "rgbds"} if args.format == "both" else {args.format}
    written = write_pack(result, args.out, symbol=symbol, formats=formats) if can_export(result) else []
    if args.json:
        payload = analysis_to_json(result)
        payload["wrote"] = [path.name for path in written]
        sys.stdout.write(dumps_payload(payload))
    else:
        sys.stdout.write(render_report(result))
        if not can_export(result):
            print("not writing output until the problems above are fixed", file=sys.stderr)
        else:
            for path in written:
                print(f"wrote {path}")
    return _status(result, strict=args.strict)


def dumps_payload(payload: dict) -> str:
    return json.dumps(payload, indent=2) + "\n"


def _status(result, *, strict: bool) -> int:
    if result.problems:
        return 1
    if strict and result.warnings:
        return 1
    return 0
