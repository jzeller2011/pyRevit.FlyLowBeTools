# -*- coding: utf-8 -*-
from flylow_areas import options as O


def el(i, option=None, primary=False, set_=None, visible=False):
    return {"id": i, "option": option, "primary": primary, "set": set_,
            "visible": visible}


def test_primary_shown_needs_nothing():
    elements = [el(1), el(2, 10, True, 1, True), el(3, 11, False, 1, False)]
    assert O.stand_in(elements) == ([], [])


def test_secondary_shown_swaps_with_primary_of_same_set():
    elements = [
        el(1, visible=True),                      # main model
        el(2, 10, True, 1, False),                # set 1 primary, hidden
        el(3, 12, False, 1, True),                # set 1 option 3, shown
        el(4, 11, False, 1, False),               # set 1 option 2, hidden
        el(5, 20, True, 2, True),                 # set 2 primary, shown
    ]
    delete, copy = O.stand_in(elements)
    assert delete == [2]
    assert copy == [3]


def test_unknown_set_falls_back_to_hidden_primaries():
    elements = [el(2, 10, True, None, False), el(3, 12, False, None, True),
                el(5, 20, True, None, True)]
    assert O.stand_in(elements) == ([2], [3])


def test_shown_options_lists_secondary_only():
    elements = [el(3, 12, False, 1, True), el(5, 20, True, 2, True)]
    assert O.shown_options(elements) == {12: 1}
