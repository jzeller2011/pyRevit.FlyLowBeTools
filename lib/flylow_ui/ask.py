# -*- coding: utf-8 -*-
"""Questions whose buttons name what happens. IronPython (Revit) only.

    from flylow_ui.ask import ask
    if ask(u"Delete the saved layout “A”?", u"Delete layout",
           u"Keep it", title=u"Tab Layouts - Delete layout"):
        ...

UX standards §6: confirmations name the outcome, never Yes/No or
OK/Cancel. Closing the box (Esc or the X) counts as the keep answer.
"""


def ask(message, do_label, keep_label, title=None, warn=False):
    """True when the user picks do_label."""
    from pyrevit import forms
    return forms.alert(message, title=title, warn_icon=warn,
                       options=[do_label, keep_label]) == do_label
