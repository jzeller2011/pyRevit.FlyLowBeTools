# -*- coding: utf-8 -*-
"""Reopen Print Set windows where they were closed (UX standards §4).
IronPython only: wraps flylow_ui.window_place with this tool's config.

    placing.track(window, "print_window", (720, 460))
"""
from flylow_printset import CONFIG_SECTION


def _cfg():
    from pyrevit import script
    return script.get_config(CONFIG_SECTION)


def track(window, option, min_size=(0, 0), when=None):
    """Restore the saved spot now (call before Show) and save it when
    the window closes. `when()`: save only while it returns True."""
    try:
        from flylow_ui import window_place
        cfg = _cfg()
        window_place.restore(window, cfg, option, min_size)
    except Exception:
        return

    def save(sender, args):
        if getattr(args, "Cancel", False) or (when and not when()):
            return
        try:
            window_place.remember(window, cfg, option)
            from pyrevit import script
            script.save_config()
        except Exception:
            pass
    window.Closing += save
