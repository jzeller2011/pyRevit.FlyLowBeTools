# -*- coding: utf-8 -*-
"""Ticking many rows with one click (print window)."""
from flylow_printset import rows as R


class Sheet(object):
    def __init__(self, number, placeholder=False):
        self.number, self.name, self.rev = number, u"Sheet " + number, u""
        self.placeholder = placeholder


def _rows(*numbers):
    return [R.Row(Sheet(n, placeholder=n.startswith(u"S"))) for n in numbers]


def test_click_on_a_selected_row_sets_every_selected_row():
    rows = _rows(u"A1", u"A2", u"A3", u"A4")
    sel = [rows[0], rows[2], rows[3]]
    got, on = R.click_targets(rows, rows[2], sel)
    assert got == sel and on is True
    assert R.set_print(got, on) == 3
    assert [r.Print for r in rows] == [True, False, True, True]
    got, on = R.click_targets(rows, rows[0], sel)    # now all ticked: untick
    assert on is False


def test_ordinary_click_is_left_alone():
    rows = _rows(u"A1", u"A2")
    assert R.click_targets(rows, rows[0], [rows[0]]) is None
    assert R.click_targets(rows, rows[1], [rows[0], rows[0]][:1]) is None


def test_shift_click_ticks_a_range_like_the_anchor():
    rows = _rows(u"A1", u"A2", u"A3", u"A4", u"A5")
    rows[3].Print = True                             # anchor was ticked
    got, on = R.click_targets(rows, rows[1], [], anchor=rows[3], shift=True)
    assert got == rows[1:4] and on is True
    # anchor filtered out of view: falls back to an ordinary click
    assert R.click_targets(rows[:2], rows[1], [], anchor=rows[3],
                           shift=True) is None


def test_placeholders_never_tick():
    rows = _rows(u"A1", u"S1")
    assert R.set_print(rows, True) == 1
    assert rows[1].Print is False
