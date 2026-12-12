# -*- coding: utf-8 -*-
"""Which material goes in which list, search, and saved favourites.
Pure Python.

A material record is a dict: {"name": unicode, ...}; only "name" is used
here. Revit material names are unique in a model, so the name is the key
everywhere (favourites are saved by name so they carry across projects).
"""
import json
import re

FAVORITES = u"favorites"
USED = u"used"
UNUSED = u"unused"
SECTIONS = (FAVORITES, USED, UNUSED)

SECTION_TITLES = {
    FAVORITES: u"Favorites",
    USED: u"Used in model",
    UNUSED: u"Loaded but unused",
}

# Loaded-but-unused starts collapsed: it is mostly materials brought in by
# families that were loaded but never placed.
START_EXPANDED = {FAVORITES: True, USED: True, UNUSED: False}


def load_expanded(text):
    """{section: open?} from the saved "expanded" option: a comma list of
    the open sections. Nothing saved yet gives START_EXPANDED."""
    if text is None or not u"{0}".format(text).strip():
        return dict(START_EXPANDED)
    if u"{0}".format(text).strip() == u"-":
        return dict((key, False) for key in SECTIONS)
    open_keys = set(p.strip() for p in u"{0}".format(text).split(u","))
    return dict((key, key in open_keys) for key in SECTIONS)


def dump_expanded(state):
    """The saved form of {section: open?}. "-" means every list closed
    (an empty option reads as "never saved")."""
    keys = [key for key in SECTIONS if state.get(key)]
    return u",".join(keys) if keys else u"-"

try:
    _text = unicode  # noqa: F821 - IronPython 2.7
except NameError:  # CPython 3
    _text = str

_DIGITS = re.compile(r"(\d+)")


def sort_key(name):
    """Case-insensitive natural order, so "Wood 2" sorts before "Wood 10"."""
    parts = _DIGITS.split(name.lower())
    return [(0, int(p), u"") if p.isdigit() else (1, 0, p) for p in parts]


def sorted_names(names):
    return sorted(names, key=sort_key)


def split_materials(names, used_names):
    """(used, unused): every material name in the model, split by whether
    a placed element uses it. Both sorted. Names in used_names that are
    not materials in the model (a stale takeoff row, a header) are
    ignored."""
    all_names = set(names)
    used = set(n for n in used_names if n in all_names)
    return sorted_names(used), sorted_names(all_names - used)


def favorite_rows(favorites, names):
    """[(name, in_model)] for the Favorites list: the ones in this model
    first, then the rest (still shown, so a favourite isn't lost in a
    project that doesn't have it), each part sorted."""
    present = set(names)
    seen = set()
    here, away = [], []
    for name in favorites:
        if name in seen:
            continue
        seen.add(name)
        (here if name in present else away).append(name)
    return ([(n, True) for n in sorted_names(here)]
            + [(n, False) for n in sorted_names(away)])


def query_words(query):
    """Lower-case words of a search box entry."""
    return [w for w in (query or u"").lower().split() if w]


def matches(name, words):
    """True when every search word appears somewhere in the name (any
    order, any case). No words matches everything."""
    low = name.lower()
    return all(w in low for w in words)


def toggle(favorites, name):
    """New favourites list with name added (at the end) or removed."""
    if name in favorites:
        return [n for n in favorites if n != name]
    return list(favorites) + [name]


def load_favorites(text):
    """Favourites from the saved setting (a JSON list of names). Anything
    unreadable gives an empty list rather than an error."""
    if not text:
        return []
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    out = []
    for item in data:
        if isinstance(item, _text) or isinstance(item, str):
            if item and item not in out:
                out.append(item)
    return out


def dump_favorites(favorites):
    return json.dumps(list(favorites))
