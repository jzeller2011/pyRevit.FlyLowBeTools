# -*- coding: utf-8 -*-
"""Where the palette opens: the bottom-left corner of Revit's window, at
the size it was last left. Pure Python (WPF units throughout).

Aaron (2026-12-11) wants it small and out of the way in the bottom-left,
so the spot isn't remembered, only the size.
"""


def parse_size(text, min_size=(0, 0)):
    """(width, height) from "w,h", at least min_size; (None, None) when the
    text isn't a size."""
    try:
        w, h = [float(p) for p in (text or u"").split(u",")]
    except (ValueError, TypeError):
        return None, None
    if w <= 0 or h <= 0:
        return None, None
    return max(w, min_size[0]), max(h, min_size[1])


def format_size(width, height):
    return u"{0},{1}".format(int(round(width)), int(round(height)))


def _screen_for(x, y, screens):
    for screen in screens:
        sx, sy, sw, sh = screen
        if sx <= x < sx + sw and sy <= y < sy + sh:
            return screen
    return screens[0] if screens else None


def bottom_left(revit, screens, size, margin):
    """(left, top) for a window of `size` in the bottom-left of `revit`
    (left, top, right, bottom), `margin` (x, y) in from its left and bottom
    edges, kept on the monitor holding that corner. Without Revit's
    rectangle, the first screen's work area stands in."""
    width, height = size
    mx, my = margin
    if revit is None:
        if not screens:
            return mx, my
        sx, sy, sw, sh = screens[0]
        revit = (sx, sy, sx + sw, sy + sh)
    r_left, r_top, r_right, r_bottom = revit
    left = r_left + mx
    top = r_bottom - my - height
    screen = _screen_for(left, r_bottom - 1, screens)
    if screen is not None:
        sx, sy, sw, sh = screen
        left = min(max(left, sx), sx + sw - width)
        top = min(max(top, sy), sy + sh - height)
    return left, top
