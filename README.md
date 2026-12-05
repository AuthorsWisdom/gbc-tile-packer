# gbc-tile-packer

Check a PNG against Game Boy and Game Boy Color limits, then pack the tiles that pass into files GBDK-2020 and RGBDS already know how to load.

Art is 8×8 tiles, four colors to a palette, and a hard cap on how many of those tiles fit in VRAM. The usual way to find out a scene does not fit is to wire it into the game. This tool counts the tiles the hardware will actually store, including mirrors where the hardware has a flip bit, and names the cells that break a rule with their pixel position.

It is written in Python. Pillow reads the PNGs exported from Aseprite or LibreSprite, and `pip install` is the whole setup on a machine that already builds with GBDK or RGBDS.

Christopher Espinoza, Seven Swords Productions.
[AuthorsWisdom](https://github.com/AuthorsWisdom) on GitHub.

## Install

Python 3.10 or newer.

```bash
git clone https://github.com/AuthorsWisdom/gbc-tile-packer.git
cd gbc-tile-packer
pip install .
```

`pipx install .` works too, if you want the `gbc-tile-packer` command without touching the rest of a Python install. From a checkout, `python -m gbc_tile_packer` is the same command.

```bash
pip install -e ".[dev]"
python -m pytest
```

## Check

`examples/room.png` is a 32×24 background. Two of the brick tiles are mirrors.

```bash
gbc-tile-packer check examples/room.png
```

```text
examples/room.png
  Game Boy Color background
  32x24 px, 4x3 tiles

Tiles
  cells: 12
  unique as drawn: 4
  stored: 3 (1 mirrored pattern shares a tile; GBC background attributes store X/Y flip)
  addressable budget: 512 (256 per bank, 2 banks; LCDC bit 4 selects which 256 of the 384 stored patterns)
  pattern storage: 768 (384 per bank at $8000-$97FF)
  within budget

Colors
  colors per tile: 4
  most colors in one tile: 2
  no tile is over the limit

Palettes
  distinct colors: 4
  1 / 8 background palettes
  index order: darkest first
  within budget

Problems
  none

result: fits
```

The same picture on a DMG stores 4 tiles, not 3. A DMG background map cannot flip a tile, so both brick orientations take VRAM. The addressable budget on that run is 256, and pattern storage is 384.

```bash
gbc-tile-packer check examples/room.png --console dmg
```

`examples/coins.png` is a sprite sheet. Fully transparent pixels, and any pixel with alpha below 128, are object color 0 and are not counted as a drawn color. `--transparent '#ff00ff'` marks a key color the same way, which is the usual magenta backdrop.

```bash
gbc-tile-packer check examples/coins.png --kind sprite
```

That sheet is two drawings of one coin. The hardware can flip objects on both the DMG and the GBC, so it stores 1 tile.

### Sprite placements

The 40-object cap and the 10-per-scanline cap need a placement list. Coordinates are the sprite's top-left pixel on the 160×144 screen, which is OAM X minus 8 and OAM Y minus 16. `height` is 8 or 16 for every object, matching LCDC bit 2. List order is OAM order: on a crowded line the hardware keeps the first 10.

```json
{
  "height": 8,
  "objects": [
    {"x": 16, "y": 32}
  ]
}
```

`examples/crowd.json` is that file with 11 objects, all on `y: 40`.

```bash
gbc-tile-packer check examples/coins.png --kind sprite --sprites examples/crowd.json
```

```text
Sprites
  11 objects, height 8 (40 OAM slots, 10 per scanline)
  x is ignored for the per-line count; an off-screen x still counts

Warnings
  scanlines 40-47: 11 objects (limit 10; 1 dropped if this list order is the OAM order)

result: fits, with 1 warning
```

An object with X off the screen still uses one of the ten slots. Parking it fully above or below the screen (screen Y no longer overlaps a visible line) takes an OAM slot and does not touch the per-line count. More than 40 objects is a problem, not a warning: OAM has 40 entries.

`--json` prints the same report as one JSON object, including every cell's tile id, bank, palette, and flip flags. `--strict` turns warnings into a failing exit status.

| Exit status | Meaning |
| --- | --- |
| 0 | The image fits. Warnings may still be listed. |
| 1 | A limit is broken, or `--strict` found a warning. |
| 2 | The command, the PNG, or the JSON could not be read. |

## Pack

```bash
gbc-tile-packer pack examples/room.png --out build/
```

The command prints the same report, then writes:

| File | What it is |
| --- | --- |
| `room.2bpp` | Native tile data, 16 bytes per tile. Bit 7 of each bitplane is the leftmost pixel. |
| `room.tilemap` | One tile index per cell, row by row, no padding. |
| `room.attrmap` | One attribute byte per cell. Background bytes match the CGB map. Object bytes match OAM. |
| `room.pal` | Little-endian RGB555, four colors per palette. Unused slots are `$FFFF` (white). |
| `room.inc` | RGBDS `DEF` constants and a commented `INCBIN` block. |
| `room.h`, `room.c` | GBDK-2020 arrays and the `set_bkg_*` or `set_sprite_*` calls. |

`--format gbdk` or `--format rgbds` writes one side. `--name room` sets the file stem and the C identifier. Names are forced into a legal identifier (`My Room.png` becomes `my_room`).

From `room.c` for the sample room. Tile 1 is the brick. The attribute byte `0x20` is horizontal flip, so the mirrored brick reuses it:

```c
const uint8_t room_tiles[] = {
    /* tile 0 */
    0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,
    /* tile 1 */
    0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,0x00,0x0F,
    /* tile 2 */
    0xFF,0x00,0xFF,0x00,0xFF,0x00,0xFF,0x00,0xFF,0x00,0xFF,0x00,0xFF,0x00,0xFF,0x00,
};

const uint8_t room_map[] = {
    0x00,0x00,0x00,0x00,
    0x00,0x01,0x01,0x00,
    0x02,0x02,0x02,0x02,
};

const uint8_t room_attributes[] = {
    0x00,0x00,0x00,0x00,
    0x00,0x20,0x00,0x00,
    0x00,0x00,0x00,0x00,
};

const palette_color_t room_palettes[] = {
    /* palette 0 */
    RGB(12, 6, 3), RGB(6, 16, 6), RGB(22, 14, 8), RGB(16, 24, 31),
};
```

`room.h` has the counts and a comment you can paste under `DISPLAY_OFF` (or into VBlank). `set_bkg_data` takes a `uint8_t` count, so a full bank of 256 tiles is copied in pieces of at most 255, and a second bank is loaded with `VBK_REG = VBK_BANK_1`.

Include the `.c` from one translation unit. The arrays live there, and the header only declares them.

RGBDS, from the directory that contains the binaries:

```asm
SECTION "room", ROM0
room_tiles:
    INCBIN "room.2bpp"
room_map:
    INCBIN "room.tilemap"
room_attributes:
    INCBIN "room.attrmap"
room_palettes:
    INCBIN "room.pal"
```

A sheet that has a tile with too many colors, or that does not fit in the palette budget, is not written. The bytes would be a guess. A sheet that is only over the tile budget is still written, and the command exits 1 so those files are not dropped into a ROM by accident.

Object attribute bytes use OAM bit 4 for the DMG palette (OBP0 or OBP1). On GBC the palette is bits 0–2, and bit 3 selects the VRAM bank. Background bytes leave bit 4 clear, matching the CGB attribute map and `rgbgfx -a`.

## Debug PNG

```bash
gbc-tile-packer check examples/too-many.png --debug-png examples/too-many-debug.png --debug-scale 4
```

Red means the tile has more colors than 2bpp can hold. Orange means the tile's colors did not fit in the palette budget. The border is solid and the inside is only tinted.

![The second tile outlined in red, with a legend under the picture](examples/too-many-debug.png)

`--debug-scale` is an integer from 1 to 8. Nearest-neighbor scaling keeps the pixels square. A picture with no problems is still written, and the legend says nothing was marked.

## Limits

Numbers are from [Pan Docs](https://gbdev.io/pandocs/), not from the shorthand "384 tiles".

| Limit | DMG | GBC |
| --- | --- | --- |
| Tile | 8×8, 2 bits per pixel, 16 bytes | same |
| Colors in one tile | 4 for a background, 3 drawn colors for an object | same |
| Palettes | 1 background, 2 object | 8 background, 8 object |
| Tiles you can address at once | 256 | 512 (256 in each VRAM bank) |
| Patterns stored in VRAM | 384 | 768 |
| Objects | 40 in OAM, 10 selected per scanline | same |
| Hardware map | 32×32 tiles. The LCD shows 160×144 | same |
| Flip | Objects, in OAM | Objects, and background tiles via the attribute map |

[Tile Data](https://gbdev.io/pandocs/Tile_Data) is the source of the 384. `$8000–$97FF` holds 384 tiles of 16 bytes. A background map uses one addressing mode, selected by LCDC bit 4, and that mode sees 256 of them. Objects always use `$8000` addressing, so they see the 256 tiles at `$8000–$8FFF` and cannot use the 128 at `$9000–$97FF`. The pass/fail line uses those 256. The report also prints 384 so the storage figure is visible next to it.

On the GBC a second bank doubles both numbers ([Tile Maps](https://gbdev.io/pandocs/Tile_Maps), [OAM](https://gbdev.io/pandocs/OAM)). Background attribute bit 3 and OAM bit 3 pick the bank. That is 512 addressable tiles and 768 stored patterns, not 768 on screen at once. Changing LCDC bit 4 in the middle of the frame can show more. This tool does not assume you are doing that.

[Palettes](https://gbdev.io/pandocs/Palettes) and the [specifications table](https://gbdev.io/pandocs/Specifications): a DMG background has one 4-shade palette, and objects have two. The GBC has eight background palettes and eight object palettes, four stored colors each. The specifications table counts object palettes as ×3 because color 0 is stored and never drawn. A sprite tile with four opaque colors is rejected. One of them would be index 0 and would disappear.

Color indexes are darkest first, unless the PNG is indexed, in which case the file's palette order is kept. Object index 0 is the transparent color on every sprite palette. Colors are stored as RGB555. A source color that is not already the 8-bit expansion of a 5-bit channel (the same truncation as GBDK `RGB8`) is reported as a note and does not fail the check. `#ffffff` is exact. `#f8f8f8` collapses to the same white.

Background and objects share tile VRAM. The budget above is for the one image you passed. A scene that uses both has to split the banks itself.

A picture wider or taller than 32 tiles gets a warning. Each hardware map is 32×32 ([Tile Maps](https://gbdev.io/pandocs/Tile_Maps)). The data is still packed. You will scroll or stream it.

## What the packer will not invent

- It does not quantize a 5-color tile down to 4. Fix the art, or the report is the point.
- Palette fitting is greedy, largest sets first. It is not an optimal packing. [rgbgfx](https://rgbds.gbdev.io/docs/v0.9.4/rgbgfx.1) documents the same limit: assigning palettes is NP-complete, and a person who needs a specific order can build that palette by hand.
- It packs 8×8 patterns. In 8×16 mode the hardware ignores the low bit of the object tile id and draws two consecutive tiles. The scanline check uses the height you set in the JSON. Pairing those tiles is left to you.
- It does not write OAM. `--sprites` only checks the placement list. The packer writes the sheet.

## License

MIT. See [LICENSE](LICENSE).
