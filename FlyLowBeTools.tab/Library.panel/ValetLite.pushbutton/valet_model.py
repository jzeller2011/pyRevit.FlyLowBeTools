# -*- coding: utf-8 -*-
"""Valet Lite "This model" mode: the pure-Python parts (no Revit, no WPF), so
pytest can check them under CPython 3. script.py does the Revit and window
work.

- The mode key ("/" unless changed in Settings): toggles this model on and
  off; the search text stays.
- Revit busy (editing a group): when a queued action is too old to run.
- Type labels with how many of each type are placed.
- The keyboard hint line and the "?" shortcut list (docs/ui-standards.md §5).
- Search ranking: whole-word name matches before part-word ones.
"""

MODE_KEY = u"/"
MODEL_KEY = u"This model"          # FamilyItem.lib for families in the model
MODEL_PATH_PREFIX = u"model:"      # rec["path"] for a family in the model


def is_mode_key(text, key=MODE_KEY):
    """True for the keystroke that toggles "This model". It's never typed
    into the search box, so the search text stays as it is."""
    return bool(text) and text == (key or MODE_KEY)


def check_mode_key(text):
    """None if text can be the mode key, else the reason it can't. It must
    be one character that never belongs in a search: not a letter, digit or
    space (those would stop you typing them)."""
    if not text or len(text) != 1:
        return u"Press a single key."
    if text.isalnum():
        return u"Letters and numbers are needed for searching. Pick a symbol such as / \\ ` or ;"
    if text.isspace() or ord(text) < 32:
        return u"Pick a visible symbol such as / \\ ` or ;"
    return None


def clean_mode_key(saved):
    """The saved setting, or "/" if it's missing or no longer allowed."""
    return saved if check_mode_key(saved) is None else MODE_KEY


# ---------------------------------------------------------------------------
# Revit busy. Revit runs no add-in code while you edit a group (or another
# edit mode), so Valet's queued actions wait until you finish. Reading the
# model can wait; placing or selecting would surprise you later, so those
# are dropped once they're older than this.
# ---------------------------------------------------------------------------
BUSY_AFTER_S = 1.5      # no answer from Revit after this long: say why
ACTION_MAX_AGE_S = 5.0  # a place/select request older than this is dropped

BUSY_TEXT = (u"Revit isn't taking requests right now. If you're editing a group, "
             u"click Finish (or Cancel) first, then try again.")


def is_stale(queued_at, now, max_age=ACTION_MAX_AGE_S):
    """True when a queued action is too old to run. max_age None never expires."""
    if max_age is None:
        return False
    return (now - queued_at) > max_age


def model_path(unique_id):
    return MODEL_PATH_PREFIX + (unique_id or u"")


def is_model_path(path):
    return (path or u"").startswith(MODEL_PATH_PREFIX)


def unique_id_of(path):
    return path[len(MODEL_PATH_PREFIX):] if is_model_path(path) else None


def placed_text(count):
    if not count:
        return u"not placed"
    return u"1 placed" if count == 1 else u"{0:,} placed".format(count)


def type_label(name, count=None):
    """What the types list shows. count None means a library family (no
    count shown)."""
    if count is None:
        return name
    return u"{0}   ({1})".format(name, placed_text(count))


def family_summary(type_counts):
    """Details-pane line for a family in the model, from {type: count}."""
    n_types = len(type_counts)
    total = sum(type_counts.values())
    types = u"1 type" if n_types == 1 else u"{0} types".format(n_types)
    return u"{0}, {1}".format(types, placed_text(total))


# ---------------------------------------------------------------------------
# Keyboard hints (bottom-left of the status bar, plus the "?" tooltip)
# ---------------------------------------------------------------------------
def shortcuts(key=MODE_KEY):
    """Every shortcut as (keys, action), with the chosen mode key."""
    return (
        (u"Just type", u"search, from anywhere in the window"),
        (key, u"switch between your libraries and this model (keeps the search; change the key in Settings)"),
        (u"Esc", u"clear the search, or close the window when it's empty"),
        (u"Enter", u"place the picked type (library families load first)"),
        (u"Double-click a tile", u"same as Enter"),
        (u"Ctrl or Shift + click", u"pick several types"),
    )


SHORTCUTS = shortcuts()

_HINTS = {
    "library": u"Type to search  ·  {k} this model  ·  Enter load + place  ·  Esc clear",
    "model": u"Type to search  ·  {k} back to libraries  ·  Enter place  ·  Esc close",
    "model_search": u"Enter place  ·  {k} back to libraries  ·  Esc clear",
}


def empty_text(model_mode, total, searching, filtered_by_category, model_name=None,
               key=MODE_KEY):
    """What the empty tile area says (UX standards §5: say why it's empty
    and what to do). total: families before search and category filters."""
    if total and (searching or filtered_by_category):
        what = []
        if searching:
            what.append(u"clear the search (Esc)")
        if filtered_by_category:
            what.append(u"pick All categories")
        return u"No families match. Try other words, or " + u" or ".join(what) + u"."
    if model_mode:
        return (u"No loadable families in {0}. Press {1} to go back to your "
                u"libraries.").format(model_name or u"this model", key or MODE_KEY)
    return (u"No families here yet. If the libraries are still being read, "
            u"families appear as they're found. Otherwise add a library "
            u"folder in Settings...")


def hint(context, key=MODE_KEY):
    """The hint line for the current mode: "library", "model" or
    "model_search" (in the model with search text)."""
    return _HINTS.get(context, _HINTS["library"]).format(k=key)


def shortcut_list(key=MODE_KEY):
    """Every shortcut, one per line, for the "?" tooltip."""
    return u"\n".join(u"{0}: {1}".format(k, v) for k, v in shortcuts(key))


# ---------------------------------------------------------------------------
# Search ranking: whole-word name matches before part-word ones
# ---------------------------------------------------------------------------
# Tiers for one search word against a family name (lower comes first):
#   1 the name starts with the word        "Gate - Fence"
#   2 the whole word, anywhere             "Covrit-Gate"
#   3 the start of a word                  "Gateway Arch"
#   4 anywhere inside a word               "Corrugated Panel"
#   5 not in the name (it matched the category, folder, OmniClass or a type)
# Letters and digits make up words; anything else (space, - _ . ( ) etc.)
# is a boundary.
NOT_IN_NAME = 5


def _is_word_char(ch):
    return ch.isalnum()


def word_tier(word, name):
    """The best tier (1 to 5, see above) for one lowercase search word in a
    lowercase family name."""
    if not word:
        return NOT_IN_NAME
    best = NOT_IN_NAME
    n = len(word)
    i = name.find(word)
    while i != -1:
        starts = i == 0 or not _is_word_char(name[i - 1])
        end = i + n
        ends = end >= len(name) or not _is_word_char(name[end])
        if starts and ends:
            tier = 1 if i == 0 else 2
        elif starts:
            tier = 3
        else:
            tier = 4
        if tier < best:
            best = tier
            if best == 1:
                break
        i = name.find(word, i + 1)
    return best


def rank_key(words, name):
    """Sort key for a family that matched every search word: the sum of
    each word's tier, then the name A to Z. words and name in lowercase.
    With one word this is exactly tier, then A to Z."""
    return (sum(word_tier(w, name) for w in words), name)
