# -*- coding: utf-8 -*-
from flylow_rename import hints


def test_every_context_has_a_hint():
    for context in ("items", "preview", "editing", "copies", None):
        assert hints.hint(context)


def test_list_names_every_shortcut():
    text = hints.shortcut_list()
    for key, _ in hints.SHORTCUTS:
        assert key in text
    assert len(text.splitlines()) == len(hints.SHORTCUTS)


def test_copies_box_has_a_hint():
    assert u"Up/Down" in hints.hint("copies")


def test_preview_note_shows_the_reason_without_a_hover():
    assert hints.preview_note(u"Name already used") == \
        u"Why: Name already used"
    assert hints.preview_note(u"") == hints.PREVIEW_HELP
    assert u"F2" in hints.PREVIEW_HELP
