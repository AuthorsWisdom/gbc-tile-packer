"""The pictures in the README keep the behavior the docs describe."""

from pathlib import Path

from gbc_tile_packer.analyze import analyze
from gbc_tile_packer.sprites import load_sprites

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def test_room_example_dedupes_one_mirror():
    result = analyze(EXAMPLES / "room.png", console="gbc", kind="background")
    assert result.ok
    assert result.raw_unique == 4
    assert result.stored_count == 3
    assert result.problems == []

    dmg = analyze(EXAMPLES / "room.png", console="dmg", kind="background")
    assert dmg.ok
    assert dmg.stored_count == 4


def test_coin_example_is_one_sprite_tile():
    result = analyze(EXAMPLES / "coins.png", console="gbc", kind="sprite")
    assert result.ok
    assert result.stored_count == 1
    assert result.max_colors_in_tile == 3


def test_crowd_example_warns_on_one_scanline():
    result = analyze(
        EXAMPLES / "coins.png",
        kind="sprite",
        sprites=load_sprites(EXAMPLES / "crowd.json"),
    )
    assert result.ok
    assert len(result.warnings) == 1
    assert "scanlines 40-47: 11 objects" in result.warnings[0].message


def test_too_many_example_marks_the_second_tile():
    result = analyze(EXAMPLES / "too-many.png")
    assert [issue.code for issue in result.problems] == ["too_many_colors"]
    assert result.problems[0].x == 8
    assert result.problems[0].y == 0
