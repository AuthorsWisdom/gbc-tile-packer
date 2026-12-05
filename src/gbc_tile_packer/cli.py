"""Command line for gbc-tile-packer.

check scores a PNG. Later commands pack the same analysis into GBDK and RGBDS
files and paint a debug image.
"""

from __future__ import annotations

import argparse
import sys

from gbc_tile_packer import __version__
from gbc_tile_packer.analyze import analyze
from gbc_tile_packer.color import parse_hex_color
from gbc_tile_packer.errors import UserError
from gbc_tile_packer.report import dumps_analysis, render_report
from gbc_tile_packer.sprites import load_sprites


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
            "and sprite limits."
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
    check.set_defaults(func=cmd_check)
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
    if args.json:
        sys.stdout.write(dumps_analysis(result))
    else:
        sys.stdout.write(render_report(result))
    if result.problems:
        return 1
    if args.strict and result.warnings:
        return 1
    return 0
