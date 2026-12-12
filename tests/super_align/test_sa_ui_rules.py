# -*- coding: utf-8 -*-
"""House UI rules (docs/ui-standards.md) and status text that can be
checked without Revit."""
import io
import os
import re

import pytest

from flylow_superalign import hints

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(
    __file__)), "..", ".."))
BUTTON = os.path.join(ROOT, "FlyLowBeTools.tab", "Modify.panel",
                      "SuperAlign.pushbutton")
LIB = os.path.join(ROOT, "lib", "flylow_superalign")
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


def test_no_magenta_brush_outside_tagline():
    xaml = _read(os.path.join(LIB, "window.xaml"))
    assert xaml.count(u"Tagline") == 1


def test_every_shortcut_listed():
    text = hints.shortcuts_text()
    for key in (u"L / C / R", u"T / M / B", u"H / V", u"Esc"):
        assert key in text


def test_every_button_named_in_xaml_is_wired():
    xaml = _read(os.path.join(LIB, "window.xaml"))
    code = _read(os.path.join(LIB, "window.py"))
    for name in re.findall(r'<Button x:Name="(\w+)"', xaml):
        assert u"self." + name in code, name


def test_persistent_engine():
    assert u"persistent: true" in _read(os.path.join(BUTTON, "bundle.yaml"))
    assert u"__persistentengine__ = True" in _read(
        os.path.join(BUTTON, "script.py"))


def test_panel_and_button_in_layouts():
    assert u"- Modify" in _read(os.path.join(ROOT, "FlyLowBeTools.tab",
                                             "bundle.yaml"))
    assert u"- SuperAlign" in _read(os.path.join(
        ROOT, "FlyLowBeTools.tab", "Modify.panel", "bundle.yaml"))


def test_version_is_zero_x():
    from flylow_superalign import __version__
    assert __version__.startswith(u"0.")
    assert u"v" + __version__.rsplit(u".", 1)[0] in _read(
        os.path.join(BUTTON, "bundle.yaml"))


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


def test_undo_names():
    assert hints.undo_name("align", "left") == u"Super Align - Align left"
    assert hints.undo_name("distribute", "y") == \
        u"Super Align - Distribute vertically"


def test_result_lines():
    assert hints.result("align", "top", 3, {}) == \
        u"Align top: moved 3 elements."
    assert hints.result("align", "top", 0, {}) == \
        u"Align top: everything was already in place."
    text = hints.result("distribute", "x", 1, {"group": 1, "view": 2},
                        hosted=1, pinned=2)
    assert text == (u"Distribute horizontally: moved 1 element. 2 pinned "
                    u"elements stayed put. 1 hosted element moved only "
                    u"along its host. Skipped 3: 1 in a group, 2 not in "
                    u"this view.")


def test_window_is_small():
    xaml = _read(os.path.join(LIB, "window.xaml"))
    width = int(re.search(r'\bWidth="(\d+)"', xaml).group(1))
    assert width <= 300
    assert u"GapBox" not in xaml
