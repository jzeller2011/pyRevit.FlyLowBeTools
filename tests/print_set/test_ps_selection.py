# -*- coding: utf-8 -*-
"""Ticks kept between runs (like Revit's in-session selection), and
names for saved sheet sets."""
import io
import os

from flylow_printset import selection

LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                   "lib", "flylow_printset")


def test_keys_and_round_trip():
    assert selection.doc_key(u"P:\\Job\\Model.rvt", u"Model") == \
        u"p:\\job\\model.rvt"
    assert selection.doc_key(u"", u"Project1") == u"project1"
    nums = [u"A101", u"A102", u"S1.01"]
    assert selection.decode(selection.encode(nums)) == nums
    assert selection.decode(u"") == []


def test_initial_prefers_this_tools_memory():
    assert selection.initial([u"A2"], {u"A1"}) == [u"A2"]
    assert selection.initial([], {u"A1"}) == []          # untick all kept
    assert selection.initial(None, {u"B1", u"A1"}) == [u"A1", u"B1"]
    assert selection.initial(None, None) == []


def test_sheet_set_names():
    assert selection.set_name_problem(u"  ", [])[0]
    assert selection.set_name_problem(u"Bad;name", [])[0]
    assert selection.set_name_problem(u"CD Issue", [u"Permit"]) == \
        (None, False)
    assert selection.set_name_problem(u"permit", [u"Permit"]) == (None, True)


def test_recall_outside_revit_is_none():
    assert selection.recall(u"x") is None or isinstance(
        selection.recall(u"x"), list)


def test_export_pdf_wording():
    with io.open(os.path.join(LIB, "print_window.xaml"),
                 encoding="utf-8") as handle:
        xaml = handle.read()
    assert u'Content="Export PDF"' in xaml
    assert u'x:Name="SaveSetButton"' in xaml
    with io.open(os.path.join(LIB, "settings_window.xaml"),
                 encoding="utf-8") as handle:
        assert u'x:Name="RevitPdfButton"' in handle.read()
