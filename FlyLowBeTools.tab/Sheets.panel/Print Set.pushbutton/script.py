# -*- coding: utf-8 -*-
"""Print Set: print an issuance and update the master sets.

Click: the print window. Shift-click: settings.
"""
from flylow_printset.app import run


def _shift_clicked():
    try:
        from pyrevit import EXEC_PARAMS
        return bool(EXEC_PARAMS.config_mode)
    except Exception:
        return bool(globals().get("__shiftclick__", False))


run(__revit__, _shift_clicked())  # noqa: F821 - provided by pyRevit
