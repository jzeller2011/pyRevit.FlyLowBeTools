"""Generate the Print Set ribbon icon. Monochrome magenta line art
(docs/ui-standards.md): a stack of sheets, the front one with a title
block strip, and an arrow bringing a new print into the stack.

Run with CPython 3 and Pillow (off firm machines):
    python3 dev/make_print_set_icon.py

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
BUTTON = os.path.join(HERE, "..", "FlyLowBeTools.tab", "Sheets.panel",
                      "Print Set.pushbutton")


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
    # a stack of sheets: two edges peeking out behind the front sheet
    _line(d, color, w, s, [(22, 14), (88, 14), (88, 62)])
    _line(d, color, w, s, [(15, 21), (81, 21), (81, 69)])
    # front sheet with its title block strip on the right
    _line(d, color, w, s, [(8, 28), (74, 28), (74, 84), (8, 84), (8, 28)])
    _line(d, color, w, s, [(60, 28), (60, 84)])
    # a new sheet arriving: arrow down into the stack
    _line(d, color, w, s, [(32, 40), (32, 70)])
    _line(d, color, w, s, [(22, 60), (32, 70), (42, 60)])
    return img.resize((SIZE, SIZE), Image.LANCZOS)


def main():
    for name, hex_color in palette.ICON_COLORS.items():
        path = os.path.join(BUTTON, name)
        draw(_rgba(hex_color)).save(path)
        print("wrote", os.path.normpath(path))


if __name__ == "__main__":
    main()
