"""Generate the Area Boundaries ribbon icons. Monochrome magenta line art
(docs/ui-standards.md).

    pulldown     a floor plan outline split into two areas by a wall
    Place Areas  the outline with a pointer clicking inside it
    Place All    the outline split into four areas

Run with CPython 3 and Pillow (off firm machines):
    python3 dev/make_area_boundaries_icons.py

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
PULLDOWN = os.path.join(HERE, "..", "FlyLowBeTools.tab", "Areas.panel",
                        "Area Boundaries.pulldown")


def _rgba(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (255,)


def _outline(d, color, w, s, box):
    x0, y0, x1, y1 = [v * s for v in box]
    h = w // 2      # centre the stroke on the box edge, like line()
    d.rectangle((x0 - h, y0 - h, x1 + h, y1 + h), outline=color, width=w)


def _dashes(d, color, w, s, p0, p1, dash=7, gap=6):
    """Dashed line: an area boundary drawn along a wall."""
    (x0, y0), (x1, y1) = p0, p1
    length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    pos = 0.0
    while pos < length:
        end = min(pos + dash, length)
        a = (x0 + (x1 - x0) * pos / length, y0 + (y1 - y0) * pos / length)
        b = (x0 + (x1 - x0) * end / length, y0 + (y1 - y0) * end / length)
        d.line([(a[0] * s, a[1] * s), (b[0] * s, b[1] * s)], fill=color,
               width=w)
        pos += dash + gap


def draw(kind, color):
    s = SCALE
    img = Image.new("RGBA", (SIZE * s, SIZE * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    w = STROKE * s
    _outline(d, color, w, s, (8, 12, 88, 84))
    if kind == "pulldown":
        _dashes(d, color, w, s, (48, 12), (48, 84))
    elif kind == "all":
        _dashes(d, color, w, s, (48, 12), (48, 84))
        _dashes(d, color, w, s, (8, 48), (88, 48))
    else:  # click: pointer arrow inside the outline
        tip = (34, 30)
        pts = [tip, (34, 72), (45, 61), (54, 80), (62, 76), (53, 57),
               (68, 57), tip]
        d.line([(x * s, y * s) for x, y in pts], fill=color, width=w,
               joint="curve")
    return img.resize((SIZE, SIZE), Image.LANCZOS)


def main():
    targets = {
        "pulldown": PULLDOWN,
        "click": os.path.join(PULLDOWN, "Place Areas.pushbutton"),
        "all": os.path.join(PULLDOWN, "Place All.pushbutton"),
    }
    for kind, folder in targets.items():
        for name, hex_color in palette.ICON_COLORS.items():
            path = os.path.join(folder, name)
            draw(kind, _rgba(hex_color)).save(path)
            print("wrote", os.path.normpath(path))


if __name__ == "__main__":
    main()
