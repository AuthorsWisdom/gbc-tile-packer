"""Results the checker, the packer, and the debug image all share."""

from __future__ import annotations

from dataclasses import dataclass, field

from gbc_tile_packer.color import Rgb555

Grid = tuple[tuple[int, ...], ...]


@dataclass
class Cell:
    """One 8x8 cell of the source image, after palette indexes are known."""

    column: int
    row: int
    x: int
    y: int
    color_count: int
    palette_index: int | None = None
    unique_id: int | None = None
    x_flip: bool = False
    y_flip: bool = False


@dataclass(frozen=True)
class Palette:
    """Four color slots. None is an unused slot, written as white in exports.

    Sprite palettes keep the transparent color in slot 0, even when no pixel
    uses it. Background palettes pack drawn colors from slot 0 upward.
    """

    colors: tuple[Rgb555 | None, Rgb555 | None, Rgb555 | None, Rgb555 | None]

    def used(self) -> list[Rgb555]:
        return [color for color in self.colors if color is not None]


@dataclass(frozen=True)
class Issue:
    severity: str  # "problem", "warning", or "note"
    code: str
    message: str
    x: int | None = None
    y: int | None = None
    column: int | None = None
    row: int | None = None


@dataclass
class Analysis:
    path: str
    width: int
    height: int
    columns: int
    rows: int
    console: str
    kind: str
    flips: bool
    dimensions_ok: bool
    index_order: str
    cells: list[Cell] = field(default_factory=list)
    unique: list[Grid] = field(default_factory=list)
    raw_unique: int = 0
    palettes: list[Palette] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    distinct_colors: int = 0
    max_colors_in_tile: int = 0
    rounded_colors: int = 0
    sprite_objects: int | None = None
    sprite_height: int | None = None

    @property
    def stored_count(self) -> int:
        return len(self.unique)

    def by_severity(self, severity: str) -> list[Issue]:
        return [issue for issue in self.issues if issue.severity == severity]

    @property
    def problems(self) -> list[Issue]:
        return self.by_severity("problem")

    @property
    def warnings(self) -> list[Issue]:
        return self.by_severity("warning")

    @property
    def notes(self) -> list[Issue]:
        return self.by_severity("note")

    @property
    def ok(self) -> bool:
        return not self.problems
