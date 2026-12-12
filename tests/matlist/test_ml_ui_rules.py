# -*- coding: utf-8 -*-
"""House UI rules (docs/ui-standards.md) that can be checked without Revit."""
import io
import os
import re

import pytest

from flylow_matlist import hints

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(
    __file__)), "..", ".."))
BUTTON = os.path.join(ROOT, "FlyLowBeTools.tab", "Materials.panel",
                      "MatList.pushbutton")
LIB = os.path.join(ROOT, "lib", "flylow_matlist")
HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")


def _read(path):
    with io.open(path, encoding="utf-8") as handle:
        return handle.read()


def _files(folder, exts):
    for base, _, names in os.walk(folder):
        for name in names:
            if name.endswith(exts):
                yield os.path.join(base, name)


def test_no_hex_colours():
    paths = list(_files(BUTTON, (".py", ".xaml"))) + \
        list(_files(LIB, (".py", ".xaml")))
    assert [p for p in paths if HEX.search(_read(p))] == []


def test_main_window_has_tagline_brush_and_hint():
    xaml = _read(os.path.join(LIB, "window.xaml"))
    assert u"Fly Low, Be Cool" in xaml
    assert u"{DynamicResource Tagline}" in xaml
    assert u'x:Name="HintText"' in xaml and u'x:Name="HelpMark"' in xaml


def test_every_shortcut_listed():
    text = hints.shortcuts_text()
    for key in (u"Up / Down", u"Enter", u"Ctrl+C", u"Ctrl+D", u"Esc", u"F5"):
        assert key in text


def test_persistent_engine():
    assert u"persistent: true" in _read(os.path.join(BUTTON, "bundle.yaml"))
    assert u"__persistentengine__ = True" in _read(
        os.path.join(BUTTON, "script.py"))


def test_panel_in_tab_layout():
    assert u"- Materials" in _read(os.path.join(ROOT, "FlyLowBeTools.tab",
                                                "bundle.yaml"))


@pytest.mark.parametrize("name", ["icon.png", "icon.dark.png"])
def test_icon_is_96px_one_magenta(name):
    pil = pytest.importorskip("PIL.Image")
    from flylow_ui import palette
    image = pil.open(os.path.join(BUTTON, name))
    assert image.size == (96, 96) and image.mode == "RGBA"
    theme = "dark" if ".dark." in name else "light"
    h = palette.MAGENTA[theme].lstrip("#")
    want = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    data = bytearray(image.tobytes())
    solid = [tuple(data[i:i + 3]) for i in range(0, len(data), 4)
             if data[i + 3] == 255]
    assert max(set(solid), key=solid.count) == want


def test_hint_text():
    assert hints.header(u"Used in model", 3, 12, True) == \
        u"Used in model  (3 of 12)"
    assert hints.header(u"Used in model", 12, 12, True) == \
        u"Used in model  (12)"
    assert u"Showing the colour" in hints.preview_note(True, False, u"a.jpg")
    assert hints.preview_note(True, True, u"a.jpg") == u"a.jpg"
