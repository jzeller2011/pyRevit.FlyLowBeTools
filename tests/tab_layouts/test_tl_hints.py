# -*- coding: utf-8 -*-
from flylow_tablayouts import hints


def test_load_report_success_is_short():
    assert hints.load_report(3, [], True, None, 0) == [u"Opened 3 views."]


def test_load_report_problems():
    lines = hints.load_report(1, [u"Plan X"], False, u"Tile Views", 2)
    assert lines[0] == u"Opened 1 view."
    assert lines[1] == u"Closed 2 other tabs."
    assert u"Plan X" in lines[2] and lines[2].startswith(u"1 view is")
    assert u"Tile Views" in lines[3]


def test_save_summary_lists_unmatched_tabs():
    text = hints.save_summary(u"2 views", [u"Odd tab"])
    assert text.startswith(u"2 views\n1 tab couldn't")
    assert text.endswith(u"Odd tab")


def test_delete_question_names_the_layout_and_says_it_is_permanent():
    text = hints.delete_question(u"Option B")
    assert u"“Option B”" in text
    assert u"can't be undone" in text
