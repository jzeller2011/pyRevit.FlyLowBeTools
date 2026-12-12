# -*- coding: utf-8 -*-
"""House UI rules (docs/ui-standards.md) that can be checked without Revit."""
import io
import os
import re

from flylow_areas import hints

ROOT = os.path.normpath(os.path.join(os.path.dirname(
    os.path.abspath(__file__)), "..", ".."))
PULLDOWN = os.path.join(ROOT, "FlyLowBeTools.tab", "Areas.panel",
                        "Area Boundaries.pulldown")
LIB = os.path.join(ROOT, "lib", "flylow_areas")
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
    paths = list(_files(PULLDOWN, (".py", ".xaml"))) + list(
        _files(LIB, (".py", ".xaml")))
    assert [p for p in paths if HEX.search(_read(p))] == []


def test_window_has_tagline_and_hint():
    xaml = _read(os.path.join(LIB, "window.xaml"))
    assert u'Text="Fly Low, Be Cool"' in xaml
    assert u"{DynamicResource Tagline}" in xaml
    assert u'x:Name="HintText"' in xaml
    assert u'WindowStartupLocation="CenterOwner"' in xaml
    assert hints.WINDOW_HINT.startswith(u"Enter")


def test_every_window_input_has_a_tooltip():
    xaml = _read(os.path.join(LIB, "window.xaml"))
    for tag in re.findall(r"<(?:ComboBox|Button|TextBox)\b[^>]*>", xaml):
        assert u"ToolTip=" in tag, tag


def test_icons_present_and_96px():
    from PIL import Image
    folders = [PULLDOWN, os.path.join(PULLDOWN, "Place Areas.pushbutton"),
               os.path.join(PULLDOWN, "Place All.pushbutton")]
    for folder in folders:
        for name in ("icon.png", "icon.dark.png"):
            path = os.path.join(folder, name)
            assert os.path.isfile(path)
            assert Image.open(path).size == (96, 96)


def test_panel_listed_in_tab_layout():
    assert u"  - Areas" in _read(os.path.join(ROOT, "FlyLowBeTools.tab",
                                              "bundle.yaml"))
