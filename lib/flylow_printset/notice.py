# -*- coding: utf-8 -*-
"""Print Set messages as Revit TaskDialogs (UX standards §4, §6).
IronPython only.

    notice.tell(u"Nothing Exported", u"...", warn=True)
    if notice.ask(u"Replace Sheet Set", u"Replace ...?",
                  u"Replace sheet set", u"Keep it"):
        ...

Titles read "Print Set - <short title>". ask() buttons name the
outcome; Esc or the X counts as the keep answer.
"""
from flylow_printset import TOOL_NAME


def _dialog(short, text, warn):
    from Autodesk.Revit.UI import TaskDialog, TaskDialogIcon
    td = TaskDialog(u"{0} - {1}".format(TOOL_NAME, short))
    lines = (text or u"").split(u"\n", 1)
    td.MainInstruction = lines[0]
    if len(lines) > 1 and lines[1].strip():
        td.MainContent = lines[1].strip()
    if warn:
        td.MainIcon = TaskDialogIcon.TaskDialogIconWarning
    return td


def tell(short, text, warn=False):
    from Autodesk.Revit.UI import TaskDialogCommonButtons, TaskDialogResult
    td = _dialog(short, text, warn)
    td.CommonButtons = TaskDialogCommonButtons.Close
    td.DefaultButton = TaskDialogResult.Close
    td.Show()


def ask(short, text, do_label, keep_label, warn=False):
    """True when the user picks do_label."""
    from Autodesk.Revit.UI import (TaskDialogCommandLinkId,
                                   TaskDialogResult)
    td = _dialog(short, text, warn)
    td.AddCommandLink(TaskDialogCommandLinkId.CommandLink1, do_label)
    td.AddCommandLink(TaskDialogCommandLinkId.CommandLink2, keep_label)
    td.AllowCancellation = True
    td.DefaultButton = TaskDialogResult.CommandLink2
    return td.Show() == TaskDialogResult.CommandLink1
