# -*- coding: utf-8 -*-
"""Align and distribute maths (flylow_superalign.layout)."""
import pytest

from flylow_superalign import layout as L
from flylow_superalign.layout import Box


def boxes():
    # key, left, right, bottom, top
    return [Box(1, 0, 4, 0, 2), Box(2, 3, 5, 5, 9), Box(3, -2, 1, 10, 11)]


def moved(moves):
    return dict((k, (round(du, 9), round(dv, 9))) for k, du, dv in moves)


def test_box_orders_its_edges():
    b = Box("a", 4, 0, 3, -1)
    assert (b.left, b.right, b.bottom, b.top) == (0, 4, -1, 3)
    assert (b.center, b.middle, b.width, b.height) == (2, 1, 4, 4)


def test_from_points_and_empty():
    b = L.from_points(7, [(1, 2), (-1, 5), (3, 0)])
    assert (b.key, b.left, b.right, b.bottom, b.top) == (7, -1, 3, 0, 5)
    assert L.from_points(7, []) is None


@pytest.mark.parametrize("edge,axis", [
    ("left", "x"), ("center", "x"), ("right", "x"),
    ("top", "y"), ("middle", "y"), ("bottom", "y")])
def test_axis_of(edge, axis):
    assert L.axis_of(edge) == axis


def test_align_left_to_selection():
    assert moved(L.align_moves(boxes(), "left")) == {1: (-2, 0), 2: (-5, 0)}


def test_align_right_to_selection():
    assert moved(L.align_moves(boxes(), "right")) == {1: (1, 0), 3: (4, 0)}


def test_align_top_and_bottom():
    assert moved(L.align_moves(boxes(), "top")) == {1: (0, 9), 2: (0, 2)}
    assert moved(L.align_moves(boxes(), "bottom")) == \
        {2: (0, -5), 3: (0, -10)}


def test_center_uses_the_whole_selection_box():
    # union runs -2..5, so centre 1.5
    assert moved(L.align_moves(boxes(), "center")) == \
        {1: (-0.5, 0), 2: (-2.5, 0), 3: (2, 0)}
    # union runs 0..11, so middle 5.5
    assert moved(L.align_moves(boxes(), "middle")) == \
        {1: (0, 4.5), 2: (0, -1.5), 3: (0, -5)}


def test_key_object_stays_put():
    assert moved(L.align_moves(boxes(), "left", key=2)) == \
        {1: (3, 0), 3: (5, 0)}


def test_missing_key_is_refused():
    with pytest.raises(L.LayoutError):
        L.align_moves(boxes(), "left", key=99)


def test_line_target():
    assert moved(L.align_moves(boxes(), "right", target=10)) == \
        {1: (6, 0), 2: (5, 0), 3: (9, 0)}


def test_already_aligned_moves_nothing():
    assert L.align_moves([Box(1, 0, 1, 0, 1), Box(2, 0, 3, 5, 6)],
                         "left") == []


def test_distribute_equal_gaps_horizontally():
    row = [Box("a", 0, 2, 0, 1), Box("b", 3, 4, 0, 1), Box("c", 10, 12, 0, 1)]
    # span 12, widths 5, so gaps of 3.5: b's left goes to 5.5
    assert moved(L.distribute_moves(row, "x")) == {"b": (2.5, 0)}


def test_distribute_equal_gaps_vertically_top_down():
    col = [Box("a", 0, 1, 10, 12), Box("b", 0, 1, 7, 8), Box("c", 0, 1, 0, 2)]
    # span 12, heights 5, gaps 3.5: b's top goes to 10 - 3.5 = 6.5
    assert moved(L.distribute_moves(col, "y")) == {"b": (0, -1.5)}


def test_distribute_order_is_by_centre_not_selection_order():
    row = [Box("c", 10, 12, 0, 1), Box("a", 0, 2, 0, 1), Box("b", 3, 4, 0, 1)]
    assert moved(L.distribute_moves(row, "x")) == {"b": (2.5, 0)}


def test_distribute_needs_three():
    with pytest.raises(L.LayoutError):
        L.distribute_moves([Box(1, 0, 1, 0, 1), Box(2, 5, 6, 0, 1)], "x")


def test_pinned_one_sets_the_line():
    # 2 is pinned: everything lines up with its left edge, it stays put
    assert moved(L.align_moves(boxes(), "left", fixed={2})) == \
        {1: (3, 0), 3: (5, 0)}


def test_several_pinned_first_reached():
    row = [Box("a", 0, 1, 0, 1), Box("p", 4, 5, 2, 3), Box("q", 8, 9, 4, 6),
           Box("b", 12, 13, 7, 8)]
    # Align left: moving left, q (left 8) is reached first
    assert moved(L.align_moves(row, "left", fixed={"p", "q"})) == \
        {"a": (8, 0), "b": (-4, 0)}
    # Align right: moving right, p (right 5) is reached first
    assert moved(L.align_moves(row, "right", fixed={"p", "q"})) == \
        {"a": (4, 0), "b": (-8, 0)}
    # Align top: moving up, p (top 3) is reached first
    assert moved(L.align_moves(row, "top", fixed={"p", "q"})) == \
        {"a": (0, 2), "b": (0, -5)}
    # Align bottom: moving down, q (bottom 4) is reached first
    assert moved(L.align_moves(row, "bottom", fixed={"p", "q"})) == \
        {"a": (0, 4), "b": (0, -3)}


def test_several_pinned_center_uses_nearest_to_selection_centre():
    row = [Box("a", 0, 2, 0, 1), Box("p", 3, 5, 0, 1), Box("q", 9, 11, 0, 1),
           Box("b", 12, 14, 0, 1)]
    # selection centre 7: p (centre 4) is 3 away, q (centre 10) is 3 away;
    # tie broken by key, so p
    got = moved(L.align_moves(row, "center", fixed={"p", "q"}))
    assert got == {"a": (3, 0), "b": (-9, 0)}


def test_key_and_line_ignore_pins_for_the_line_but_keep_them_still():
    assert moved(L.align_moves(boxes(), "left", key=2, fixed={3})) == \
        {1: (3, 0)}
    assert moved(L.align_moves(boxes(), "right", target=10, fixed={1})) == \
        {2: (5, 0), 3: (9, 0)}


def test_distribute_pinned_splits_the_run():
    row = [Box("a", 0, 1, 0, 1), Box("b", 2, 3, 0, 1), Box("p", 5, 6, 0, 1),
           Box("c", 6.5, 7.5, 0, 1), Box("d", 9, 10, 0, 1),
           Box("e", 11, 12, 0, 1)]
    # a..p: one box between, 5 - 1 - 1 - 1 = 3 spare, gaps 1.5: b at 2.5
    # p..e: two between, span 7 - 4 widths = 3 spare, gaps 1: c at 7, d at 9
    assert moved(L.distribute_moves(row, "x", fixed={"p"})) == \
        {"b": (0.5, 0), "c": (0.5, 0)}


def test_distribute_pinned_end_counts_as_an_outer():
    row = [Box("a", 0, 1, 0, 1), Box("b", 5, 6, 0, 1), Box("c", 10, 11, 0, 1)]
    assert moved(L.distribute_moves(row, "x", fixed={"a"})) == {}
