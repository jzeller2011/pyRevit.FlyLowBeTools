"""Generate the MatList ribbon icons: a list of material swatches, each
with a name line beside it. The swatches go full, half and empty so the
list reads as materials rather than a to-do checklist. Monochrome magenta
line art (docs/ui-standards.md).

Run with CPython 3 and Pillow (off firm machines):
    python3 dev/make_matlist_icon.py

Writes icon.png (light ribbon) and icon.dark.png (dark ribbon), 96 x 96 px,
transparent, in the colours from flylow_ui.palette.ICON_COLORS.
"""
from __future__ import print_function

import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
from flylow_ui import palette  # noqa: E402

SIZE = 96
SCALE = 4
STROKE = 6        # px at final size; matches the other icons
ROWS = (19, 48, 77)
TARGET = os.path.join(HERE, "..", "FlyLowBeTools.tab", "Materials.panel",
                      "MatList.pushbutton")


def _rgba(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (255,)


def _p(*pts):
    return [(x * SCALE, y * SCALE) for x, y in pts]


def _line(d, color, *pts):
    """Polyline with round joints and round end caps."""
    w = STROKE * SCALE
    d.line(_p(*pts), fill=color, width=w, joint="curve")
    r = w / 2.0
    for x, y in (pts[0], pts[-1]):
        d.ellipse((x * SCALE - r, y * SCALE - r, x * SCALE + r,
                   y * SCALE + r), fill=color)


def _swatch(d, color, x0, y0, x1, y1, fill):
    """Square swatch. The outline starts halfway down the left edge so
    every corner is a rounded joint. fill: "full", "half" or None."""
    if fill == "full":
        d.polygon(_p((x0, y0), (x1, y0), (x1, y1), (x0, y1)), fill=color)
    elif fill == "half":
        d.polygon(_p((x0, y1), (x1, y0), (x1, y1)), fill=color)
    mid = (y0 + y1) / 2.0
    _line(d, color, (x0, mid), (x0, y0), (x1, y0), (x1, y1), (x0, y1),
          (x0, mid))


def draw(color):
    img = Image.new("RGBA", (SIZE * SCALE, SIZE * SCALE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y, fill in zip(ROWS, ("full", "half", None)):
        _swatch(d, color, 9, y - 10, 29, y + 10, fill)
        _line(d, color, (42, y), (88, y))
    return img.resize((SIZE, SIZE), Image.LANCZOS)


def main(target=TARGET):
    for name, hex_color in sorted(palette.ICON_COLORS.items()):
        path = os.path.join(target, name)
        draw(_rgba(hex_color)).save(path)
        print("wrote", os.path.normpath(path))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else TARGET)
