"""Generate the Super Align ribbon icons: three bars of different lengths
lined up on one edge line. Monochrome magenta
line art (docs/ui-standards.md).

Run with CPython 3 and Pillow (off firm machines):
    python3 dev/make_super_align_icon.py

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
FOLDER = os.path.join(HERE, "..", "FlyLowBeTools.tab", "Modify.panel",
                      "SuperAlign.pushbutton")
EDGE_X = 12       # the shared left edge line
BARS = ((14, 70), (40, 48), (66, 82))   # (top, right end) of each bar
BAR_H = 16
GAP = 6           # bars start this far right of the edge line


def _rgba(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (255,)


def draw(color):
    s = SCALE
    w = STROKE * s
    img = Image.new("RGBA", (SIZE * s, SIZE * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Edge line, full height.
    d.line([(EDGE_X * s, 6 * s), (EDGE_X * s, 90 * s)], fill=color, width=w)
    # Bars, outlined; the first is filled so the picture reads at 16 px.
    left = EDGE_X + GAP
    for i, (top, right) in enumerate(BARS):
        box = (left * s + w // 2, top * s + w // 2,
               right * s - w // 2, (top + BAR_H) * s - w // 2)
        d.rectangle(box, outline=color, width=w,
                    fill=color if i == 0 else None)
    return img.resize((SIZE, SIZE), Image.LANCZOS)


def main():
    for name, hex_color in palette.ICON_COLORS.items():
        path = os.path.join(FOLDER, name)
        draw(_rgba(hex_color)).save(path)
        print("wrote", os.path.normpath(path))


if __name__ == "__main__":
    main()
