# -*- coding: utf-8 -*-
"""Session helpers for the FlyLow > Update & Reload button.

A reload clears pyRevit's script engines, so a FlyLowBeTools window that
stays open across it (Valet Lite, Schedule Master) is left with dead
handlers (MatList too), and Schedule Master would lose unsaved edits. Those tools put
their open window in an AppDomain slot; Reload checks the slots and waits
until the windows are closed.

Pure Python apart from the default AppDomain lookup, so pytest runs it.
"""

__version__ = "1.2.1"

APP_NAME = "Update & Reload"

VALET_LITE_SLOT = "ValetLite.MainWindow"
SCHEDULE_MASTER_SLOT = "FlyLowBeTools.ScheduleMaster.MainWindow"
MATLIST_SLOT = "FlyLowBeTools.MatList.window"   # flylow_matlist.app

# Modeless windows that must be closed before a reload, in display order.
# Modal windows (Rename&Dup, NoMoreCopy1's box) block the ribbon anyway.
WINDOWS = (
    ("Valet Lite", VALET_LITE_SLOT),
    ("Schedule Master", SCHEDULE_MASTER_SLOT),
    ("MatList", MATLIST_SLOT),
)


def _appdomain_get():
    from System import AppDomain
    return AppDomain.CurrentDomain.GetData


def open_windows(get_data=None):
    """Names of the FlyLowBeTools windows that are open right now."""
    if get_data is None:
        get_data = _appdomain_get()
    names = []
    for name, slot in WINDOWS:
        try:
            window = get_data(slot)
            if window is not None and window.IsLoaded:
                names.append(name)
        except Exception:
            # A window from an engine that's already gone: treat as closed.
            pass
    return names


def blocking_message(names):
    """What to tell the user when windows are open, or None if none are."""
    if not names:
        return None
    if len(names) == 1:
        listed = names[0]
        verb = "is"
        pronoun = "it"
    else:
        listed = ", ".join(names[:-1]) + " and " + names[-1]
        verb = "are"
        pronoun = "them"
    return (u"{0} {1} open. Close {2} first (save any edits), then click "
            u"Update & Reload again.".format(listed, verb, pronoun))
