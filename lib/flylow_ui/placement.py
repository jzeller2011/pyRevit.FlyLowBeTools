# -*- coding: utf-8 -*-
"""Where a window reopens: its last position and size, if that still fits
on a connected monitor, else centred. Pure Python (2/3), so it is tested
outside Revit; flylow_ui.window_place applies it to a WPF window.

A saved placement is text, "left,top,width,height[,max]" in WPF units
(device-independent pixels). The 4-number form is what Valet Lite saved
before v2.5.0, so old settings still load.

Screens are work areas (the monitor minus the taskbar) as
(left, top, width, height) in the same units.
"""

# How much of the title bar must land on one monitor for the saved spot to
# count: enough to see the window and drag it.
GRIP_WIDTH = 120
GRIP_HEIGHT = 30
GRIP_MIN_HEIGHT = 10  # of the title bar strip that must be on screen


def parse(text):
    """(left, top, width, height, maximized) from saved text, or None."""
    parts = [p.strip() for p in (text or u"").split(u",")]
    if len(parts) not in (4, 5):
        return None
    try:
        left, top, width, height = [float(p) for p in parts[:4]]
    except ValueError:
        return None
    if width <= 0 or height <= 0:
        return None
    maximized = len(parts) == 5 and parts[4].lower() == u"max"
    return left, top, width, height, maximized


def format_placement(left, top, width, height, maximized=False):
    """Text to save for a window's normal (restored) bounds."""
    text = u"{0},{1},{2},{3}".format(int(round(left)), int(round(top)),
                                     int(round(width)), int(round(height)))
    return text + (u",max" if maximized else u"")


def _overlap(a, b):
    """Overlap (width, height) of two (left, top, width, height) rects."""
    w = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    h = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0, w), max(0, h)


def screen_for(left, top, width, screens):
    """The screen the window's title bar sits on, or None when not enough
    of it lands on any one monitor (it was on a monitor that's gone)."""
    grip = (left, top, width, GRIP_HEIGHT)
    best, best_area = None, 0
    for screen in screens:
        w, h = _overlap(grip, screen)
        if (w >= min(GRIP_WIDTH, width) and h >= GRIP_MIN_HEIGHT
                and w * h > best_area):
            best, best_area = screen, w * h
    return best


def place(saved, screens, min_size=(0, 0)):
    """Where to open: (left, top, width, height, maximized), or None to
    open centred.

    The saved spot is kept when its title bar is on a connected monitor.
    A window bigger than that monitor shrinks to fit, and one hanging off
    an edge moves back inside, so it never opens out of reach.
    """
    if saved is None or not screens:
        return None
    left, top, width, height, maximized = saved
    if width < min_size[0] or height < min_size[1]:
        return None
    screen = screen_for(left, top, width, screens)
    if screen is None:
        return None
    s_left, s_top, s_width, s_height = screen
    width = min(width, s_width)
    height = min(height, s_height)
    left = min(max(left, s_left), s_left + s_width - width)
    top = min(max(top, s_top), s_top + s_height - height)
    return left, top, width, height, maximized
