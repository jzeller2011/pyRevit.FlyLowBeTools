# -*- coding: utf-8 -*-
"""Super Align text: button labels, keyboard hints, the "?" list and
status lines (ui-standards section 5, ux-standards section 5). Pure
Python."""

# Button words follow Revit's own Multiple Align: Left, Center, Right,
# Top, Middle, Bottom.
EDGE_LABELS = {
    "left": u"Left", "center": u"Center", "right": u"Right",
    "top": u"Top", "middle": u"Middle", "bottom": u"Bottom",
}
DISTRIBUTE_LABELS = {"x": u"Horizontally", "y": u"Vertically"}

SHORTCUTS = (
    (u"L / C / R", u"align Left, Center, Right"),
    (u"T / M / B", u"align Top, Middle, Bottom"),
    (u"H / V", u"distribute horizontally, vertically"),
    (u"Esc", u"close the palette"),
    (u"Ctrl+Z in Revit", u"undo the last click (one step each)"),
)

HINT = u"LCR TMB align · HV distribute · Esc"


def shortcuts_text():
    """Tooltip of the "?" beside the hint: every shortcut, one per line."""
    return u"\n".join(u"{0}: {1}".format(k, v) for k, v in SHORTCUTS)


def plural(n, word, many=None):
    return u"{0} {1}".format(n, word if n == 1 else (many or word + u"s"))


def action_name(action, arg):
    """"Align left", "Distribute horizontally": also the Revit undo name."""
    if action == "align":
        return u"Align " + EDGE_LABELS[arg].lower()
    return u"Distribute " + DISTRIBUTE_LABELS[arg].lower()


def undo_name(action, arg):
    return u"Super Align - " + action_name(action, arg)


# Why an element was left where it was. Order = order in the status line.
SKIP_REASONS = (
    ("group", u"in a group"),
    ("view", u"not in this view"),
    ("extents", u"no extents in this view"),
    ("failed", u"Revit wouldn't move"),
)
SKIP_TEXT = dict(SKIP_REASONS)

# Hosted elements still move, but only along their host.
HOSTED_NOTE = u"moved only along its host"


def skipped_text(skipped):
    """"1 in a group, 2 not in this view" from {reason: count}."""
    parts = []
    for reason, text in SKIP_REASONS:
        count = skipped.get(reason, 0)
        if count:
            parts.append(u"{0} {1}".format(count, text))
    return u", ".join(parts)


def result(action, arg, moved, skipped, hosted=0, pinned=0):
    """Status line after a run. pinned: pinned elements that stayed put
    (the rest lined up to them)."""
    name = action_name(action, arg)
    if moved:
        text = u"{0}: moved {1}.".format(name, plural(moved, u"element"))
    else:
        text = u"{0}: everything was already in place.".format(name)
    if pinned:
        text += u" {0} stayed put.".format(
            plural(pinned, u"pinned element"))
    if hosted:
        text += u" {0} {1}.".format(
            plural(hosted, u"hosted element"),
            HOSTED_NOTE if hosted == 1 else u"moved only along their hosts")
    count = sum(skipped.values())
    if count:
        text += u" Skipped {0}: {1}.".format(count, skipped_text(skipped))
    return text


START = (u"Select elements in a plan, section, elevation, drafting view "
         u"or sheet, then click a button.")
NO_MODEL = u"Open a model, then select elements to line up."
NO_SELECTION = u"Nothing is selected. Select two or more elements, then " \
               u"click a button."
NEED_TWO = u"Select two or more elements to line up."
NEED_ONE_LINE = u"Select one or more elements, then pick the line."
VIEW_3D = (u"3D views aren't supported yet. Use a plan, section, "
           u"elevation, drafting view or sheet.")
VIEW_OTHER = (u"This view can't be aligned in. Use a plan, section, "
              u"elevation, drafting view or sheet.")
NOTHING_MOVABLE = u"None of the selected elements can be moved here."
PICK_KEY = u"Pick the key object: one of the selected elements. Esc cancels."
PICK_LINE = u"Pick a line, grid, level or reference plane to line up with. " \
            u"Esc cancels."
PICK_CANCELLED = u"Pick cancelled. Nothing moved."
KEY_NONE = u"No key object yet. Click Key object, then pick one."
READ_ONLY = (u"This model can't be changed right now (read-only, or "
             u"another edit is open). Finish it, then try again.")
PROBLEM = (u"Unable to finish. Nothing moved. The pyRevit log has the "
           u"details.")
SELECTED_SKIPPED = u"Selected the skipped elements in Revit."


def key_text(name):
    if not name:
        return KEY_NONE
    return u"Key object: {0}".format(name)

