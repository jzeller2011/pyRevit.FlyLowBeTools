# -*- coding: utf-8 -*-
"""Tab Layouts window hints and report text (ui-standards §5). Pure
Python."""
from flylow_tablayouts.layout import plural

SAVE_HINT = u"Enter save  ·  Esc cancel"

LOAD_HINT = u"Enter load  ·  Del delete  ·  Esc cancel"
LOAD_KEYS = u"\n".join([
    u"Enter  load the selected layout",
    u"Double-click  load the layout clicked",
    u"Del  delete the selected layout",
    u"Esc  close without loading",
])

CLOSE_TEXT = {
    True: u"Tabs from this project that aren't in the layout are closed.",
    False: u"Tabs you have open stay open, as extra tabs beside the "
           u"layout's.",
}

NO_LAYOUTS = (u"No saved tab layouts for this project yet. Use Save "
              u"Layout first.")


def save_summary(description, unmatched):
    """What will be saved, and any tabs that couldn't be told apart."""
    text = description
    if unmatched:
        text += (u"\n{0} couldn't be matched to a view, so the layout keeps "
                 u"their views but not where they sit: {1}").format(
            plural(len(unmatched), u"tab"), u", ".join(unmatched))
    return text


def delete_question(name):
    """Asked before a saved layout is deleted (it can't be undone)."""
    return (u"Delete the saved layout “{0}”? This can't be undone. Your "
            u"open tabs aren't touched.").format(name)


def replace_note(name):
    return u"Replaces the saved layout “{0}”.".format(name)


def load_report(opened, missing, arranged, fallback, closed):
    """Lines for the message after a load. arranged: False when the tab
    groups and floating windows couldn't be rebuilt; fallback: name of
    the Revit command used instead (or None)."""
    lines = [u"Opened {0}.".format(plural(opened, u"view"))]
    if closed:
        lines.append(u"Closed {0}.".format(plural(closed, u"other tab")))
    if missing:
        lines.append(u"{0} no longer in the model: {1}".format(
            plural(len(missing), u"view is", u"views are"),
            u", ".join(missing)))
    if not arranged:
        if fallback:
            lines.append(u"The exact tab groups couldn't be rebuilt, so "
                         u"Revit's {0} was used instead.".format(fallback))
        else:
            lines.append(u"The exact tab groups couldn't be rebuilt; the "
                         u"views are open as tabs.")
    return lines
