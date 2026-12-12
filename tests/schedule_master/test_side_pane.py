# -*- coding: utf-8 -*-
"""Side pane layout (3.3.0): one panel per group, each with its own edge
colour, and every element the window code touches exists in the XAML.
WPF can't load off Revit, so these read the XAML as plain XML."""
import os
import re
import xml.etree.ElementTree as ET

UI = os.path.join(os.path.dirname(__file__), os.pardir, os.pardir,
                  "FlyLowBeTools.tab", "Schedules.panel",
                  "Schedule Master.pushbutton", "schedule_master", "ui")
XAML = os.path.join(UI, "main_window.xaml")
STYLES = os.path.join(UI, "styles.xaml")
CODE = os.path.join(UI, "main_window.py")
X = "{http://schemas.microsoft.com/winfx/2006/xaml}"


def _read(path):
    with open(path, "rb") as f:
        return f.read().decode("utf-8")


def _sections():
    root = ET.fromstring(_read(XAML))
    return [el for el in root.iter()
            if el.get("Style") == "{DynamicResource PaneSectionBox}"]


def test_sections_each_with_an_edge():
    # Sort (Builder, 3.6.0) shares the Filters edge: both only arrange the
    # rows, and no new hue is added (every colour already means something).
    edges = [el.get("BorderBrush") for el in _sections()]
    assert edges == ["{DynamicResource EdgeSchedule}",
                     "{DynamicResource EdgeHidden}",
                     "{DynamicResource EdgeFilters}",
                     "{DynamicResource EdgeFilters}",
                     "{DynamicResource EdgeOther}"]


def test_every_section_heading_folds():
    root = ET.fromstring(_read(XAML))
    headers = [el for el in root.iter()
               if el.get("Style") == "{DynamicResource PaneHeader}"]
    assert len(headers) == 5
    for header in headers:
        assert header.get("MouseLeftButtonUp") == "on_section_click"
        assert header.get("Tag") in ("schedule", "hidden", "filters",
                                     "sort", "other")


def test_names_the_code_uses_exist():
    names = set(el.get(X + "Name") for el in ET.fromstring(
        _read(XAML)).iter() if el.get(X + "Name"))
    used = set(re.findall(r"self\.([A-Z][A-Za-z]*)\b", _read(CODE)))
    # Method calls (self.fill_params) are lower case, so the pattern only
    # catches element names, plus the Window's own members.
    window = {"Closed", "Closing", "Cursor", "Dispatcher", "FindResource",
              "Height", "PreviewKeyDown", "Width"}
    missing = sorted(used - names - window)
    assert missing == [], missing


def test_no_hex_colours_in_the_window():
    assert not re.search(r"#[0-9A-Fa-f]{6}\b", _read(XAML))


def test_pane_styles_defined():
    text = _read(STYLES)
    for key in ("PaneSectionBox", "PaneHeader", "PaneHeading", "PaneCount",
                "PaneDivider", "PaneItems", "PaneChevron"):
        assert 'x:Key="{0}"'.format(key) in text, key


def test_style_defaults_cover_the_pane_brushes():
    from flylow_ui import palette
    text = _read(STYLES)
    for key in ("PaneSection",) + palette.PANE_EDGES:
        m = re.search(r'x:Key="{0}" Color="(#[0-9A-F]{{6}})"'.format(key),
                      text)
        assert m and m.group(1) == palette.PALETTES["dark"][key], key


def test_style_keys_are_unique_and_never_a_brush_name():
    # WPF refuses a dictionary with a key twice (the 3.3.0 crash), and a
    # style named like a palette brush would be shadowed by the brush that
    # theme.apply puts in the window's resources.
    from flylow_ui import palette
    keys = re.findall(r'x:Key="([^"{]+)"', _read(STYLES))
    dupes = sorted(set(k for k in keys if keys.count(k) > 1))
    assert dupes == [], dupes
    styles = re.findall(r'<Style x:Key="([^"{]+)"', _read(STYLES))
    clash = sorted(set(styles) & set(palette.PALETTES["dark"]))
    assert clash == [], clash
