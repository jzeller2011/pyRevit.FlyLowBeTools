# -*- coding: utf-8 -*-
"""This-model mode: "/" prefix, type labels, Esc, keyboard hints."""
from valet_model import (
    ACTION_MAX_AGE_S, BUSY_TEXT, SHORTCUTS, check_mode_key, clean_mode_key,
    empty_text, family_summary, hint, is_mode_key,
    is_model_path, is_stale, model_path, placed_text, shortcut_list,
    type_label, unique_id_of,
)


def test_slash_is_the_mode_key():
    assert is_mode_key(u"/")
    for other in (u"d", u"\\", u"//", u"", None):
        assert not is_mode_key(other)


def test_custom_mode_key():
    assert is_mode_key(u";", u";") and not is_mode_key(u"/", u";")
    assert is_mode_key(u"/", None)   # unset falls back to "/"


def test_which_keys_are_allowed():
    for ok in (u"/", u"\\", u"`", u";", u"#"):
        assert check_mode_key(ok) is None
    for bad in (u"a", u"Z", u"5", u" ", u"\t", u"", None, u"//"):
        assert check_mode_key(bad)


def test_saved_key_is_cleaned():
    assert clean_mode_key(u";") == u";"
    assert clean_mode_key(u"q") == u"/"
    assert clean_mode_key(u"") == u"/" and clean_mode_key(None) == u"/"


def test_hints_follow_the_key():
    assert u";" in hint("library", u";") and u"/" not in hint("model", u";")
    assert shortcut_list(u";").splitlines()[1].startswith(u";:")


def test_old_actions_are_stale_reads_never_are():
    assert not is_stale(100.0, 100.0 + ACTION_MAX_AGE_S - 0.1)
    assert is_stale(100.0, 100.0 + ACTION_MAX_AGE_S + 0.1)
    assert not is_stale(100.0, 100000.0, max_age=None)
    assert u"group" in BUSY_TEXT


def test_model_paths_round_trip():
    p = model_path(u"abc-123")
    assert is_model_path(p) and unique_id_of(p) == u"abc-123"
    assert not is_model_path(u"O:\\Families\\Door.rfa")
    assert unique_id_of(u"O:\\Families\\Door.rfa") is None


def test_type_labels():
    assert type_label(u'24" Base') == u'24" Base'
    assert type_label(u"36x84", 0) == u"36x84   (not placed)"
    assert type_label(u"36x84", 1) == u"36x84   (1 placed)"
    assert type_label(u"36x84", 1200) == u"36x84   (1,200 placed)"


def test_family_summary():
    assert family_summary({u"A": 2, u"B": 0}) == u"2 types, 2 placed"
    assert family_summary({u"A": 0}) == u"1 type, not placed"
    assert placed_text(None) == u"not placed"


def test_hints_and_shortcut_list():
    for context in ("library", "model", "model_search", None):
        assert hint(context)
    for context in ("library", "model", "model_search"):
        assert "/" in hint(context)
    text = shortcut_list()
    assert len(text.splitlines()) == len(SHORTCUTS)
    for key, _ in SHORTCUTS:
        assert key in text


def test_empty_text_says_why_and_what_to_do():
    text = empty_text(False, 10, True, False)
    assert u"No families match" in text and u"Esc" in text
    assert u"All categories" in empty_text(False, 10, False, True)
    assert u"Settings" in empty_text(False, 0, False, False)
    model = empty_text(True, 0, False, False, u"Tower.rvt", u";")
    assert u"Tower.rvt" in model and u";" in model
