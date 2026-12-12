# -*- coding: utf-8 -*-
"""Area Boundaries keyboard hints and prompts (ui-standards §5). Pure Python.

The opening window only uses Enter and Esc, so it shows the hint line
bottom-left and no "?" list.
"""

WINDOW_HINT = u"Enter run  ·  Esc cancel"
PICK_PROMPT = u"Click inside a space  ·  Esc to finish"


def plural(n, word, many=None):
    return u"{0} {1}".format(n, word if n == 1 else (many or word + u"s"))


def summary(counts):
    """Report lines from a run's counts dict."""
    lines = [
        u"Placed {0}{1}.".format(
            plural(counts.get("areas", 0), u"area"),
            u", {0} tagged".format(counts["tags"]) if counts.get("tags")
            else u""),
        u"Added {0}; skipped {1} already drawn.".format(
            plural(counts.get("lines", 0), u"boundary line"),
            counts.get("lines_skipped", 0)),
    ]
    extra = []
    if counts.get("areas_existing"):
        extra.append(u"{0} already had an area".format(
            plural(counts["areas_existing"], u"space")))
    if counts.get("not_enclosed"):
        extra.append(u"{0} not enclosed".format(
            plural(counts["not_enclosed"], u"click")))
    if counts.get("failed"):
        extra.append(u"{0} didn't work (see details)".format(
            plural(counts["failed"], u"space")))
    if extra:
        lines.append(u"; ".join(extra).capitalize() + u".")
    lines.append(u"Ctrl+Z undoes the whole run.")
    return lines
