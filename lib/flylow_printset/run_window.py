# -*- coding: utf-8 -*-
"""The live run window. IronPython only.

Shown modeless while a print, rebuild or split runs in the button's own
Revit API context. It listens to the run's timing.RunTimer and pumps
the WPF dispatcher on every event, so it redraws and its Stop button
works between steps. One long Revit call (a combined export of many
sheets) blocks it until that call ends.

    win = RunWindow(uiapp, u"Exporting 12 sheets", project, history)
    win.Show()
    timer = timing.RunTimer(listener=win.on_event)
    ... job.run(..., progress=win.progress, timer=timer)
    win.finished(report, record, masters)
    win.Hide(); win.ShowDialog()      # stays up until closed
"""
import datetime
import io
import os
import traceback

import clr

for _name in ("PresentationCore", "PresentationFramework", "WindowsBase",
              "System.Xaml"):
    clr.AddReference(_name)

from System import Action  # noqa: E402
from System.Collections.ObjectModel import ObservableCollection  # noqa: E402
from System.Windows import Clipboard, Thickness, Visibility  # noqa: E402
from System.Windows.Controls import Border, Control  # noqa: E402
from System.Windows.Input import Key, Keyboard, ModifierKeys  # noqa: E402
from System.Windows.Interop import WindowInteropHelper  # noqa: E402
from System.Windows.Threading import DispatcherPriority  # noqa: E402

from pyrevit import forms  # noqa: E402

from flylow_printset import TOOL_NAME, __version__, hints, placing, timing  # noqa: E402

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "run_window.xaml")

# sheet square states -> palette brush names
PENDING, CURRENT, DONE, SLOW, FAILED, SKIPPED = range(6)
_FILL = {PENDING: "StatePending", CURRENT: "StatePending", DONE: "Accent",
         SLOW: "BannerWarn", FAILED: "InvalidBorder",
         SKIPPED: "StateSkipped"}
_STATE_TEXT = {PENDING: u"waiting", CURRENT: u"running", DONE: u"done",
               SLOW: u"done, slow", FAILED: u"not exported (a problem)",
               SKIPPED: u"not exported (placeholder, a problem, or stopped)"}

_BUSY = (timing.COMBINED, timing.EXPORT, timing.SPLIT_PDF, timing.MERGE)


class LogRow(object):
    def __init__(self, clock, at, step, detail, took, note=u"", slow=False):
        self.Clock, self.At, self.Step, self.Detail = clock, at, step, detail
        self.Took, self.Note, self.slow = took, note, slow


class CompareRow(object):
    def __init__(self, texts):
        self.Step, self.This, self.Last, self.Avg, self.Change = texts


def _noop():
    pass


