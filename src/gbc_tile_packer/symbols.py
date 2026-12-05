"""Turn a file name into a C and RGBDS identifier."""

from __future__ import annotations

import re
from pathlib import Path

# A short set. Generated sources are included as C, so these would not compile.
_C_KEYWORDS = {
    "auto",
    "break",
    "case",
    "char",
    "const",
    "continue",
    "default",
    "do",
    "double",
    "else",
    "enum",
    "extern",
    "float",
    "for",
    "goto",
    "if",
    "int",
    "long",
    "register",
    "return",
    "short",
    "signed",
    "sizeof",
    "static",
    "struct",
    "switch",
    "typedef",
    "union",
    "unsigned",
    "void",
    "volatile",
    "while",
}


def c_symbol(name: str) -> str:
    """`My Room.png` and `my-room` both become `my_room`."""

    stem = Path(name).name
    if "." in stem:
        stem = stem.rsplit(".", 1)[0]
    stem = stem.lower()
    stem = re.sub(r"[^a-z0-9]+", "_", stem).strip("_")
    if not stem or stem[0].isdigit():
        stem = f"art_{stem}".rstrip("_")
    if stem in _C_KEYWORDS:
        stem = f"{stem}_art"
    return stem
