"""Windows reopen where they were closed, or centred when that spot is
no longer on a connected monitor."""
from flylow_ui import placement as P

LAPTOP = (0, 0, 1920, 1040)
LEFT_MONITOR = (-2560, 0, 2560, 1400)


def test_parse_and_format_round_trip():
    text = P.format_placement(100.4, 50, 1200, 800, maximized=True)
    assert text == u"100,50,1200,800,max"
    assert P.parse(text) == (100, 50, 1200, 800, True)


def test_parses_valet_lites_old_four_number_setting():
    assert P.parse(u"10,20,900,700") == (10, 20, 900, 700, False)


def test_bad_text_is_ignored():
    for text in (u"", u"1,2,3", u"a,b,c,d", u"0,0,0,0", None):
        assert P.parse(text) is None


def test_saved_spot_on_a_connected_monitor_is_kept():
    saved = (-2000, 100, 1200, 800, False)
    assert P.place(saved, [LAPTOP, LEFT_MONITOR]) == saved


def test_monitor_gone_opens_centred():
    """Closed on the left monitor, then undocked: only the laptop is left."""
    assert P.place((-2000, 100, 1200, 800, False), [LAPTOP]) is None


def test_too_big_for_the_monitor_shrinks_and_moves_inside():
    left, top, width, height, _ = P.place((1500, 600, 2400, 1300, False),
                                          [LAPTOP])
    assert (width, height) == (1920, 1040)
    assert (left, top) == (0, 0)


def test_hanging_off_the_right_edge_moves_back():
    left, top, width, _, _ = P.place((1700, 100, 800, 600, False), [LAPTOP])
    assert left + width <= 1920 and width == 800


def test_title_bar_above_the_screen_opens_centred():
    assert P.place((100, -500, 800, 600, False), [LAPTOP]) is None


def test_below_minimum_size_opens_centred():
    assert P.place((0, 0, 300, 200, False), [LAPTOP], (600, 400)) is None


def test_maximised_flag_is_kept():
    assert P.place((10, 10, 800, 600, True), [LAPTOP])[4] is True