class RunWindow(forms.WPFWindow):

    def __init__(self, uiapp, title, project=u"", history=None):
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
        self.Title = u"{0} - Run  v{1}".format(TOOL_NAME, __version__)
        self.TitleText.Text = title
        self.title = title
        self.project = project or u""
        self.history = history or []
        self.running = True
        self.stop_requested = False
        self.masters = []
        self.timer = None
        self._squares = []          # [name, Border, state]
        self._rows = ObservableCollection[object]()
        self.LogGrid.ItemsSource = self._rows
        self.LogGrid.LoadingRow += self.on_loading_row
        self._compare_rows = []
        self.HintText.Text = hints.RUN_HINT
        self.HelpMark.ToolTip = hints.RUN_KEYS
        self.StepText.Text = u"Starting..."
        self.StopButton.Click += self.on_stop
        self.CloseButton.Click += lambda s, a: self.Close()
        self.CopyButton.Click += self.on_copy
        self.SaveButton.Click += self.on_save
        self.OpenButton.Click += self.on_open
        self.PreviewKeyDown += self.on_key
        self.Closing += self.on_closing
        placing.track(self, "run_window", (760, 460),
                      when=lambda: not self.running)

    # ----- called by the run --------------------------------------------------

    def pump(self):
        """Let WPF redraw and handle clicks (Stop) before the next step."""
        try:
            self.Dispatcher.Invoke(DispatcherPriority.Background,
                                   Action(_noop))
        except Exception:
            pass

    def progress(self, done, total, text):
        """job.run's progress callback: False stops the run."""
        self.pump()
        return not self.stop_requested

    def on_event(self, timer, kind, name, detail, seconds):
        self.timer = timer
        try:
            if kind == "plan":
                self._plan(timer)
            elif kind == "begin":
                self._begin(timer, name, detail)
            elif kind in ("end", "fail"):
                self._end(timer, kind, name, detail, seconds)
            elif kind == "note":
                self._add(timer, u"", detail, None)
            self._figures(timer)
        except Exception:
            self.StepText.Text = traceback.format_exc().splitlines()[-1]
        self.pump()

    def finished(self, report, record, masters, saved_runs=None):
        """Switch to the end state: final figures, comparison, buttons."""
        self.running = False
        self.masters = [m for m in masters if os.path.isfile(m)]
        timer = self.timer or (report.timer if report else None)
        stopped = report is not None and report.stopped
        total = timing.fmt(record.get("total")) if record else u""
        self.TitleText.Text = u"{0}: {1} in {2}".format(
            self.title, u"stopped" if stopped else u"done", total)
        self.StepText.Text = _end_text(report)
        for sq in self._squares:
            if sq[2] in (PENDING, CURRENT):
                self._paint(sq, SKIPPED)
        if timer is not None:
            self._figures(timer)
        if not stopped:
            self.Bar.Value = 1
        if record:
            self._compare_rows = timing.compare(record, self.history)
            self._show_compare()
        self.CompareNote.Text = (
            u"Kept on this computer: {0} run{1}.".format(
                saved_runs, u"" if saved_runs == 1 else u"s")
            if saved_runs else u"This run couldn't be added to the history.")
        self.StopButton.Visibility = Visibility.Collapsed
        self.CloseButton.Visibility = Visibility.Visible
        self.CloseButton.IsCancel = True
        self.OpenButton.IsEnabled = bool(self.masters)
        self.OpenButton.Content = u"Open masters" if len(self.masters) > 1 \
            else u"Open master"
        self.HintText.Text = hints.RUN_DONE_HINT
        (self.OpenButton if self.masters else self.CloseButton).Focus()

    # ----- drawing ------------------------------------------------------------

    def _brush(self, key):
        return self.TryFindResource(key)

    def _plan(self, timer):
        self.SheetStrip.Children.Clear()
        self._squares = []
        names = list(timer.names) or [u""] * timer.sheets_total
        for n in names:
            b = Border()
            b.Width = b.Height = 12
            b.Margin = Thickness(0, 0, 3, 3)
            b.CornerRadius = _corner(2)
            b.BorderBrush = self._brush("Accent")
            sq = [n, b, PENDING]
            self._paint(sq, PENDING)
            self.SheetStrip.Children.Add(b)
            self._squares.append(sq)
        self.SheetStrip.Visibility = Visibility.Visible if names \
            else Visibility.Collapsed
        self.ExpectText.Text = timing.expectation(timer.kind, self.project,
                                                  self.history)

    def _paint(self, sq, state):
        sq[2] = state
        b = sq[1]
        b.Background = self._brush(_FILL[state])
        b.BorderThickness = Thickness(2 if state == CURRENT else 0)
        b.ToolTip = u"{0}{1}{2}".format(sq[0], u": " if sq[0] else u"",
                                        _STATE_TEXT[state])

    def _squares_for(self, timer, detail, count, states):
        """The squares a step covers: its sheet by name, else the next
        `count` squares still in `states`."""
        named = [sq for sq in self._squares if sq[0] and sq[0] == detail]
        if named:
            return named[:1]
        return [sq for sq in self._squares if sq[2] in states][:count]

    def _begin(self, timer, name, detail):
        active = timer.active or (name, detail, False, 1)
        text = u"{0}{1}{2}...".format(name, u": " if detail else u"", detail)
        if name in _BUSY:
            text += u"  (Revit is busy: the window updates when it's done)"
        self.StepText.Text = text
        if active[2]:
            for sq in self._squares_for(timer, detail, active[3],
                                        (PENDING,)):
                self._paint(sq, CURRENT)

    def _end(self, timer, kind, name, detail, seconds):
        slow = False
        last = timer.steps.get(name)
        sheet_step = timer.sheet_times and timer.sheet_times[-1][0] == detail
        note = u""
        if kind == "fail":
            note = u"problem"
        elif sheet_step and timer.is_slow(seconds):
            slow = True
            note = u"slow ({0:.1f}x average)".format(
                seconds / (timer.per_sheet() or 1))
        # squares: a sheet step ends here when the timer counted it
        counted = self._counted(timer)
        if counted:
            for sq in self._squares_for(timer, detail, counted,
                                        (CURRENT, PENDING)):
                self._paint(sq, FAILED if kind == "fail" else
                            (SLOW if slow else DONE))
        self._add(timer, name, detail, seconds, note, slow)
        if last is not None:
            self._live_compare(timer)

    def _counted(self, timer):
        """Sheets the last finished step counted (0 for other steps)."""
        done = sum(1 for sq in self._squares if sq[2] in (DONE, SLOW,
                                                          FAILED))
        return max(0, min(timer.sheets_done, len(self._squares)) - done)

    def _add(self, timer, name, detail, seconds, note=u"", slow=False):
        row = LogRow(datetime.datetime.now().strftime("%H:%M:%S"),
                     timing.fmt(timer.elapsed()), name, detail,
                     timing.fmt(seconds) if seconds is not None else u"",
                     note, slow)
        self._rows.Add(row)
        self.LogGrid.ScrollIntoView(row)

    def _figures(self, timer):
        st = timer.status()
        self.SheetsText.Text = st["sheets"]
        self.ElapsedText.Text = st["elapsed"]
        self.PerSheetText.Text = st["per_sheet"]
        self.RemainingText.Text = st["remaining"]
        self.Bar.Value = st["fraction"]

    def _live_compare(self, timer):
        record = {"kind": timer.kind, "project": self.project,
                  "total": timer.elapsed(), "per_sheet": timer.per_sheet(),
                  "steps": dict((k, v[0]) for k, v in timer.steps.items())}
        self._compare_rows = timing.compare(record, self.history)
        self._show_compare()

    def _show_compare(self):
        self.CompareGrid.ItemsSource = [
            CompareRow(t) for t in timing.compare_texts(self._compare_rows)]

    # ----- text out -----------------------------------------------------------

    def text(self):
        if self.timer is None:
            return self.TitleText.Text
        return timing.report_text(u"{0} - {1}".format(
            TOOL_NAME, self.TitleText.Text), self.timer, self._compare_rows)

    # ----- events -------------------------------------------------------------

    def on_loading_row(self, sender, args):
        item = args.Row.Item
        if getattr(item, "slow", False) or getattr(item, "Note", u"") == \
                u"problem":
            args.Row.Background = self._brush(
                "BannerWarn" if item.slow else "StateInvalid")
        else:
            args.Row.ClearValue(Control.BackgroundProperty)

    def on_stop(self, sender, args):
        self.stop_requested = True
        self.StopButton.IsEnabled = False
        self.StepText.Text = u"Stopping after this step..."

    def on_closing(self, sender, args):
        if self.running:             # closing mid-run means Stop
            args.Cancel = True
            self.on_stop(None, None)

    def on_copy(self, sender, args):
        try:
            Clipboard.SetText(self.text())
            self.HintText.Text = u"Log copied."
        except Exception as exc:
            self.HintText.Text = u"Couldn't copy: {0}".format(exc)

    def on_save(self, sender, args):
        from Microsoft.Win32 import SaveFileDialog
        dlg = SaveFileDialog()
        dlg.Filter = u"Text files (*.txt)|*.txt"
        dlg.FileName = u"Print Set run {0}.txt".format(
            datetime.datetime.now().strftime("%Y-%m-%d %H%M"))
        if self.masters:
            dlg.InitialDirectory = os.path.dirname(self.masters[0])
        if not dlg.ShowDialog(self):
            return
        try:
            with io.open(dlg.FileName, "w", encoding="utf-8") as handle:
                handle.write(self.text())
            self.HintText.Text = u"Saved to " + dlg.FileName
        except Exception as exc:
            self.HintText.Text = u"Couldn't save: {0}".format(exc)

    def on_open(self, sender, args):
        for m in self.masters:
            try:
                os.startfile(m)
            except Exception as exc:
                self.HintText.Text = u"Couldn't open {0}: {1}".format(m, exc)

    def on_key(self, sender, args):
        ctrl = Keyboard.Modifiers == ModifierKeys.Control
        if args.Key == Key.Escape:
            if self.running:
                self.on_stop(None, None)
            else:
                self.Close()
            args.Handled = True
        elif ctrl and args.Key == Key.C and not self.LogGrid.IsKeyboardFocusWithin:
            self.on_copy(None, None)
            args.Handled = True
        elif ctrl and args.Key == Key.O and not self.running:
            self.on_open(None, None)
            args.Handled = True


def _end_text(report):
    if report is None:
        return u""
    bits = []
    if report.printed:
        bits.append(u"{0} sheet file{1} written".format(
            len(report.printed), u"" if len(report.printed) == 1 else u"s"))
    if report.failed:
        bits.append(u"{0} couldn't be exported".format(len(report.failed)))
    rebuilt = [sr for sr in report.sets if not sr.error]
    if report.sets:
        bits.append(u"{0} of {1} master{2} rebuilt".format(
            len(rebuilt), len(report.sets),
            u"" if len(report.sets) == 1 else u"s"))
    if report.stopped:
        bits.append(u"stopped before the end")
    return (u"; ".join(bits) + u". The full report is in the pyRevit "
            u"output window.") if bits else u""


def _corner(r):
    from System.Windows import CornerRadius
    return CornerRadius(r)
