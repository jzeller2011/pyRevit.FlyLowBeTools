# -*- coding: utf-8 -*-
"""Where the palette opens (flylow_superalign.placement)."""
from flylow_superalign import placement as P

SCREEN = [(0, 0, 1920, 1040)]


def test_size_round_trip_and_minimum():
    assert P.format_size(270.4, 189.6) == u"270,190"
    assert P.parse_size(u"270,190") == (270, 190)
    assert P.parse_size(u"100,100", (262, 150)) == (262, 150)
    assert P.parse_size(u"") == (None, None)
    assert P.parse_size(u"junk") == (None, None)
    assert P.parse_size(u"0,5") == (None, None)


def test_bottom_left_of_revit():
    assert P.bottom_left((0, 0, 1920, 1040), SCREEN, (270, 190), (12, 36)) \
        == (12, 1040 - 36 - 190)


def test_without_revit_uses_first_screen():
    assert P.bottom_left(None, SCREEN, (270, 190), (12, 36)) == (12, 814)


def test_kept_on_the_monitor():
    # Revit hanging off the bottom-left of the screen
    assert P.bottom_left((-50, 0, 1920, 1200), SCREEN, (270, 190),
                         (12, 36)) == (0, 850)


def test_second_monitor():
    screens = SCREEN + [(1920, 0, 2560, 1400)]
    assert P.bottom_left((1920, 0, 4480, 1400), screens, (270, 190),
                         (12, 36)) == (1932, 1174)
