# -*- coding: utf-8 -*-
"""The Super Align palette. IronPython (Revit) only.

Modeless: it stays open beside the model. Every button hands a request to
app.py, which runs it in Revit's API context through an ExternalEvent and
calls show_result() with the status line.
"""
import os

import clr
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")
clr.AddReference("WindowsBase")

from System.Windows import Visibility, WindowState  # noqa: E402
from System.Windows.Input import Key, Keyboard  # noqa: E402

from pyrevit import forms  # noqa: E402

from flylow_superalign import APP_NAME, __version__, hints, \
    placement  # noqa: E402
from flylow_ui import theme, window_place  # noqa: E402

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "window.xaml")

ALIGN_KEYS = {Key.L: "left", Key.C: "center", Key.R: "right",
              Key.T: "top", Key.M: "middle", Key.B: "bottom"}
DISTRIBUTE_KEYS = {Key.H: "x", Key.V: "y"}
MODES = ("selection", "key", "line")
MIN_SIZE = (262, 150)
MARGIN = (12, 36)     # in from Revit's left edge, up from its bottom edge
                      # (clear of the status bar)


def _dips(extents):
    """Revit's window rectangle from screen pixels to WPF units, using
    the primary monitor's scale (as flylow_ui.window_place does)."""
    if extents is None:
        return None
    try:
        clr.AddReference("System.Windows.Forms")
        from System.Windows import SystemParameters
        from System.Windows.Forms import Screen
        scale = Screen.PrimaryScreen.Bounds.Width / \
            float(SystemParameters.PrimaryScreenWidth)
    except Exception:
        scale = 1.0
    left, top, right, bottom = extents
    return (left / scale, top / scale, right / scale, bottom / scale)


class SuperAlignWindow(forms.WPFWindow):

    def __init__(self, cfg, save_cfg, send, revit_extents=None):
        """cfg: pyRevit config section; save_cfg(): writes it; send(req):
        queues a request dict for Revit (app.py); revit_extents: Revit's
        main window (left, top, right, bottom) in screen pixels, to open
        in its bottom-left corner."""
        forms.WPFWindow.__init__(self, XAML, handle_esc=False)
        theme.load_styles(self)
        theme.apply(self, theme.revit_theme())
        self.Title = u"{0}  v{1}".format(APP_NAME, __version__)
        self.cfg = cfg
        self.save_cfg = save_cfg
        self.send = send
        self.closed = False
        self.key = None             # (id int, description) of the key object
        self.skipped_ids = []

        buttons = (
            (self.AlignLeft, "align", "left"),
            (self.AlignCenter, "align", "center"),
            (self.AlignRight, "align", "right"),
            (self.AlignTop, "align", "top"),
            (self.AlignMiddle, "align", "middle"),
            (self.AlignBottom, "align", "bottom"),
            (self.DistributeX, "distribute", "x"),
            (self.DistributeY, "distribute", "y"),
        )
        for button, action, arg in buttons:
            button.Click += self._clicker(action, arg)

        mode = cfg.get_option("mode", u"selection")
        {"key": self.ModeKey, "line": self.ModeLine}.get(
            mode, self.ModeSelection).IsChecked = True
        for radio in (self.ModeSelection, self.ModeKey, self.ModeLine):
            radio.Checked += self._on_option
        self.ModeKey.Click += self._on_key_mode
        self.PickKeyButton.Click += self._on_pick_key
        self.SelectSkippedButton.Click += self._on_select_skipped

        self.HintText.Text = hints.HINT
        self.HelpMark.ToolTip = hints.shortcuts_text()
        self.StatusText.Text = hints.START
        self.PreviewKeyDown += self._on_key
        self.Closed += self._on_closed
        self._place(revit_extents)
        self._refresh()

    # ----- options --------------------------------------------------------------

    @property
    def mode(self):
        if self.ModeKey.IsChecked:
            return "key"
        if self.ModeLine.IsChecked:
            return "line"
        return "selection"

    def _refresh(self):
        keyed = self.mode == "key"
        self.KeyRow.Visibility = Visibility.Visible if keyed else \
            Visibility.Collapsed
        self.KeyText.Text = hints.key_text(self.key[1] if self.key else None)
        self.SelectSkippedButton.Visibility = Visibility.Visible if \
            self.skipped_ids else Visibility.Collapsed

    def _save_options(self):
        self.cfg.set_option("mode", self.mode)
        self.save_cfg()

    def _on_option(self, sender, args):
        self._refresh()
        self._save_options()

    # ----- requests -------------------------------------------------------------

    def _request(self, action, arg=None):
        self.StatusText.Text = u"Working…"
        self.send({
            "action": action, "arg": arg, "mode": self.mode,
            "key": self.key[0] if self.key else None,
            "ids": list(self.skipped_ids),
        })

    def _clicker(self, action, arg):
        def click(sender, args):
            self._request(action, arg)
        return click

    def _on_key_mode(self, sender, args):
        if self.key is None:
            self._request("pick_key")

    def _on_pick_key(self, sender, args):
        self._request("pick_key")

    def _on_select_skipped(self, sender, args):
        if self.skipped_ids:
            self._request("select")

    def show_result(self, status, skipped_ids=None, key=None):
        """From app.py after a request ran. key: a new (id, name)."""
        if self.closed:
            return
        self.StatusText.Text = status
        if skipped_ids is not None:
            self.skipped_ids = list(skipped_ids)
        if key is not None:
            self.key = key
        self._refresh()

    # ----- placement ------------------------------------------------------------

    def _place(self, revit_extents):
        """Open small in the bottom-left corner of Revit's window, out of
        the way (Aaron, 2026-12-11). The size the user left it at is
        remembered; the spot isn't, so it always comes back there."""
        width, height = placement.parse_size(
            self.cfg.get_option("size", u"") or u"", MIN_SIZE)
        if width:
            self.Width, self.Height = width, height
        left, top = placement.bottom_left(
            _dips(revit_extents), window_place.screens(),
            (self.Width, self.Height), MARGIN)
        self.Left, self.Top = left, top

    # ----- keys and window --------------------------------------------------------

    def _on_key(self, sender, args):
        key = args.Key
        if key == Key.Escape:
            self.Close()            # Esc closes (UX standards §4)
            args.Handled = True
            return
        if Keyboard.Modifiers:
            return
        if key in ALIGN_KEYS:
            self._request("align", ALIGN_KEYS[key])
        elif key in DISTRIBUTE_KEYS:
            self._request("distribute", DISTRIBUTE_KEYS[key])
        else:
            return
        args.Handled = True

    def bring_up(self):
        if self.WindowState == WindowState.Minimized:
            self.WindowState = WindowState.Normal
        try:
            theme.apply(self, theme.revit_theme())
        except Exception:
            pass
        self.Activate()

    def _on_closed(self, sender, args):
        self.closed = True
        if self.WindowState == WindowState.Normal:
            self.cfg.set_option("size", placement.format_size(
                self.ActualWidth, self.ActualHeight))
        self._save_options()
