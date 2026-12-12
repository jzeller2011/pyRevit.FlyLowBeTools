# -*- coding: utf-8 -*-
"""The Area Boundaries opening window. IronPython only.

Modal. It only collects choices: when the user presses Run (or Enter) it
closes with .confirmed set and app.py does the work.
"""
import os

from System.Windows import (
    GridLength, TextTrimming, Thickness, VerticalAlignment,
)
from System.Windows.Controls import (
    CheckBox, ComboBoxItem, Grid, RowDefinition, TextBlock, TextBox,
)
from System.Windows.Interop import WindowInteropHelper

from pyrevit import forms

from flylow_areas import APP_NAME, __version__, hints, params, rules as R
from flylow_ui import theme

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "window.xaml")

MODE_TEXT = {
    "click": u"Place Areas: after Run, click inside each space on the plan. "
             u"Esc finishes.",
    "all": u"Place All: after Run, every enclosed space in this view's crop "
           u"gets boundaries and an area.",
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


class SettingsWindow(forms.WPFWindow):

    def __init__(self, uiapp, mode, schemes, active_key, saved, fields,
                 number_parser):
        """schemes: [(key, name)]; saved: {scheme name: rules};
        fields: area parameter fields (flylow_areas.params);
        number_parser(field) -> parse_number callback for that field."""
        forms.WPFWindow.__init__(self, XAML)
        theme.load_styles(self)
        theme.apply(self, theme.revit_theme())
        try:
            WindowInteropHelper(self).Owner = uiapp.MainWindowHandle
        except Exception:
            pass
        self.Title = u"{0}  v{1}".format(APP_NAME, __version__)
        self.ModeText.Text = MODE_TEXT[mode]
        self.HintText.Text = hints.WINDOW_HINT

        self.saved = dict(saved)
        self.schemes = schemes
        self.fields = fields
        self.number_parser = number_parser
        self.inputs = {}
        self.confirmed = False
        self.scheme_key = active_key
        self.rules = None
        self.values = {}

        _fill(self.SchemeBox, schemes, active_key)
        self._load_rules()
        self.SchemeBox.SelectionChanged += self.on_scheme
        self._build_fields()
        self.RunButton.Click += self.on_run
        self.CancelButton.Click += self.on_cancel

    # ----- rules ---------------------------------------------------------------

    def _scheme_name(self, key):
        for k, name in self.schemes:
            if k == key:
                return name
        return u""

    def _load_rules(self):
        rules = R.for_scheme(self.saved, self._scheme_name(
            _tag(self.SchemeBox)))
        _fill(self.ExteriorBox, R.EXTERIOR, rules["exterior"])
        _fill(self.InteriorBox, R.INTERIOR, rules["interior"])
        self.TagBox.IsChecked = rules["tag"]

    def _current_rules(self):
        return {"exterior": _tag(self.ExteriorBox),
                "interior": _tag(self.InteriorBox),
                "tag": bool(self.TagBox.IsChecked)}

    def on_scheme(self, sender, args):
        # Keep what was picked for the old scheme for this session.
        if self.scheme_key is not None:
            self.saved = R.remember(self.saved,
                                    self._scheme_name(self.scheme_key),
                                    self._current_rules())
        self.scheme_key = _tag(self.SchemeBox)
        self._load_rules()

    # ----- parameter fields ---------------------------------------------------

    def _build_fields(self):
        grid = self.ParamGrid
        if not self.fields:
            label = TextBlock()
            label.Text = u"No editable area parameters found."
            label.SetResourceReference(TextBlock.ForegroundProperty,
                                       "FgMuted")
            grid.RowDefinitions.Add(RowDefinition())
            grid.Children.Add(label)
            return
        for row, field in enumerate(self.fields):
            definition = RowDefinition()
            definition.Height = GridLength.Auto
            grid.RowDefinitions.Add(definition)
            label = TextBlock()
            label.Text = field["name"]
            label.TextTrimming = TextTrimming.CharacterEllipsis
            label.ToolTip = field["name"]
            label.VerticalAlignment = VerticalAlignment.Center
            label.Margin = Thickness(0, 0, 12, 4)
            label.SetResourceReference(TextBlock.ForegroundProperty,
                                       "FgMuted")
            Grid.SetRow(label, row)
            grid.Children.Add(label)
            if field["kind"] == "yesno":
                box = CheckBox()
                box.IsThreeState = True
                box.IsChecked = None
                box.ToolTip = (u"Ticked sets Yes, empty sets No. The dash "
                               u"(the starting state) leaves it alone.")
            else:
                box = TextBox()
                box.ToolTip = {
                    "text": u"Text to write. Blank leaves it alone.",
                    "integer": u"A whole number. Blank leaves it alone.",
                    "number": u"A number in project units, e.g. 12' 6\" "
                              u"or 3.5. Blank leaves it alone.",
                }[field["kind"]]
            box.Margin = Thickness(0, 0, 0, 4)
            Grid.SetRow(box, row)
            Grid.SetColumn(box, 1)
            grid.Children.Add(box)
            self.inputs[field["key"]] = box

    def _raw_values(self):
        raw = {}
        for field in self.fields:
            box = self.inputs[field["key"]]
            if field["kind"] == "yesno":
                raw[field["key"]] = (None if box.IsChecked is None
                                     else bool(box.IsChecked))
            else:
                raw[field["key"]] = box.Text
        return raw

    def _check_values(self):
        raw = self._raw_values()
        values, bad = {}, []
        for field in self.fields:
            parser = (self.number_parser(field)
                      if field["kind"] == "number" else None)
            ok, value = params.parse(field["kind"], raw[field["key"]], parser)
            box = self.inputs[field["key"]]
            if not ok:
                bad.append(field["name"])
                box.SetResourceReference(TextBox.BorderBrushProperty,
                                         "InvalidBorder")
            else:
                box.SetResourceReference(TextBox.BorderBrushProperty,
                                         "Border")
                if value is not None:
                    values[field["key"]] = value
        return values, bad

    # ----- buttons --------------------------------------------------------------

    def on_run(self, sender, args):
        values, bad = self._check_values()
        if bad:
            self.HintText.Text = u"Check: {0}".format(u", ".join(bad))
            return
        self.rules = self._current_rules()
        self.scheme_key = _tag(self.SchemeBox)
        self.saved = R.remember(self.saved,
                                self._scheme_name(self.scheme_key),
                                self.rules)
        self.values = values
        self.confirmed = True
        self.Close()

    def on_cancel(self, sender, args):
        self.Close()
