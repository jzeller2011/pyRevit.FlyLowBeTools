# -*- coding: utf-8 -*-
"""Rename&Dup keyboard hints (ui-standards §5). Pure Python.

The window shows hint(context) bottom-left and shortcut_list() in the "?"
tooltip beside it.
"""

SHORTCUTS = (
    (u"Space", u"tick or untick the selected items"),
    (u"Ctrl or Shift + click", u"select several rows"),
    (u"Up / Down in Copies of each", u"add or take away one copy"),
    (u"Click a selected row's New name, double-click or F2",
     u"type a name in the preview's New column"),
    (u"Enter", u"keep the typed name"),
    (u"Esc", u"cancel typing, or close the window"),
    (u"Ctrl+Z in Revit", u"undo the whole batch afterwards"),
)

_HINTS = {
    "items": u"Space tick selected  ·  Ctrl/Shift+click select several",
    "preview": u"Click again or F2 type a name  ·  "
               u"Ctrl/Shift+click select rows",
    "editing": u"Enter keep  ·  Esc cancel",
    "copies": u"Up/Down change the count  ·  Esc close",
}
_DEFAULT = u"Esc close"


PREVIEW_HELP = (u"To type a name yourself, click a selected row's New name "
                u"(or double-click, or F2); clear it to go back to the "
                u"rules. Click a flagged row to see why here.")


def preview_note(message):
    """Line under the preview: the selected row's reason, else help."""
    if message:
        return u"Why: " + message
    return PREVIEW_HELP


def hint(context):
    """The hint line for where the keyboard focus is now."""
    return _HINTS.get(context, _DEFAULT)


def shortcut_list():
    """Every shortcut, one per line, for the "?" tooltip."""
    return u"\n".join(u"{0}: {1}".format(k, v) for k, v in SHORTCUTS)
