# -*- coding: utf-8 -*-
"""Reopen a WPF window where it was last closed. IronPython (Revit) only.

    from flylow_ui import window_place
    window_place.restore(window, cfg, "window")     # before Show()
    window_place.remember(window, cfg, "window")    # on Closing / Closed
    script.save_config()

`cfg` is a pyRevit config section (script.get_config()). The rules live in
flylow_ui.placement: the saved spot is used when its title bar is on a
connected monitor (shrunk or nudged to fit), else the window opens centred
as its XAML says.
"""
import clr

from System.Windows import (  # noqa: E402
    SystemParameters, WindowStartupLocation, WindowState,
)

from flylow_ui import placement  # noqa: E402


def screens():
    """Work areas of every connected monitor, in WPF units.

    Monitors come from WinForms (Screen.AllScreens, in device pixels) and
    are scaled by the primary monitor's DPI. If WinForms can't load, the
    whole virtual desktop counts as one screen.
    """
    try:
        clr.AddReference("System.Windows.Forms")
        from System.Windows.Forms import Screen
        primary = Screen.PrimaryScreen.Bounds
        scale_x = primary.Width / float(SystemParameters.PrimaryScreenWidth)
        scale_y = primary.Height / float(SystemParameters.PrimaryScreenHeight)
        found = []
        for screen in Screen.AllScreens:
            area = screen.WorkingArea
            found.append((area.Left / scale_x, area.Top / scale_y,
                          area.Width / scale_x, area.Height / scale_y))
        if found:
            return found
    except Exception:
        pass
    return [(SystemParameters.VirtualScreenLeft,
             SystemParameters.VirtualScreenTop,
             SystemParameters.VirtualScreenWidth,
             SystemParameters.VirtualScreenHeight)]


def restore(window, cfg, option, min_size=(0, 0)):
    """Put the window back where it was saved, if that still fits on a
    monitor. Call before Show(). Returns True when it moved."""
    try:
        saved = placement.parse(cfg.get_option(option, u"") or u"")
        spot = placement.place(saved, screens(), min_size)
    except Exception:
        return False
    if spot is None:
        return False
    left, top, width, height, maximized = spot
    window.WindowStartupLocation = WindowStartupLocation.Manual
    window.Left, window.Top = left, top
    window.Width, window.Height = width, height
    if maximized:
        window.WindowState = WindowState.Maximized
    return True


def remember(window, cfg, option):
    """Save the window's normal bounds (and whether it is maximised).
    A minimised window keeps the last saved spot. Call it while the window
    still exists (Closing or Closed); the caller saves the config."""
    try:
        state = window.WindowState
        if state == WindowState.Minimized:
            return
        if state == WindowState.Maximized:
            bounds = window.RestoreBounds
            left, top = bounds.Left, bounds.Top
            width, height = bounds.Width, bounds.Height
        else:
            left, top = window.Left, window.Top
            width, height = window.ActualWidth, window.ActualHeight
        if width <= 0 or height <= 0:
            return
        cfg.set_option(option, placement.format_placement(
            left, top, width, height, state == WindowState.Maximized))
    except Exception:
        pass
