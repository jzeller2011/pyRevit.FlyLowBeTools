# -*- coding: utf-8 -*-
"""House UI rules (docs/ui-standards.md) that can be checked without Revit."""
import io
import os
import re

from flylow_printset import hints

ROOT = os.path.normpath(os.path.join(os.path.dirname(
    os.path.abspath(__file__)), "..", ".."))
BUTTON = os.path.join(ROOT, "FlyLowBeTools.tab", "Sheets.panel",
                      "Print Set.pushbutton")
LIB = os.path.join(ROOT, "lib", "flylow_printset")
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
    paths = list(_files(BUTTON, (".py", ".xaml"))) + list(
        _files(LIB, (".py", ".xaml")))
    assert [p for p in paths if HEX.search(_read(p))] == []


def test_main_window_has_tagline_and_hint_dialog_has_none():
    for name in ("print_window.xaml", "split_window.xaml",
                 "run_window.xaml"):
        xaml = _read(os.path.join(LIB, name))
        assert u'Text="Fly Low, Be Cool"' in xaml
        assert u"{DynamicResource Tagline}" in xaml
        assert u'x:Name="HintText"' in xaml and u'x:Name="HelpMark"' in xaml
    for key in (u"Ctrl+Enter", u"Esc"):
        assert key in hints.SPLIT_HINT and key in hints.SPLIT_KEYS
    assert u"Fly Low" not in _read(os.path.join(LIB, "settings_window.xaml"))
    for key in (u"Space", u"Ctrl+F", u"Ctrl+Enter", u"Esc"):
        assert key in hints.PRINT_HINT and key in hints.PRINT_KEYS
    assert u"Shift" in hints.PRINT_HINT and u"Shift+click" in hints.PRINT_KEYS
    assert u"Esc" in hints.RUN_HINT
    for key in (u"Ctrl+C", u"Ctrl+O", u"Esc"):
        assert key in hints.RUN_DONE_HINT and key in hints.RUN_KEYS


def test_every_input_has_a_tooltip():
    for name in ("print_window.xaml", "settings_window.xaml",
                 "split_window.xaml", "run_window.xaml"):
        xaml = _read(os.path.join(LIB, name))
        assert u'WindowStartupLocation="CenterOwner"' in xaml
        for tag in re.findall(
                r"<(?:ComboBox|Button|TextBox|ListBox|RadioButton|CheckBox|"
                r"DataGrid)(?=[\s>])[^>]*>", xaml):
            assert u"ToolTip=" in tag, tag


def test_button_has_icons():
    for name in ("icon.png", "icon.dark.png", "bundle.yaml", "script.py"):
        assert os.path.isfile(os.path.join(BUTTON, name))


def test_run_window_uses_palette_brushes_only():
    src = _read(os.path.join(LIB, "run_window.py"))
    from flylow_ui import palette
    names = set(palette.PALETTES["dark"])
    fills = re.findall(r'"(State\w+|Accent|BannerWarn|InvalidBorder)"', src)
    assert fills and set(fills) <= names
    assert u"Tagline" not in src           # magenta stays in the XAML tagline
