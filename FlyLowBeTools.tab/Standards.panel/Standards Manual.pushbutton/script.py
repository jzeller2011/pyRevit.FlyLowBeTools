# -*- coding: utf-8 -*-
"""Standards Manual: browse and search the firm manual beside Revit.

Click: open the viewer. Shift-click: settings (manual folder, pictures).
"""
from flylow_manual.app import run


def _shift_clicked():
    try:
        from pyrevit import EXEC_PARAMS
        return bool(EXEC_PARAMS.config_mode)
    except Exception:
        return bool(globals().get("__shiftclick__", False))


run(__revit__, _shift_clicked())  # noqa: F821 - provided by pyRevit
