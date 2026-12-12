# -*- coding: utf-8 -*-
"""ColorSchemeCopy window hints and report text (ui-standards §5). Pure
Python.

The window only uses Enter and Esc (and Space on a focused tick box), so
it shows the hint line bottom-left and no "?" list.
"""

WINDOW_HINT = u"Enter copy  ·  Esc cancel"

MODE_TEXT = {
    "replace": u"Replace: each target ends up with exactly the source's "
               u"entries. Values in use in the model stay listed (Revit "
               u"always keeps those), with their colours unchanged unless "
               u"the source has them too.",
    "merge": u"Merge: adds the source's values each target is missing and "
             u"gives values both have the source's colour, pattern and "
             u"visibility. Nothing is removed.",
}


def plural(n, word, many=None):
    return u"{0} {1}".format(n, word if n == 1 else (many or word + u"s"))


def source_text(title, parameter, count, by_range=False):
    """One line describing the picked source scheme."""
    if by_range:
        return (u"This scheme is By range. v0.1 copies By value schemes "
                u"only.")
    return u"Title “{0}”  ·  Color by {1}  ·  {2}".format(
        title, parameter, plural(count, u"entry", u"entries"))


def target_line(label, result):
    """One report line for a target group.

    result: {"status": "created" | "updated" | "skipped" | "failed",
             "name", "reason", and for created/updated the counts from
             entries.plan plus "parameter_changed"}.
    """
    status = result["status"]
    if status in ("skipped", "failed"):
        return u"{0}: {1} ({2}).".format(
            label, u"skipped" if status == "skipped" else u"unable to copy",
            result.get("reason") or u"see details")
    parts = []
    for key, word in (("added", u"added"), ("updated", u"recoloured"),
                      ("removed", u"removed")):
        if result.get(key):
            parts.append(u"{0} {1}".format(result[key], word))
    if not parts:
        parts.append(u"no entry changes")
    text = u"{0}: {1} “{2}”, {3}".format(
        label, u"created" if status == "created" else u"updated",
        result["name"], u", ".join(parts))
    extra = []
    if result.get("kept_in_use"):
        extra.append(u"{0} in use kept".format(
            plural(result["kept_in_use"], u"value")))
    if result.get("kept"):
        extra.append(u"{0} kept".format(
            plural(result["kept"], u"other value")))
    if extra:
        text += u"; " + u", ".join(extra)
    return text + u"."


def summary(results):
    """Report lines: one per target, then the undo note.

    results: [(label, result)] in target order.
    """
    lines = [target_line(label, result) for label, result in results]
    if any(r["status"] in ("created", "updated") for _, r in results):
        lines.append(u"Ctrl+Z undoes the whole copy.")
    return lines


def problems_text(problems, runnable):
    """Prompt shown before a run when some targets can't be done.

    problems: [(label, reason)]; runnable: how many targets can go ahead.
    """
    lines = [u"{0}: {1}".format(label, reason) for label, reason in problems]
    if runnable:
        lines.append(u"")
        lines.append(u"Copy to the other {0} anyway?".format(
            plural(runnable, u"target")))
    return u"\n".join(lines)


def copy_others_label(runnable):
    """Button that goes ahead with the targets that can be done."""
    return u"Copy to {0}".format(plural(runnable, u"target"))


UNEXPECTED = (u"There was a problem copying the scheme, so nothing was "
              u"changed. Try again; the details below show where it "
              u"stopped.")
