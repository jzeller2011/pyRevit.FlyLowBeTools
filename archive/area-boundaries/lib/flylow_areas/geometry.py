# -*- coding: utf-8 -*-
"""Plan geometry for Area Boundaries. Pure Python (IronPython 2.7 and
CPython 3), so the corner logic is tested without Revit.

Everything is 2D, in Revit's internal units (feet). A segment is a line or
a circular arc, walked from p0 to p1:

    Seg.line((x0, y0), (x1, y1))
    Seg.arc((x0, y0), (x1, y1), centre, ccw)   # ccw: walks counter-
                                               # clockwise round centre

The main entry point is offset_loop(): it pushes each edge of a closed
room boundary outward by its own distance and then re-intersects every
pair of neighbours, so corners still close when the offsets differ (one
wall at its exterior face, the next at its centreline). Where two
neighbours run parallel at different offsets, it adds a short jog line.
"""
import math

TOL = 1e-6           # coincident points, parallel tests (feet)
JOIN_TOL = 1.0 / 384  # 1/32 inch: endpoints this close count as one


class Seg(object):
    __slots__ = ("kind", "p0", "p1", "c", "ccw", "tag")

    def __init__(self, kind, p0, p1, c=None, ccw=True, tag=None):
        self.kind = kind
        self.p0 = (float(p0[0]), float(p0[1]))
        self.p1 = (float(p1[0]), float(p1[1]))
        self.c = None if c is None else (float(c[0]), float(c[1]))
        self.ccw = bool(ccw)
        self.tag = tag

    @classmethod
    def line(cls, p0, p1, tag=None):
        return cls("line", p0, p1, tag=tag)

    @classmethod
    def arc(cls, p0, p1, c, ccw, tag=None):
        return cls("arc", p0, p1, c, ccw, tag)

    @property
    def r(self):
        return dist(self.c, self.p0) if self.kind == "arc" else None

    def reversed(self):
        return Seg(self.kind, self.p1, self.p0, self.c, not self.ccw,
                   self.tag)

    def with_ends(self, p0, p1):
        return Seg(self.kind, p0, p1, self.c, self.ccw, self.tag)

    def length(self):
        if self.kind == "line":
            return dist(self.p0, self.p1)
        return self.r * sweep(self)

    def __repr__(self):
        if self.kind == "line":
            return "Seg.line(%r, %r)" % (self.p0, self.p1)
        return "Seg.arc(%r, %r, %r, %r)" % (self.p0, self.p1, self.c,
                                            self.ccw)


# ----- small vector helpers ---------------------------------------------------

