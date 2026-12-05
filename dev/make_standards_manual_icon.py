"""Generate the Standards Manual ribbon icon. Monochrome magenta line art
(docs/ui-standards.md): an open book with text lines, and a magnifying
glass over its lower right corner (browse + search).

Run with CPython 3 and Pillow (off firm machines):
    python3 dev/make_standards_manual_icon.py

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
STROKE = 6        # px at final size; even weight across the set
BUTTON = os.path.join(HERE, "..", "FlyLowBeTools.tab", "Standards.panel",
                      "Standards Manual.pushbutton")


def _rgba(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (255,)


def _line(d, color, w, s, points):
    d.line([(x * s, y * s) for x, y in points], fill=color, width=w,
           joint="curve")


def draw(color):
    s = SCALE
    img = Image.new("RGBA", (SIZE * s, SIZE * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = STROKE * s
    # open book: two pages meeting at the spine
    _line(d, color, w, s, [(48, 22), (30, 16), (8, 18), (8, 74), (30, 72),
                           (48, 78), (66, 72), (88, 74), (88, 18),
                           (66, 16), (48, 22), (48, 78)])
    # text lines on the left page
    for y in (32, 44, 56):
        _line(d, color, w, s, [(18, y), (38, y)])
    # magnifying glass over the right page
    cx, cy, r = 66, 46, 13
    d.ellipse(((cx - r) * s, (cy - r) * s, (cx + r) * s, (cy + r) * s),
              outline=color, width=w)
    _line(d, color, w, s, [(75, 56), (88, 70)])
    return img.resize((SIZE, SIZE), Image.LANCZOS)


def main():
    for name, hex_color in palette.ICON_COLORS.items():
        path = os.path.join(BUTTON, name)
        draw(_rgba(hex_color)).save(path)
        print("wrote", os.path.normpath(path))


if __name__ == "__main__":
    main()
