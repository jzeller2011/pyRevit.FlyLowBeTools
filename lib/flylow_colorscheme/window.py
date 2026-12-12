# -*- coding: utf-8 -*-
"""The ColorSchemeCopy window. IronPython only.

Modal. It only collects choices: when the user presses Copy (or Enter) it
closes with .confirmed set and app.py does the work.
"""
import os

from System.Windows import Thickness
from System.Windows.Controls import (
    CheckBox, ComboBoxItem, Orientation, StackPanel, TextBlock,
)
from System.Windows.Interop import WindowInteropHelper

from pyrevit import forms

from flylow_colorscheme import APP_NAME, __version__, entries as E, \
    groups as G, hints
from flylow_ui import theme

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "window.xaml")

ACTION_TEXT = {
    G.CREATE: u"new scheme",
    G.UPDATE: u"updates “{0}”",
    G.SKIP_SOURCE: u"the source",
    G.NO_BASE: u"no colour scheme yet",
}


def _fill(combo, choices, selected):
    combo.Items.Clear()
    for key, label in choices:
        item = ComboBoxItem()
        item.Content = label
        item.Tag = key
        combo.Items.Add(item)
        if key == selected:
            combo.SelectedItem = item
    if combo.SelectedItem is None and combo.Items.Count:
        combo.SelectedIndex = 0


def _tag(combo):
    item = combo.SelectedItem
    return item.Tag if item is not None else None


class CopyWindow(forms.WPFWindow):

    def __init__(self, uiapp, groups, start_group, start_scheme, describe):
        """groups: flylow_colorscheme.groups records; start_*: what to show
        first (keys/ids, may be None); describe(scheme_id) -> source dict
        from revit.read_source."""
        forms.WPFWindow.__init__(self, XAML)
        theme.load_styles(self)
        theme.apply(self, theme.revit_theme())
        try:
            WindowInteropHelper(self).Owner = uiapp.MainWindowHandle
        except Exception:
            pass
        self.Title = u"{0}  v{1}".format(APP_NAME, __version__)
        self.HintText.Text = hints.WINDOW_HINT

        self.groups = groups
        self.by_key = dict((g["key"], g) for g in groups)
        self.describe = describe
        self.source = None
        self.boxes = {}             # group key -> CheckBox
        self.notes = {}             # group key -> muted TextBlock
        self.confirmed = False
        self.targets = []
        self.name = u""
        self.mode = E.REPLACE

        with_schemes = [(g["key"], g["label"]) for g in groups
                        if g["schemes"]]
        _fill(self.SourceGroupBox, with_schemes, start_group)
        self._fill_schemes(start_scheme)
        self._build_targets()
        self._load_source()

        self.SourceGroupBox.SelectionChanged += self.on_group
        self.SourceSchemeBox.SelectionChanged += self.on_scheme
        self.NameBox.TextChanged += self.on_name
        self.ReplaceRadio.Checked += self.on_mode
        self.MergeRadio.Checked += self.on_mode
        self.CopyButton.Click += self.on_copy
        self.CancelButton.Click += self.on_cancel
        self.on_mode(None, None)

    # ----- source ---------------------------------------------------------------

    def _fill_schemes(self, selected=None):
        group = self.by_key.get(_tag(self.SourceGroupBox))
        schemes = group["schemes"] if group else []
        _fill(self.SourceSchemeBox,
              [(s["id"], s["name"] + (u"  (By range)" if s["by_range"]
                                      else u"")) for s in schemes],
              selected)

    def _load_source(self):
        scheme_id = _tag(self.SourceSchemeBox)
        self.source = None
        if scheme_id is None:
            self.SourceInfo.Text = u"No colour schemes for Areas, Rooms or " \
                                   u"Spaces in this model."
        else:
            try:
                self.source = self.describe(scheme_id)
            except Exception as exc:
                self.SourceInfo.Text = u"Unable to read this scheme ({0}). Pick another one.".format(exc)
            else:
                self.SourceInfo.Text = hints.source_text(
                    self.source["title"], self.source["param"]["name"],
                    len(self.source["entries"]), self.source["by_range"])
        self.NameBox.Text = self.source["name"] if self.source else u""
        self._refresh_targets()

    def on_group(self, sender, args):
        self._fill_schemes()
        self._load_source()

    def on_scheme(self, sender, args):
        self._load_source()

    # ----- targets --------------------------------------------------------------

    def _build_targets(self):
        for group in self.groups:
            row = StackPanel()
            row.Orientation = Orientation.Horizontal
            label = TextBlock()
            label.Text = group["label"]
            note = TextBlock()
            note.Margin = Thickness(10, 0, 0, 0)
            note.SetResourceReference(TextBlock.ForegroundProperty,
                                      "FgMuted")
            row.Children.Add(label)
            row.Children.Add(note)
            box = CheckBox()
            box.Content = row
            box.Margin = Thickness(0, 0, 0, 4)
            box.ToolTip = (u"Copy the scheme into {0}.".format(
                group["label"]))
            self.TargetPanel.Children.Add(box)
            self.boxes[group["key"]] = box
            self.notes[group["key"]] = note

    def _refresh_targets(self):
        ok, name = G.check_name(self.NameBox.Text)
        source_id = self.source["id"] if self.source else None
        for group in self.groups:
            box = self.boxes[group["key"]]
            note = self.notes[group["key"]]
            if not ok or source_id is None:
                note.Text = u""
                box.IsEnabled = source_id is not None
                continue
            act, existing = G.action(group, name, source_id)
            note.Text = ACTION_TEXT[act].format(
                existing["name"] if existing else u"")
            usable = act in (G.CREATE, G.UPDATE)
            box.IsEnabled = usable
            if not usable:
                box.IsChecked = False

    def on_name(self, sender, args):
        self._refresh_targets()

    # ----- mode and buttons -----------------------------------------------------

    def on_mode(self, sender, args):
        self.mode = E.MERGE if self.MergeRadio.IsChecked else E.REPLACE
        self.ModeText.Text = hints.MODE_TEXT[self.mode]

    def _say(self, text):
        self.HintText.Text = text

    def on_copy(self, sender, args):
        if self.source is None:
            self._say(u"Pick a scheme to copy.")
            return
        if self.source["by_range"]:
            self._say(u"v0.1 copies By value schemes only.")
            return
        ok, name = G.check_name(self.NameBox.Text)
        if not ok:
            self._say(name)
            return
        targets = [g for g in self.groups
                   if self.boxes[g["key"]].IsChecked]
        if not targets:
            self._say(u"Tick at least one category to copy to.")
            return
        self.name = name
        self.targets = targets
        self.confirmed = True
        self.Close()

    def on_cancel(self, sender, args):
        self.Close()
