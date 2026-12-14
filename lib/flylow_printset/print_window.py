# -*- coding: utf-8 -*-
"""The Print Set window. IronPython only.

Modal. Closes with .action set to:
    "print"     print .spec's sheets, then rebuild its sets
    "rebuild"   rebuild .spec's sets only
    "settings"  open Settings, then reopen this window
    "split"     open the consultant split window
    None        cancelled
"""
import datetime
import os

import clr

for _name in ("PresentationCore", "PresentationFramework", "WindowsBase",
              "System.Xaml"):
    clr.AddReference(_name)     # WPF isn't loaded until a window opens

from System import Action  # noqa: E402
from System.Windows.Controls import CheckBox, ComboBoxItem, DataGrid  # noqa: E402
from System.Windows.Input import Key, Keyboard, ModifierKeys  # noqa: E402
from System.Windows.Interop import WindowInteropHelper  # noqa: E402
from System.Windows.Media import Visual, VisualTreeHelper  # noqa: E402
from System.Windows.Threading import DispatcherPriority  # noqa: E402

from pyrevit import forms  # noqa: E402

from flylow_printset import TOOL_NAME, __version__, hints, job, naming, placing, scan, rows as R  # noqa: E402

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "print_window.xaml")


class PrintWindow(forms.WPFWindow):

    def __init__(self, uiapp, ctx, chosen_sets=None, ticks=None):
        """ctx: app.Context (settings, sheets, revisions, sheet sets,
        orders, scan(set name) -> (ScanResult, log))."""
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
        self.Title = u"{0}  v{1}".format(TOOL_NAME, __version__)
        self.ctx = ctx
        self.action = None
        self.spec = None
        self.rows = []
        self._scans = {}
        self._set_boxes = []
        self._anchor = None         # last tick box clicked (Shift+click)
        self.HintText.Text = hints.PRINT_HINT
        self.HelpMark.ToolTip = hints.PRINT_KEYS
        self._date_format = ctx.settings.get("date_format")
        self.DateBox.Text = naming.show_date(datetime.date.today(),
                                             self._date_format)
        self.IssuePdfBox.IsChecked = bool(
            (ctx.settings.get("issue_pdf") or u"").strip())
        self.IssuePdfBox.IsEnabled = self.IssuePdfBox.IsChecked

        chosen = set(chosen_sets or [])
        for s in ctx.settings["sets"]:
            box = CheckBox()
            box.Content = s["name"]
            box.Margin = _thickness(0, 0, 16, 2)
            box.ToolTip = u"Master: {0}\nSheets folder: {1}\nSchedule: {2}" \
                .format(s["master"], s["folder"], s["schedule"])
            box.IsChecked = (s["name"] in chosen) if chosen else \
                (s is ctx.settings["sets"][0])
            box.Click += self.on_sets_changed
            self.SetsPanel.Children.Add(box)
            self._set_boxes.append(box)

        self._fill_tick_box()
        self.TickBox.SelectionChanged += self.on_tick
        self.SearchBox.TextChanged += self.on_search
        self.SearchBox.KeyDown += self.on_search_key
        self.DescriptionBox.TextChanged += self.on_issuance_changed
        self.DateBox.TextChanged += self.on_issuance_changed
        self.SheetGrid.PreviewKeyDown += self.on_grid_key
        self.SheetGrid.PreviewMouseLeftButtonDown += self.on_grid_press
        self.SheetGrid.PreviewMouseLeftButtonUp += self.on_grid_click
        self.PreviewKeyDown += self.on_window_key
        self.SettingsButton.Click += self.on_settings
        self.RebuildButton.Click += self.on_rebuild
        self.SplitButton.Click += self.on_split
        self.PrintButton.Click += self.on_print
        self.CancelButton.Click += lambda s, a: self.Close()
        self.SheetGrid.SelectionChanged += lambda s, a: self._count()
        placing.track(self, "print_window", (720, 460))
        self.SaveSetButton.Click += self.on_save_set
        self._refresh_rows()
        if ticks:
            self._apply_ticks(ticks)
        self.DescriptionBox.Focus()

    # ----- data --------------------------------------------------------------

    def ticked(self):
        return [r.Number for r in self.rows if r.Print]

    def _apply_ticks(self, numbers):
        wanted = set(numbers or ())
        for r in self.rows:
            r.Print = r.Number in wanted and not r.placeholder
        self.SheetGrid.Items.Refresh()
        self._count()

    def targets(self):
        return [b.Content for b in self._set_boxes if b.IsChecked]

    def _scan(self, name):
        if name not in self._scans:
            self._scans[name] = self.ctx.scan(name)
        return self._scans[name]

    def _refresh_rows(self):
        ticked = set(r.Number for r in self.rows if r.Print)
        targets = self.targets()
        scans = {}
        notes = []
        for t in targets:
            res = self._scan(t)
            scans[t] = res
            if res.missing_folder:
                notes.append(u"{0}: its sheet folder can't be found "
                             u"(it'll be created when you export).".format(t))
            if not self.ctx.orders.get(t):
                notes.append(u"{0}: its schedule lists no sheets, so the "
                             u"master can't be rebuilt.".format(t))
        self.rows = R.build(self.ctx.sheets, targets, self.ctx.orders, scans)
        for r in self.rows:
            r.Print = r.Number in ticked and not r.placeholder
        self.SetsNote.Text = u" ".join(notes) if notes else (
            u"Tick at least one master set." if not targets else u"")
        self._show_rows()
        self.on_issuance_changed(None, None)

    def _show_rows(self):
        text = self.SearchBox.Text
        self.SheetGrid.ItemsSource = [r for r in self.rows
                                      if R.matches(r, text)]
        self.SearchHint.Visibility = _visible(not text)
        shown = len(self.SheetGrid.ItemsSource)
        if shown:
            self.EmptyText.Text = u""
        elif text:
            self.EmptyText.Text = (u"No sheets match \u201c{0}\u201d. Esc "
                                   u"clears the filter.".format(text))
        else:
            self.EmptyText.Text = u"This model has no sheets yet."
        self.EmptyText.Visibility = _visible(not shown)
        self._count()

    def _count(self):
        n = sum(1 for r in self.rows if r.Print)
        parts = [u"{0} of {1} ticked".format(n, len(self.rows))]
        selected = self.SheetGrid.SelectedItems.Count
        if selected > 1:
            parts.append(u"{0} selected".format(selected))
        shown = len(self.SheetGrid.ItemsSource or [])
        if shown != len(self.rows):
            parts.append(u"{0} shown (filter on)".format(shown))
        self.CountText.Text = u"  \u00b7  ".join(parts)

    def _fill_tick_box(self):
        self.TickBox.Items.Clear()
        self._choices = [(u"Choose...", None),
                         (u"Not exported or revised since (in the master)",
                          ("changed",)),
                         (u"Everything in the master's schedule",
                          ("schedule",)),
                         (u"Nothing", ("none",))]
        for rid, label in reversed(self.ctx.revisions):
            self._choices.append((u"On revision " + label, ("revision", rid)))
        if self.ctx.in_session:
            self._choices.append((u"Revit's in-session selection",
                                  ("insession",)))
        for name in sorted(self.ctx.sheet_sets):
            self._choices.append((u"Sheet set: " + name, ("sheetset", name)))
        for label, _ in self._choices:
            item = ComboBoxItem()
            item.Content = label
            self.TickBox.Items.Add(item)
        self.TickBox.SelectedIndex = 0

    def _spec(self, with_sheets):
        targets = self.targets()
        if not targets:
            self.HintText.Text = u"Tick at least one master set first."
            return None
        date = naming.parse_date(self.DateBox.Text, self._date_format)
        if date is None:
            self.HintText.Text = u"Type the date as {0}.".format(
                naming.show_date(datetime.date.today(), self._date_format))
            return None
        numbers = [r.Number for r in self.rows if r.Print] \
            if with_sheets else []
        if with_sheets and not numbers:
            self.HintText.Text = u"Tick the sheets to export first."
            return None
        return job.Spec(targets, numbers,
                        (self.DescriptionBox.Text or u"").strip(), date,
                        bool(self.IssuePdfBox.IsChecked), self.ctx.orders,
                        self.ctx.project)

    # ----- events ------------------------------------------------------------

    def on_sets_changed(self, sender, args):
        self._refresh_rows()

    def on_tick(self, sender, args):
        choice = self._choices[self.TickBox.SelectedIndex][1] \
            if self.TickBox.SelectedIndex >= 0 else None
        if choice is None:
            return
        if choice[0] == "insession":
            choice = ("sheetset", u"(in-session)")
            sets = {choice[1]: self.ctx.in_session or set()}
        else:
            sets = self.ctx.sheet_sets
        n = R.tick(self.rows, choice, sets)
        self.SheetGrid.Items.Refresh()
        self._count()
        self.HintText.Text = u"Ticked {0} sheet{1}.".format(
            n, u"" if n == 1 else u"s")
        self.TickBox.SelectedIndex = 0

    def on_save_set(self, sender, args):
        from flylow_printset import notice, selection
        numbers = self.ticked()
        if not numbers:
            self.HintText.Text = u"Tick the sheets to save as a sheet set first."
            return
        name = forms.ask_for_string(
            default=u"{0} {1}".format(TOOL_NAME, self.DateBox.Text),
            prompt=u"Name for the Revit sheet set with the {0} ticked "
                   u"sheet{1}:".format(len(numbers),
                                       u"" if len(numbers) == 1 else u"s"),
            title=u"{0} - Save Sheet Set".format(TOOL_NAME))
        if name is None:
            return
        name = name.strip()
        problem, replaces = selection.set_name_problem(
            name, list(self.ctx.sheet_sets))
        if problem:
            self.HintText.Text = problem
            return
        if replaces and not notice.ask(
                u"Replace Sheet Set",
                u"Replace the sheet set \u201c{0}\u201d?\nIts sheets become "
                u"the {1} ticked here. Revit's Print and Export PDF dialogs "
                u"use the same sets.".format(name, len(numbers)),
                u"Replace sheet set", u"Keep the old set"):
            return
        try:
            self.ctx.save_sheet_set(name, numbers)
        except Exception as exc:
            self.HintText.Text = (u"Revit couldn't save the sheet set: {0}. "
                                  u"Nothing was changed.".format(exc))
            return
        self._fill_tick_box()
        self.HintText.Text = (u"Saved sheet set \u201c{0}\u201d with {1} "
                              u"sheet{2}. Ctrl+Z in Revit undoes it.".format(
                                  name, len(numbers),
                                  u"" if len(numbers) == 1 else u"s"))

    def on_search(self, sender, args):
        self._show_rows()

    def on_search_key(self, sender, args):
        if args.Key == Key.Escape and self.SearchBox.Text:
            self.SearchBox.Text = u""
            args.Handled = True

    def on_grid_key(self, sender, args):
        if args.Key == Key.Space:
            chosen = list(self.SheetGrid.SelectedItems)
            if chosen:
                on = not all(r.Print for r in chosen)
                for r in chosen:
                    r.Print = on and not r.placeholder
                self.SheetGrid.Items.Refresh()
                self._count()
                args.Handled = True

    def on_grid_press(self, sender, args):
        """A click on a tick box: with several rows selected it sets all
        of them; with Shift it sets the rows from the last box clicked.
        Handled here so the click doesn't reset the selection."""
        box = _ancestor(args.OriginalSource, CheckBox)
        row = getattr(box, "DataContext", None) if box is not None else None
        if not isinstance(row, R.Row):
            return
        if (Keyboard.Modifiers & ModifierKeys.Control) == \
                ModifierKeys.Control:
            self._anchor = row          # Ctrl+click: just this box
            return
        shown = list(self.SheetGrid.ItemsSource or [])
        shift = (Keyboard.Modifiers & ModifierKeys.Shift) == \
            ModifierKeys.Shift
        hit = R.click_targets(shown, row, list(self.SheetGrid.SelectedItems),
                              self._anchor, shift)
        if hit is None:
            self._anchor = row          # ordinary click: the box toggles
            return
        targets, on = hit
        R.set_print(targets, on)
        self._anchor = row
        self.SheetGrid.Items.Refresh()
        self._count()
        self.HintText.Text = u"{0} {1} sheet{2}.".format(
            u"Ticked" if on else u"Unticked", len(targets),
            u"" if len(targets) == 1 else u"s")
        args.Handled = True

    def on_grid_click(self, sender, args):
        # the checkbox updates its row after this event; count afterwards
        self.Dispatcher.BeginInvoke(DispatcherPriority.Background,
                                    Action(self._count))

    def on_window_key(self, sender, args):
        ctrl = Keyboard.Modifiers == ModifierKeys.Control
        if ctrl and args.Key == Key.F:
            self.SearchBox.Focus()
            args.Handled = True
        elif ctrl and args.Key == Key.Enter:
            self.on_print(None, None)
            args.Handled = True

    def on_issuance_changed(self, sender, args):
        targets = self.targets()
        date = naming.parse_date(self.DateBox.Text, self._date_format)
        if not targets or date is None:
            self.FolderText.Text = u""
            return
        spec = job.Spec(targets, [], (self.DescriptionBox.Text or u"").strip(),
                        date, project=self.ctx.project)
        lines = []
        for t in targets:
            s = self.ctx.set_by_name(t)
            name = job.issuance_name(spec, self.ctx.settings, t)
            path = os.path.join(scan.print_folder(s), name) if name \
                else u"(empty name)"
            lines.append(u"{0}: sheets go to {1}{2}".format(
                t, path, u"  (exists: sheets are added to it)"
                if name and os.path.isdir(path) else u""))
        self.FolderText.Text = u"\n".join(lines)

    def on_settings(self, sender, args):
        self.action = "settings"
        self.Close()

    def on_split(self, sender, args):
        self.action = "split"
        self.Close()

    def on_rebuild(self, sender, args):
        spec = self._spec(False)
        if spec is not None:
            self.spec, self.action = spec, "rebuild"
            self.Close()

    def on_print(self, sender, args):
        spec = self._spec(True)
        if spec is None:
            return
        blocked = job.preflight(spec, self.ctx.settings)
        if blocked:
            self.HintText.Text = u" ".join(blocked)
            return
        self.spec, self.action = spec, "print"
        self.Close()


def _ancestor(element, kind):
    """element or its nearest parent of type `kind`, stopping at the
    grid."""
    while element is not None and not isinstance(element, DataGrid):
        if isinstance(element, kind):
            return element
        try:
            element = VisualTreeHelper.GetParent(element) \
                if isinstance(element, Visual) else \
                getattr(element, "Parent", None)
        except Exception:
            return None
    return None


def _thickness(l, t, r, b):
    from System.Windows import Thickness
    return Thickness(l, t, r, b)


def _visible(flag):
    from System.Windows import Visibility
    return Visibility.Visible if flag else Visibility.Collapsed