def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def mul(a, k):
    return (a[0] * k, a[1] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def unit(v):
    n = math.hypot(v[0], v[1])
    if n < TOL:
        return (0.0, 0.0)
    return (v[0] / n, v[1] / n)


def _angle(c, p):
    return math.atan2(p[1] - c[1], p[0] - c[0])


def sweep(seg):
    """Angle an arc turns through from p0 to p1, in (0, 2*pi]."""
    a0 = _angle(seg.c, seg.p0)
    a1 = _angle(seg.c, seg.p1)
    s = (a1 - a0) if seg.ccw else (a0 - a1)
    s %= 2 * math.pi
    return s if s > TOL else 2 * math.pi


def point_at(seg, t):
    """Point a fraction t (0..1) of the way along the segment."""
    if seg.kind == "line":
        return add(seg.p0, mul(sub(seg.p1, seg.p0), t))
    a = _angle(seg.c, seg.p0) + (1 if seg.ccw else -1) * sweep(seg) * t
    r = seg.r
    return (seg.c[0] + r * math.cos(a), seg.c[1] + r * math.sin(a))


def tangent(seg, p):
    """Unit direction of travel at point p (on the segment)."""
    if seg.kind == "line":
        return unit(sub(seg.p1, seg.p0))
    rad = unit(sub(p, seg.c))
    t = (-rad[1], rad[0])
    return t if seg.ccw else mul(t, -1)


# ----- loops ------------------------------------------------------------------

def sample(loop, per_arc=8):
    """The loop as a polygon (list of points); arcs split into chords."""
    pts = []
    for seg in loop:
        if seg.kind == "line":
            pts.append(seg.p0)
        else:
            for i in range(per_arc):
                pts.append(point_at(seg, float(i) / per_arc))
    return pts


def polygon_area(pts):
    """Signed area: positive when the points run counter-clockwise."""
    total = 0.0
    n = len(pts)
    for i in range(n):
        total += cross(pts[i], pts[(i + 1) % n])
    return total / 2.0


def loop_area(loop):
    return polygon_area(sample(loop))


def point_in_polygon(p, pts):
    """Ray-casting test. Points on an edge may go either way."""
    inside = False
    n = len(pts)
    x, y = p
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        if (y0 > y) != (y1 > y):
            xc = x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            if xc > x:
                inside = not inside
    return inside


def orient(segs):
    """Order-preserving fix-up: flip any segment whose ends run against the
    loop, so each one starts where the previous one ends. Returns a new
    list. Revit's boundary segments normally already chain; this guards
    against the odd reversed curve."""
    out = [s for s in segs]
    n = len(out)
    if n < 2:
        return out
    # Fix the first one against its successor.
    a, b = out[0], out[1]
    if (min(dist(a.p0, b.p0), dist(a.p0, b.p1)) + TOL
            < min(dist(a.p1, b.p0), dist(a.p1, b.p1))):
        out[0] = a.reversed()
    for i in range(1, n):
        prev = out[i - 1]
        cur = out[i]
        if dist(cur.p1, prev.p1) + TOL < dist(cur.p0, prev.p1):
            out[i] = cur.reversed()
    return out


def outer_loop(loops):
    """The loop that encloses the most area (a room's outside edge)."""
    best, best_area = None, -1.0
    for loop in loops:
        if not loop:
            continue
        a = abs(loop_area(loop))
        if a > best_area:
            best, best_area = loop, a
    return best


# ----- offsetting -------------------------------------------------------------

def offset_seg(seg, d, ccw_loop):
    """The segment pushed d outward (away from the loop's inside).

    Returns None when an arc would shrink to nothing."""
    if abs(d) < TOL:
        return seg.with_ends(seg.p0, seg.p1)
    side = -1.0 if ccw_loop else 1.0     # inside is on the left of a ccw loop

    def normal(p):
        t = tangent(seg, p)
        # left normal is (-ty, tx); outward = right normal for ccw loops
        return mul((-t[1], t[0]), side)

    if seg.kind == "line":
        n = normal(seg.p0)
        return seg.with_ends(add(seg.p0, mul(n, d)), add(seg.p1, mul(n, d)))
    r = seg.r
    away = dot(normal(seg.p0), unit(sub(seg.p0, seg.c))) > 0
    r2 = r + d if away else r - d
    if r2 <= JOIN_TOL:
        return None
    k = r2 / r
    p0 = add(seg.c, mul(sub(seg.p0, seg.c), k))
    p1 = add(seg.c, mul(sub(seg.p1, seg.c), k))
    return seg.with_ends(p0, p1)


def _line_line(a, b):
    da = sub(a.p1, a.p0)
    db = sub(b.p1, b.p0)
    den = cross(da, db)
    if abs(den) < TOL * max(1.0, math.hypot(*da) * math.hypot(*db)):
        return []
    t = cross(sub(b.p0, a.p0), db) / den
    return [add(a.p0, mul(da, t))]


def _line_circle(line, c, r):
    d = unit(sub(line.p1, line.p0))
    f = sub(line.p0, c)
    bq = dot(f, d)
    cq = dot(f, f) - r * r
    disc = bq * bq - cq
    if disc < -TOL:
        return []
    disc = math.sqrt(max(disc, 0.0))
    return [add(line.p0, mul(d, -bq - disc)), add(line.p0, mul(d, -bq + disc))]


def _circle_circle(c0, r0, c1, r1):
    d = dist(c0, c1)
    if d < TOL or d > r0 + r1 + TOL or d < abs(r0 - r1) - TOL:
        return []
    a = (r0 * r0 - r1 * r1 + d * d) / (2 * d)
    h = math.sqrt(max(r0 * r0 - a * a, 0.0))
    m = add(c0, mul(sub(c1, c0), a / d))
    off = mul((-(c1[1] - c0[1]) / d, (c1[0] - c0[0]) / d), h)
    return [add(m, off), sub(m, off)]


def intersect(a, b, hint):
    """Where the carriers of a and b (infinite line, full circle) cross,
    picking the crossing nearest hint. None when they don't cross."""
    if a.kind == "line" and b.kind == "line":
        pts = _line_line(a, b)
    elif a.kind == "line":
        pts = _line_circle(a, b.c, b.r)
    elif b.kind == "line":
        pts = _line_circle(b, a.c, a.r)
    else:
        pts = _circle_circle(a.c, a.r, b.c, b.r)
    if not pts:
        return None
    return min(pts, key=lambda p: dist(p, hint))


def _flipped(orig, new):
    """True when re-trimming turned a segment inside out or to nothing."""
    if new.length() < JOIN_TOL:
        return True
    if orig.kind == "line":
        return dot(sub(orig.p1, orig.p0), sub(new.p1, new.p0)) <= 0
    # An arc that now runs the long way round has flipped.
    return sweep(new) > sweep(orig) + math.pi - 1e-3


def offset_loop(segs, offsets, min_length=JOIN_TOL):
    """Offset a closed loop edge by edge and close the corners again.

    segs: Seg list that chains p1 -> next p0 and closes.
    offsets: outward distance per segment (0 keeps it where it is).
    min_length: Revit's short-curve tolerance; shorter pieces are dropped.

    Returns a new closed list of Segs. Each keeps its source tag; jog lines
    added between parallel neighbours carry tag None.
    """
    if len(segs) != len(offsets):
        raise ValueError("one offset per segment")
    ccw = loop_area(segs) > 0
    items = []      # (original, offset carrier, distance)
    for seg, d in zip(segs, offsets):
        moved = offset_seg(seg, d, ccw)
        if moved is not None:
            items.append((seg, moved, d))
    for _ in range(len(segs) + 1):
        if len(items) < 2:
            return [i[1] for i in items]
        joints = [_joint(items[k], items[(k + 1) % len(items)])
                  for k in range(len(items))]
        out, bad = [], []
        for k, (orig, carrier, _) in enumerate(items):
            start = joints[k - 1][1]
            end = joints[k][0]
            new = carrier.with_ends(start, end)
            out.append(new)
            if _flipped(orig, new) or new.length() < min_length:
                bad.append(k)
        if not bad:
            return _with_jogs(out, joints, min_length)
        # Drop the worst offender and close the gap around it.
        drop = min(bad, key=lambda k: out[k].length())
        items.pop(drop)
    return [i[1] for i in items]


def _joint(this, nxt):
    """(end of this, start of next) after re-intersecting the pair."""
    _, a, da = this
    _, b, db = nxt
    hint = mul(add(a.p1, b.p0), 0.5)
    if dist(a.p1, b.p0) < JOIN_TOL and abs(da - db) < JOIN_TOL:
        return (hint, hint)
    x = intersect(a, b, hint)
    limit = 10.0 * max(abs(da), abs(db)) + 1.0
    if x is None or dist(x, hint) > limit:
        # Parallel (or nearly): keep both offset ends and jog between them.
        if dist(a.p1, b.p0) < JOIN_TOL:
            return (hint, hint)
        return (a.p1, b.p0)
    return (x, x)


def _with_jogs(out, joints, min_length):
    result = []
    for k, seg in enumerate(out):
        result.append(seg)
        end, start = joints[k]
        if dist(end, start) >= max(min_length, JOIN_TOL):
            result.append(Seg.line(end, start))
    return result


# ----- de-duplication against lines already drawn -------------------------------

def _on_carrier(p, seg, tol):
    if seg.kind == "line":
        d = unit(sub(seg.p1, seg.p0))
        return abs(cross(d, sub(p, seg.p0))) <= tol
    return abs(dist(p, seg.c) - seg.r) <= tol


def _arc_covers(arc, p, tol):
    """True when point p (on arc's circle) lies within the arc's span."""
    if dist(p, arc.p0) <= tol or dist(p, arc.p1) <= tol:
        return True
    probe = Seg.arc(arc.p0, p, arc.c, arc.ccw)
    return sweep(probe) <= sweep(arc) + TOL


def uncovered(new, existing, tol=JOIN_TOL, min_length=JOIN_TOL):
    """Pieces of `new` not already drawn by any segment in `existing`.

    Lines: collinear overlaps are cut out, so only the missing stretches
    come back (none when it's fully covered). Arcs: dropped when one
    existing arc on the same circle covers it, else kept whole.
    """
    if new.kind == "arc":
        for e in existing:
            if (e.kind == "arc" and dist(e.c, new.c) <= tol
                    and abs(e.r - new.r) <= tol
                    and all(_arc_covers(e, p, tol)
                            for p in (new.p0, point_at(new, 0.5), new.p1))):
                return []
        return [new]
    length = new.length()
    if length < min_length:
        return []
    d = unit(sub(new.p1, new.p0))
    spans = []
    for e in existing:
        if e.kind != "line":
            continue
        if abs(cross(d, unit(sub(e.p1, e.p0)))) > 1e-4:
            continue
        if not (_on_carrier(e.p0, new, tol) and _on_carrier(e.p1, new, tol)):
            continue
        t0 = dot(sub(e.p0, new.p0), d)
        t1 = dot(sub(e.p1, new.p0), d)
        lo, hi = max(min(t0, t1), 0.0), min(max(t0, t1), length)
        if hi - lo > tol:
            spans.append((lo, hi))
    if not spans:
        return [new]
    spans.sort()
    pieces, cursor = [], 0.0
    for lo, hi in spans:
        if lo - cursor >= min_length:
            pieces.append((cursor, lo))
        cursor = max(cursor, hi)
    if length - cursor >= min_length:
        pieces.append((cursor, length))
    return [Seg.line(add(new.p0, mul(d, a)), add(new.p0, mul(d, b)),
                     new.tag) for a, b in pieces]


# ----- snapping onto lines already drawn -----------------------------------------

def _snap_point(p, existing, tol):
    """p moved onto the nearest existing line end or line within tol."""
    best, best_d = None, tol
    for e in existing:
        for q in (e.p0, e.p1):
            d = dist(p, q)
            if d <= best_d:
                best, best_d = q, d
    if best is not None:
        return best
    for e in existing:
        if e.kind != "line":
            continue
        v = sub(e.p1, e.p0)
        length = math.hypot(v[0], v[1])
        if length < TOL:
            continue
        d = unit(v)
        t = dot(sub(p, e.p0), d)
        if -tol <= t <= length + tol:
            q = add(e.p0, mul(d, max(0.0, min(length, t))))
            gap = dist(p, q)
            if gap <= best_d:
                best, best_d = q, gap
    return best if best is not None else p


def snap_ends(pieces, existing, tol=JOIN_TOL * 4):
    """New line pieces with each end pulled exactly onto a line that is
    already drawn, when it lands within tol of one. Revit only closes an
    area where lines really touch, so a T-junction that misses an existing
    boundary by a hair would leave the area open. Arcs pass through."""
    out = []
    for seg in pieces:
        if seg.kind != "line" or not existing:
            out.append(seg)
            continue
        p0 = _snap_point(seg.p0, existing, tol)
        p1 = _snap_point(seg.p1, existing, tol)
        if dist(p0, p1) > TOL:
            out.append(seg.with_ends(p0, p1))
    return out
