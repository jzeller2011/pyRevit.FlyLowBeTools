# -*- coding: utf-8 -*-
"""Split a consultant's combined PDF into the chosen master sets.
IronPython only. Modal; closes with .spec (consultant.SplitSpec) set when
the user pressed Split, else None."""
import datetime
import os

import clr

for _name in ("PresentationCore", "PresentationFramework", "WindowsBase",
              "System.Xaml"):
    clr.AddReference(_name)

from System.Windows.Controls import CheckBox  # noqa: E402
from System.Windows.Input import Key, Keyboard, ModifierKeys  # noqa: E402
from System.Windows.Interop import WindowInteropHelper  # noqa: E402

from pyrevit import forms  # noqa: E402

from flylow_printset import (TOOL_NAME, config, consultant, hints, placing,  # noqa: E402
                             job, naming, pdf_ops)

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "split_window.xaml")


class SplitWindow(forms.WPFWindow):

    def __init__(self, uiapp, ctx, chosen_sets=None):
        forms.WPFWindow.__init__(self, XAML)
        try:
            from flylow_ui import theme
            theme.load_styles(self)
            theme.apply(self, theme.revit_theme())
        except Exception:
            pass
        try:
            WindowInteropHelper(self).Owner = uiapp.MainWindowHandle
        except Exception:
            pass
        self.Title = u"{0} - Split Consultant PDF".format(TOOL_NAME)
        self.ctx = ctx
        self.spec = None
        self.rows = []
        self._boxes = []
        self.HintText.Text = hints.SPLIT_HINT
        self.HelpMark.ToolTip = hints.SPLIT_KEYS
        self._date_format = ctx.settings.get("date_format")
        self.DateBox.Text = naming.show_date(datetime.date.today(),
                                             self._date_format)
        chosen = set(chosen_sets or [])
        for s in ctx.settings["sets"]:
            box = CheckBox()
            box.Content = s["name"]
            box.Margin = _thickness(0, 0, 16, 2)
            box.ToolTip = u"Package / sheet folder: {0}".format(s["folder"])
            box.IsChecked = s["name"] in chosen
            box.Click += self.on_changed
            self.SetsPanel.Children.Add(box)
            self._boxes.append(box)
        self.BrowseButton.Click += self.on_browse
        self.DescriptionBox.TextChanged += self.on_changed
        self.DateBox.TextChanged += self.on_changed
        self.FolderBox.SelectionChanged += self.on_changed
        self.FolderBox.LostFocus += self.on_changed
        self.PreviewKeyDown += self.on_key
        self.SplitButton.Click += self.on_split
        self.CancelButton.Click += lambda s, a: self.Close()
        self._fill_folders()
        self.Loaded += lambda s, a: self.on_browse(None, None)
        placing.track(self, "split_window", (680, 460))

    def targets(self):
        return [b.Content for b in self._boxes if b.IsChecked]

    def _sets(self):
        return [self.ctx.set_by_name(n) for n in self.targets()]

    def _fill_folders(self, guess=True):
        current = self.FolderBox.Text
        names = consultant.discipline_folders(self._sets())
        self.FolderBox.ItemsSource = names
        numbers = [r.number for r in self.rows if r.number]
        pick = consultant.guess_folder(
            numbers, config.discipline_table(self.ctx.settings), names) \
            if guess and numbers else u""
        self.FolderBox.Text = pick or current or u""

    def on_browse(self, sender, args):
        path = forms.pick_file(file_ext="pdf", title=u"Consultant's combined "
                                                     u"PDF")
        if not path:
            if not self.rows:
                self.HintText.Text = u"Pick the consultant's PDF first."
            return
        try:
            labels = pdf_ops.page_labels(path)
        except Exception as exc:
            self.HintText.Text = u"That PDF can't be read: {0}".format(exc)
            return
        self.PdfBox.Text = path
        self.rows = consultant.plan_rows(labels, self.ctx.sheets,
                                         self.ctx.settings)
        self.PageGrid.ItemsSource = self.rows
        self.EmptyText.Text = u"" if self.rows else \
            u"This PDF has no pages. Browse for another one."
        matched = sum(1 for r in self.rows if r.number)
        self.HintText.Text = (u"{0} pages, {1} matched to sheets in the "
                              u"model.").format(len(self.rows), matched)
        if not self.DescriptionBox.Text:
            self.DescriptionBox.Text = os.path.splitext(
                os.path.basename(path))[0]
        self._fill_folders()
        self.on_changed(None, None)

    def on_changed(self, sender, args):
        if sender in self._boxes:
            self._fill_folders(guess=not self.FolderBox.Text)
        spec = self._spec(quiet=True)
        if spec is None:
            self.FolderText.Text = u""
            return
        lines = []
        for s in self._sets():
            home, name = consultant.target_folder(s, spec,
                                                  self.ctx.settings)
            lines.append(u"{0}: sheets go to {1}".format(
                s["name"], os.path.join(home, name)))
        self.FolderText.Text = u"\n".join(lines)

    def _spec(self, quiet=False):
        def say(text):
            if not quiet:
                self.HintText.Text = text
            return None
        if not self.rows:
            return say(u"Pick the consultant's PDF first.")
        if not self.targets():
            return say(u"Tick at least one master set.")
        date = naming.parse_date(self.DateBox.Text, self._date_format)
        if date is None:
            return say(u"Type the date as {0}.".format(naming.show_date(
                datetime.date.today(), self._date_format)))
        spec = consultant.SplitSpec(
            self.PdfBox.Text, self.targets(), self.rows,
            (self.DescriptionBox.Text or u"").strip(), date,
            (self.FolderBox.Text or u"").strip(),
            bool(self.KeepBox.IsChecked), self.ctx.orders, self.ctx.project)
        spec.copy_name = u"pattern" if self.PatternNameBox.IsChecked \
            else u"original"
        return spec

    def on_key(self, sender, args):
        if Keyboard.Modifiers == ModifierKeys.Control and \
                args.Key == Key.Enter:
            self.on_split(None, None)
            args.Handled = True

    def on_split(self, sender, args):
        from System.Windows.Controls import DataGridEditingUnit
        self.PageGrid.CommitEdit(DataGridEditingUnit.Row, True)
        spec = self._spec()
        if spec is None:
            return
        needs_folder = [s["name"] for s in self._sets()
                        if (s.get("print_folder") or u"").strip()]
        if needs_folder and not spec.folder_name:
            self.HintText.Text = u"Pick the discipline folder for: " + \
                u", ".join(needs_folder)
            return
        self.spec = spec
        self.Close()


def _thickness(l, t, r, b):
    from System.Windows import Thickness
    return Thickness(l, t, r, b)
