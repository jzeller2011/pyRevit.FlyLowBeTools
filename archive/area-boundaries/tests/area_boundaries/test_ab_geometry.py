# -*- coding: utf-8 -*-

import pytest

from flylow_areas import geometry as G
from flylow_areas.geometry import Seg


def rect(x0, y0, x1, y1, ccw=True):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if not ccw:
        pts.reverse()
    return [Seg.line(pts[i], pts[(i + 1) % 4]) for i in range(4)]


def corners(loop):
    return [tuple(round(v, 6) for v in s.p0) for s in loop]


def assert_closed(loop):
    for i, s in enumerate(loop):
        nxt = loop[(i + 1) % len(loop)]
        assert G.dist(s.p1, nxt.p0) < 1e-6


def test_uniform_offset_grows_rectangle():
    out = G.offset_loop(rect(0, 0, 10, 8), [1, 1, 1, 1])
    assert_closed(out)
    assert corners(out) == [(-1, -1), (11, -1), (11, 9), (-1, 9)]


def test_clockwise_loop_still_offsets_outward():
    out = G.offset_loop(rect(0, 0, 10, 8, ccw=False), [1, 1, 1, 1])
    assert_closed(out)
    assert abs(abs(G.loop_area(out)) - 12 * 10) < 1e-6


def test_mixed_offsets_reintersect_corners():
    # bottom: exterior face (1.0), right: centreline (0.25), others 0
    out = G.offset_loop(rect(0, 0, 10, 8), [1.0, 0.25, 0, 0])
    assert_closed(out)
    assert corners(out) == [(0, -1), (10.25, -1), (10.25, 8), (0, 8)]


def test_collinear_edges_with_different_offsets_get_a_jog():
    # bottom edge split in two: left half exterior (1), right half 0
    loop = [Seg.line((0, 0), (5, 0)), Seg.line((5, 0), (10, 0)),
            Seg.line((10, 0), (10, 8)), Seg.line((10, 8), (0, 8)),
            Seg.line((0, 8), (0, 0))]
    out = G.offset_loop(loop, [1, 0, 0, 0, 0])
    assert_closed(out)
    jogs = [s for s in out if s.tag is None and G.dist(s.p0, (5, -1)) < 1e-6]
    assert len(jogs) == 1 and G.dist(jogs[0].p1, (5, 0)) < 1e-6


def test_short_edge_overtaken_by_offsets_is_dropped():
    # A 0.2 ft notch edge between two edges pushed out 1 ft
    loop = [Seg.line((0, 0), (4, 0)), Seg.line((4, 0), (4, 0.2)),
            Seg.line((4, 0.2), (10, 0.2)), Seg.line((10, 0.2), (10, 8)),
            Seg.line((10, 8), (0, 8)), Seg.line((0, 8), (0, 0))]
    out = G.offset_loop(loop, [1, 1, 1, 0, 0, 0])
    assert_closed(out)
    for s in out:
        assert s.length() > 1e-3


def test_arc_offset_changes_radius_and_meets_lines():
    # Half-disc: straight bottom, arc over the top (ccw loop)
    loop = [Seg.line((-5, 0), (5, 0)),
            Seg.arc((5, 0), (-5, 0), (0, 0), True)]
    out = G.offset_loop(loop, [0, 1])
    assert_closed(out)
    arc = [s for s in out if s.kind == "arc"][0]
    assert abs(arc.r - 6) < 1e-6
    assert G.dist(arc.p0, (6, 0)) < 1e-6 and G.dist(arc.p1, (-6, 0)) < 1e-6


def test_orient_flips_reversed_segment():
    loop = rect(0, 0, 4, 4)
    loop[2] = loop[2].reversed()
    fixed = G.orient(loop)
    assert_closed(fixed)


def test_outer_loop_picks_largest():
    small = rect(1, 1, 2, 2, ccw=False)
    big = rect(0, 0, 10, 10)
    assert G.outer_loop([small, big]) is big


def test_uncovered_cuts_out_overlap():
    new = Seg.line((0, 0), (10, 0))
    existing = [Seg.line((2, 0), (5, 0)), Seg.line((8, 0), (12, 0))]
    pieces = G.uncovered(new, existing)
    ends = [(round(p.p0[0], 6), round(p.p1[0], 6)) for p in pieces]
    assert ends == [(0, 2), (5, 8)]


def test_uncovered_fully_covered_and_reversed():
    new = Seg.line((0, 0), (10, 0))
    assert G.uncovered(new, [Seg.line((10, 0), (0, 0))]) == []


def test_uncovered_ignores_parallel_offset_line():
    new = Seg.line((0, 0), (10, 0))
    assert len(G.uncovered(new, [Seg.line((0, 0.5), (10, 0.5))])) == 1


def test_uncovered_arc():
    arc = Seg.arc((5, 0), (-5, 0), (0, 0), True)
    same = Seg.arc((-5, 0), (5, 0), (0, 0), False)
    assert G.uncovered(arc, [same]) == []
    part = Seg.arc((5, 0), (0, 5), (0, 0), True)
    assert G.uncovered(arc, [part]) == [arc]


def test_point_in_polygon():
    poly = [(0, 0), (4, 0), (4, 4), (0, 4)]
    assert G.point_in_polygon((2, 2), poly)
    assert not G.point_in_polygon((5, 2), poly)


def test_point_at_arc_midpoint():
    arc = Seg.arc((1, 0), (-1, 0), (0, 0), True)
    mid = G.point_at(arc, 0.5)
    assert G.dist(mid, (0, 1)) < 1e-9
    cw = Seg.arc((1, 0), (-1, 0), (0, 0), False)
    assert G.dist(G.point_at(cw, 0.5), (0, -1)) < 1e-9


def test_offsets_must_match():
    with pytest.raises(ValueError):
        G.offset_loop(rect(0, 0, 1, 1), [0])


def test_snap_ends_onto_existing_line_and_end():
    existing = [Seg.line((0, 0), (10, 0.002))]   # drawn a hair off
    pieces = [Seg.line((5, 5), (5, 0)), Seg.line((0.003, 5), (0.003, 0))]
    out = G.snap_ends(pieces, existing)
    # T onto the line: lands exactly on it
    p = out[0].p1
    assert abs(G.cross(G.unit(G.sub(existing[0].p1, existing[0].p0)),
                       G.sub(p, existing[0].p0))) < 1e-12
    # Near an end: takes the end itself
    assert out[1].p1 == (0.0, 0.0)
    # Far ends stay put
    assert out[0].p0 == (5.0, 5.0)


def test_snap_ends_leaves_clear_gaps_alone():
    existing = [Seg.line((0, 0), (10, 0))]
    out = G.snap_ends([Seg.line((5, 5), (5, 1))], existing)
    assert out[0].p1 == (5.0, 1.0)
