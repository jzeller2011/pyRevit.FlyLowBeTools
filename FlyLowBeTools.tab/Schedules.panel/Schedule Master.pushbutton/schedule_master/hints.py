# -*- coding: utf-8 -*-
"""Keyboard hints for the status bar. Pure Python.

The window shows the hint for what's selected in the bottom-left corner,
and the full list in the "?" tooltip, so shortcuts stay discoverable.
"""

# Context -> short hint ("Key action" pairs joined by " · ").
HINTS = {
    "none": u"Click a cell to start · Ctrl+S save · F5 refresh",
    "cells": u"Del clear · Ctrl+C/V copy/paste · Ctrl+D fill down · "
             u"Ctrl+Z undo",
    "rows": u"Del delete rows · Ctrl+Z undo · Double-click header: show "
            u"in Revit",
    "deleted": u"Del restore rows · Ctrl+Z undo · Ctrl+S save deletes them",
    "editing": u"Enter commit · Esc cancel · Tab next cell",
}

# Every shortcut, for the "?" tooltip: (keys, what it does).
SHORTCUTS = [
    (u"Type / F2", u"Edit the selected cell"),
    (u"Enter / Esc", u"Commit / cancel a cell edit"),
    (u"Ctrl+C / Ctrl+V", u"Copy / paste (works with Excel)"),
    (u"Ctrl+D / Ctrl+R", u"Fill down / fill right"),
    (u"Drag the corner square", u"Fill as Excel does (Ctrl: copy vs series)"),
    (u"Alt+Down while editing", u"Open the cell's dropdown list"),
    (u"Click a checkbox / Space", u"Tick or untick Yes/No cells (Space: "
                                  u"every selected one)"),
    (u"Del on cells", u"Clear text cells"),
    (u"Row header click", u"Select whole rows (Shift/Ctrl for more)"),
    (u"Del on whole rows", u"Mark rows for deletion (again: restore)"),
    (u"Ctrl+Z / Ctrl+Y", u"Undo / redo (edits and deletions)"),
    (u"Double-click row header", u"Select and zoom to the element in Revit"),
    (u"Ctrl+S", u"Review and save (Save & Update)"),
    (u"F5", u"Refresh from the model, keeping your edits"),
    (u"Del in the Workspace list", u"Delete a saved workspace"),
    (u"Click a dropdown entry", u"Open it (schedule, category or workspace)"),
    (u"Enter in a filter's value box", u"Add the filter (Builder)"),
    (u"Drag a column header", u"Move the column (dragging its field in the "
                              u"pane does the same; Builder: Save "
                              u"workspace keeps it)"),
    (u"Click a column header", u"Sort the rows by it (again: reverse)"),
    (u"Click a pane heading", u"Fold or unfold that section"),
    (u"Drag a field in Columns / In schedule", u"Move that column (the "
                                               u"grid follows)"),
    (u"Alt+Up / Alt+Down on a field", u"Move that column left / right"),
]


def context(editing, has_selection, whole_rows, all_deleted):
    """Which hint to show."""
    if editing:
        return "editing"
    if not has_selection:
        return "none"
    if whole_rows:
        return "deleted" if all_deleted else "rows"
    return "cells"


def hint(name):
    return HINTS[name]


def shortcut_text():
    """The "?" tooltip: one shortcut per line."""
    return u"\n".join(u"{0}: {1}".format(keys, action)
                      for keys, action in SHORTCUTS)
