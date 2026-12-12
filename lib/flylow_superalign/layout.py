# -*- coding: utf-8 -*-
"""Where each box goes: align and distribute maths. Pure Python.

Every element is reduced to a Box in the view's own 2D frame: u runs to
the right of the screen, v runs up. revit.py does the measuring and the
moving; this module only works out how far each box moves, so it can be
tested without Revit.

Rules (Illustrator-style, see docs/super-align.md):
- Pinned boxes ("fixed") never move.
- Align to the selection: with nothing pinned, Left goes to the leftmost
  left edge, Right to the rightmost right edge, Top to the highest top,
  Bottom to the lowest bottom, Center and Middle to the centre of the
  whole selection's box. With something pinned, everything lines up with
  the pinned item instead (pinned_target says which, when there are
  several).
- Align to a key object: everything lines up with the key's edge; the key
  stays put.
- Align to a line: everything lines up with a given coordinate.
- Distribute: the two outer boxes and any pinned box stay put; the boxes
  between each pair of those are spaced so the gaps in that run are equal.
"""

EDGES = ("left", "center", "right", "top", "middle", "bottom")
AXES = ("x", "y")
TOLERANCE = 1e-6      # feet; smaller moves are treated as already lined up


class LayoutError(Exception):
    """Raised when the selection can't be laid out as asked; the message
    is shown to the user as it is."""


class Box(object):
    """An element's extents in the view: left, right, bottom, top."""

    __slots__ = ("key", "left", "right", "bottom", "top")

    def __init__(self, key, left, right, bottom, top):
        self.key = key
        self.left = float(min(left, right))
        self.right = float(max(left, right))
        self.bottom = float(min(bottom, top))
        self.top = float(max(bottom, top))

    @property
    def center(self):
        return (self.left + self.right) / 2.0

    @property
    def middle(self):
        return (self.bottom + self.top) / 2.0

    @property
    def width(self):
        return self.right - self.left

    @property
    def height(self):
        return self.top - self.bottom

    def __repr__(self):
        return "Box(%r, %g, %g, %g, %g)" % (
            self.key, self.left, self.right, self.bottom, self.top)


def axis_of(edge):
    """'x' for Left, Center and Right; 'y' for Top, Middle and Bottom."""
    if edge in ("left", "center", "right"):
        return "x"
    if edge in ("top", "middle", "bottom"):
        return "y"
    raise ValueError("unknown edge: %r" % (edge,))


def edge_value(box, edge):
    return getattr(box, edge)


def from_points(key, points):
    """Box around (u, v) points, or None when there are none."""
    us = [p[0] for p in points]
    vs = [p[1] for p in points]
    if not us:
        return None
    return Box(key, min(us), max(us), min(vs), max(vs))


def union(boxes):
    """One box around every box (key None)."""
    boxes = list(boxes)
    if not boxes:
        return None
    return Box(None, min(b.left for b in boxes), max(b.right for b in boxes),
               min(b.bottom for b in boxes), max(b.top for b in boxes))


def selection_target(boxes, edge):
    """Where the selection lines up for this edge."""
    return edge_value(union(boxes), edge)


def pinned_target(pinned, everything, edge):
    """The coordinate to line up with when `pinned` boxes can't move.

    Several pinned (Aaron, 2026-12-11): the first one the others reach
    moving that way, so Align left uses the pinned item furthest right.
    Center and Middle use the pinned item nearest the selection's centre.
    """
    pinned = list(pinned)
    if edge in ("center", "middle"):
        mid = selection_target(everything, edge)
        best = min(pinned, key=lambda b: (abs(edge_value(b, edge) - mid),
                                          str(b.key)))
        return edge_value(best, edge)
    values = [edge_value(b, edge) for b in pinned]
    # Moving left or down, the first pin reached has the largest value.
    if edge in ("left", "bottom"):
        return max(values)
    return min(values)


def _move(box, axis, delta):
    if axis == "x":
        return (box.key, delta, 0.0)
    return (box.key, 0.0, delta)


def align_moves(boxes, edge, target=None, key=None, fixed=()):
    """[(key, du, dv)] that line every box up on `edge`.

    target: a coordinate to line up with (a picked line). key: the key
    object's key; everything lines up with that box's edge and it stays
    put. fixed: keys of pinned boxes, which never move; with neither
    target nor key they set the line (pinned_target). Otherwise the
    selection's own extreme (or centre). Boxes already in place are left
    out.
    """
    boxes = list(boxes)
    fixed = set(fixed)
    axis = axis_of(edge)
    if key is not None:
        keyed = [b for b in boxes if b.key == key]
        if not keyed:
            raise LayoutError(u"The key object isn't in the selection.")
        target = edge_value(keyed[0], edge)
        fixed.add(key)
    elif target is None:
        if not boxes:
            return []
        pinned = [b for b in boxes if b.key in fixed]
        if pinned:
            target = pinned_target(pinned, boxes, edge)
        else:
            target = selection_target(boxes, edge)
    moves = []
    for box in boxes:
        if box.key in fixed:
            continue
        delta = target - edge_value(box, edge)
        if abs(delta) > TOLERANCE:
            moves.append(_move(box, axis, delta))
    return moves


def _ordered(boxes, axis):
    """Left to right, or top to bottom, by centre (key breaks ties so the
    order is stable)."""
    if axis == "x":
        return sorted(boxes, key=lambda b: (b.center, b.left, str(b.key)))
    return sorted(boxes, key=lambda b: (-b.middle, -b.top, str(b.key)))


def _near(box, axis):
    """The edge a run starts from: left, or top."""
    return box.left if axis == "x" else box.top


def _size(box, axis):
    return box.width if axis == "x" else box.height


def _place(box, axis, near):
    """Move so the box's near edge (left, or top) lands on `near`."""
    if axis == "x":
        return near - box.left
    return near - box.top


def distribute_moves(boxes, axis, fixed=()):
    """[(key, du, dv)] that space the boxes along `axis` ('x' or 'y'),
    left to right or top to bottom, with equal gaps (needs 3 or more).

    The outer two boxes and every box in `fixed` (pinned) stay put; the
    boxes between each pair of those are spaced so the gaps in that run
    are equal.
    """
    if axis not in AXES:
        raise ValueError("unknown axis: %r" % (axis,))
    order = _ordered(list(boxes), axis)
    if len(order) < 3:
        raise LayoutError(u"Select three or more elements to space them.")
    fixed = set(fixed)
    sign = 1.0 if axis == "x" else -1.0    # top to bottom runs down
    anchors = [i for i, b in enumerate(order)
               if i in (0, len(order) - 1) or b.key in fixed]
    moves = []
    for start, end in zip(anchors, anchors[1:]):
        if end - start < 2:
            continue
        first, last = order[start], order[end]
        far = last.right if axis == "x" else last.bottom
        run = order[start:end + 1]
        span = abs(far - _near(first, axis))
        sizes = sum(_size(b, axis) for b in run)
        step = (span - sizes) / float(len(run) - 1)
        near = _near(first, axis) + sign * (_size(first, axis) + step)
        for box in order[start + 1:end]:
            delta = _place(box, axis, near)
            if abs(delta) > TOLERANCE:
                moves.append(_move(box, axis, delta))
            near += sign * (_size(box, axis) + step)
    return moves
