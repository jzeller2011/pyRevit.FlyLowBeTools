# -*- coding: utf-8 -*-
"""MatList window text: keyboard hints, the "?" list and status lines
(ui-standards section 5). Pure Python."""

SEARCH_PLACEHOLDER = u"Type anywhere to search"

SHORTCUTS = (
    (u"Type", u"search material names"),
    (u"Up / Down", u"move through the list"),
    (u"Enter or Ctrl+C", u"copy the highlighted name"),
    (u"Ctrl+D", u"star or unstar the highlighted name"),
    (u"Esc", u"clear the search, or close the panel when it's empty"),
    (u"F5", u"scan the model again"),
    (u"Click a name", u"copy it"),
    (u"Click the star", u"star or unstar"),
    (u"Click a list's header", u"show or hide that list"),
)

HINT_IDLE = u"Click a name to copy  ·  Ctrl+D star  ·  F5 refresh  ·  " \
            u"Esc close"
HINT_SEARCH = u"Enter copy  ·  Up/Down move  ·  Esc clear"


def shortcuts_text():
    """Tooltip of the "?" beside the hint: every shortcut, one per line."""
    return u"\n".join(u"{0}: {1}".format(k, v) for k, v in SHORTCUTS)


def hint(searching):
    return HINT_SEARCH if searching else HINT_IDLE


def plural(n, word, many=None):
    return u"{0} {1}".format(n, word if n == 1 else (many or word + u"s"))


def header(title, shown, total, searching):
    """Section header: "Used in model (12)", or "(3 of 12)" while a search
    hides some."""
    if searching and shown != total:
        return u"{0}  ({1} of {2})".format(title, shown, total)
    return u"{0}  ({1})".format(title, total)


def copied(name):
    return u"Copied “{0}”".format(name)


def scanned(doc_title, used, unused, approximate=False):
    text = u"{0}: {1} used, {2} loaded but unused".format(
        doc_title, used, unused)
    if approximate:
        text += u" (used list read from element materials; the takeoff " \
                u"couldn't run)"
    return text


def preview_note(has_path, found, file_name):
    """Line under the preview."""
    if found:
        return file_name
    if has_path:
        return u"Image not found: {0}. Showing the colour.".format(file_name)
    return u"No image in the appearance. Showing the colour."


NOT_IN_MODEL = u"Not in this model"

SCAN_PROBLEM = (u"Unable to scan this model. Press Refresh to try again; "
                u"the pyRevit log has the details.")

# What an open list says when it has nothing to show (UX standards §5:
# say why it's empty and what to do).
NO_MATCHES = u"No names match the search. Esc clears it."
EMPTY = {
    u"favorites": u"No favourites yet. Click the star beside a name to "
                  u"keep it here.",
    u"used": u"No placed element uses a material yet. Press Refresh "
             u"after placing some.",
    u"unused": u"Every loaded material is used in the model.",
}


def empty_text(key, searching, has_rows):
    """Text for an open list with no visible rows."""
    if searching and has_rows:
        return NO_MATCHES
    return EMPTY[key]
