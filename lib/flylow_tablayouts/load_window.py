# -*- coding: utf-8 -*-
"""The Load Tab Layout window. IronPython only.

Modal. Picking and deleting saved layouts happens here; when the user
presses Load (Enter, or double-clicks a layout) it closes with .confirmed,
.name, .close_others and .zoom set and app.py does the loading.
"""
import os

from System.Windows.Controls import ListBoxItem, TextBlock
from System.Windows.Input import Key
from System.Windows.Interop import WindowInteropHelper

from pyrevit import forms

from flylow_tablayouts import APP_NAME, __version__, hints, layout as L
from flylow_ui import theme
from flylow_ui.ask import ask

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "load_window.xaml")


class LoadWindow(forms.WPFWindow):

    def __init__(self, uiapp, layouts, existing_uids, on_delete,
                 close_others=True, zoom=True):
        """layouts: {name: layout}; existing_uids: set of view uids still
        in the model; on_delete(name) deletes a saved layout (and returns
        True when it did)."""
        forms.WPFWindow.__init__(self, XAML)
        theme.load_styles(self)
        theme.apply(self, theme.revit_theme())
        try:
            WindowInteropHelper(self).Owner = uiapp.MainWindowHandle
        except Exception:
            pass
        self.Title = u"Load Tab Layout  ({0} v{1})".format(APP_NAME,
                                                           __version__)
        self.HintText.Text = hints.LOAD_HINT
        self.HelpMark.ToolTip = hints.LOAD_KEYS
        self.layouts = layouts
        self.existing = existing_uids
        self.on_delete_cb = on_delete
        self.confirmed = False
        self.name = None
        self.CloseRadio.IsChecked = bool(close_others)
        self.KeepRadio.IsChecked = not close_others
        self.ZoomBox.IsChecked = bool(zoom)

        self._fill()
        self.LayoutList.SelectionChanged += self.on_select
        self.LayoutList.MouseDoubleClick += self.on_double
        self.LayoutList.KeyDown += self.on_key
        self.CloseRadio.Checked += self.on_mode
        self.KeepRadio.Checked += self.on_mode
        self.LoadButton.Click += self.on_load
        self.DeleteButton.Click += self.on_delete
        self.CancelButton.Click += self.on_cancel
        self.Loaded += self.on_loaded
        self.on_mode(None, None)
        self.on_select(None, None)

    # ----- list --------------------------------------------------------------

    def _fill(self, selected=None):
        self.LayoutList.Items.Clear()
        for name in sorted(self.layouts, key=lambda n: n.lower()):
            item = ListBoxItem()
            item.Content = name
            item.Tag = name
            item.ToolTip = L.describe(self.layouts[name])
            self.LayoutList.Items.Add(item)
            if name == selected:
                self.LayoutList.SelectedItem = item
        box = self.LayoutList
        if box.SelectedItem is None and box.Items.Count:
            box.SelectedIndex = 0

    def _selected(self):
        item = self.LayoutList.SelectedItem
        return item.Tag if item is not None else None

    def on_loaded(self, sender, args):
        item = self.LayoutList.SelectedItem
        if item is not None:
            item.Focus()

    def on_select(self, sender, args):
        self.ViewPanel.Children.Clear()
        name = self._selected()
        if name is None:
            self.DetailTitle.Text = u""
            self.DetailText.Text = hints.NO_LAYOUTS
            return
        layout = self.layouts[name]
        self.DetailTitle.Text = name
        text = L.describe(layout)
        if layout.get("saved"):
            text += u"\nSaved " + layout["saved"]
        self.DetailText.Text = text
        titles = dict((v.get("uid"), v.get("title")) for v in
                      layout.get("views") or ())
        for uid in L.layout_views(layout):
            line = TextBlock()
            line.Text = titles.get(uid) or uid
            if uid not in self.existing:
                line.Text += u"  (deleted from the model)"
                line.SetResourceReference(TextBlock.ForegroundProperty,
                                          "FgMuted")
            self.ViewPanel.Children.Add(line)

    # ----- options and buttons -----------------------------------------------

    def on_mode(self, sender, args):
        closing = bool(self.CloseRadio.IsChecked)
        self.CloseText.Text = hints.CLOSE_TEXT[closing]

    def on_key(self, sender, args):
        if args.Key == Key.Delete:
            self.on_delete(None, None)
            args.Handled = True

    def on_double(self, sender, args):
        if self._selected() is not None:
            self.on_load(None, None)

    def on_delete(self, sender, args):
        name = self._selected()
        if name is None:
            return
        if not ask(hints.delete_question(name), u"Delete layout",
                   u"Keep it", title=APP_NAME + u" - Delete layout"):
            return
        if self.on_delete_cb(name):
            self.layouts.pop(name, None)
            self._fill()
            self.on_select(None, None)
            self.HintText.Text = u"Deleted “{0}”.".format(name)
            # A delete can't be cancelled, so the button now just closes
            # (UX standards §4: Cancel only if it really undoes).
            self.CancelButton.Content = u"Close"
            self.CancelButton.ToolTip = u"Close without loading. Esc " \
                                        u"does the same."

    def on_load(self, sender, args):
        name = self._selected()
        if name is None:
            self.HintText.Text = hints.NO_LAYOUTS
            return
        self.name = name
        self.close_others = bool(self.CloseRadio.IsChecked)
        self.zoom = bool(self.ZoomBox.IsChecked)
        self.confirmed = True
        self.Close()

    def on_cancel(self, sender, args):
        self.Close()
