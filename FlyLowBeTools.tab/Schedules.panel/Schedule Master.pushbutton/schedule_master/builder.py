# -*- coding: utf-8 -*-
"""Builder mode: list every element of a category inside Schedule Master,
and save setups as workspaces. Pure Python, 2/3 compatible.

In Builder the window has two dropdowns (agreed with Aaron 2026-12-10):
Category (every category a schedule can be made for; picking one lists its
elements) and Workspace (optional: every saved setup, the main way to switch
between QA/QC checks). A workspace is a category, the parameters to show
and the tool's own filters. Nothing about it is ever stored in the model.
(The code calls the on-screen setup a "view" and saved ones "views".)
Workspaces live in
one JSON file per user, so they follow the user across projects and stay
personal (in case of a firm rollout):

    %APPDATA%\\pyRevit\\FlyLowBeTools\\schedule_master_views.json
    {"version": 1, "views": {name: view dict}}

Parameters are saved by reference, not by element id, because ids differ
between projects: a built-in parameter by its (negative, stable) id, a
shared parameter by its GUID, a project or family parameter by its name.
Each reference also says instance or type.

"Make Revit schedule" turns the current fields and filters into a real
schedule, only when pressed.
"""
import io
import json
import os
import re

from schedule_master import values as V

VERSION = 1
FILE_NAME = "schedule_master_views.json"

# The window's two modes.
MODE_SCHEDULES = "schedules"
MODE_BUILDER = "builder"


# TableModel.schedule_id of a builder view (one per category).
TOKEN_PREFIX = u"builder:"

# A Revit schedule takes at most 8 filters (ScheduleDefinition.SetFilters).
REVIT_FILTER_LIMIT = 8

# Filter operators, in the order the Add filter list shows them. Keys are
# ScheduleFilterType names, so "Make Revit schedule" passes them through.
OPERATORS = [
    ("Equal", u"equals"),
    ("NotEqual", u"does not equal"),
    ("Contains", u"contains"),
    ("NotContains", u"does not contain"),
    ("BeginsWith", u"begins with"),
    ("EndsWith", u"ends with"),
    ("GreaterThan", u"is greater than"),
    ("GreaterThanOrEqual", u"is at least"),
    ("LessThan", u"is less than"),
    ("LessThanOrEqual", u"is at most"),
    ("HasValue", u"has a value"),
    ("HasNoValue", u"has no value"),
]
NO_VALUE_OPS = ("HasValue", "HasNoValue")
TEXT_OPS = ("Contains", "NotContains", "BeginsWith", "EndsWith")
COMPARE_OPS = ("GreaterThan", "GreaterThanOrEqual", "LessThan",
               "LessThanOrEqual")

TOLERANCE = 1e-9

try:
    _text = unicode  # noqa: F821 - IronPython 2.7
except NameError:
    _text = str


def token(category_id):
    return u"{0}{1}".format(TOKEN_PREFIX, category_id)


def is_token(schedule_id):
    return isinstance(schedule_id, (_text, str)) and \
        schedule_id.startswith(TOKEN_PREFIX)


# ----- parameter references --------------------------------------------------

def ref_of(entry):
    """A cross-project reference to an available-field entry
    ({"name", "param_id", "is_type", "guid"})."""
    pid = entry.get("param_id")
    return {"name": entry.get("name") or u"",
            "is_type": bool(entry.get("is_type")),
            "bip": pid if pid is not None and pid < 0 else None,
            "guid": entry.get("guid") or None}


def _norm(text):
    return u" ".join((text or u"").split()).lower()


def resolve(ref, available):
    """The available-field entry a reference points to in this model, or
    None. Built-in id first, then shared GUID, then name; instance or type
    must match."""
    is_type = bool(ref.get("is_type"))
    same = [e for e in available if bool(e.get("is_type")) == is_type]
    bip = ref.get("bip")
    if bip is not None:
        for e in same:
            if e.get("param_id") == bip:
                return e
    guid = (ref.get("guid") or u"").lower()
    if guid:
        for e in same:
            if (e.get("guid") or u"").lower() == guid:
                return e
    name = _norm(ref.get("name"))
    for e in same:
        if _norm(e.get("name")) == name:
            return e
    return None


def same_ref(a, b):
    if bool(a.get("is_type")) != bool(b.get("is_type")):
        return False
    if a.get("bip") is not None or b.get("bip") is not None:
        return a.get("bip") == b.get("bip")
    if a.get("guid") or b.get("guid"):
        return (a.get("guid") or u"").lower() == (b.get("guid") or u"").lower()
    return _norm(a.get("name")) == _norm(b.get("name"))


def ref_label(ref):
    name = ref.get("name") or u"(parameter)"
    return name + (u" (type)" if ref.get("is_type") else u"")


# ----- filters ---------------------------------------------------------------

def op_label(op):
    for key, label in OPERATORS:
        if key == op:
            return label
    return op


def rule_label(rule):
    """'Base Level equals Level 1' for a builder filter."""
    name = ref_label(rule["field"])
    op = rule.get("op")
    if op in NO_VALUE_OPS:
        return u"{0} {1}".format(name, op_label(op))
    value = rule.get("value")
    value = value if value not in (None, u"") else u"(blank)"
    return u"{0} {1} {2}".format(name, op_label(op), value)


def make_rule(ref, op, value=u"", on=True):
    return {"field": dict(ref), "op": op,
            "value": u"" if op in NO_VALUE_OPS else (value or u""),
            "on": bool(on)}


def _number(text):
    """A float from the start of text ("10.5", "3 mm"), or None."""
    match = re.match(r"\s*([-+]?\d+(?:[.,]\d+)?)", text or u"")
    if not match:
        return None
    try:
        return float(match.group(1).replace(u",", u"."))
    except ValueError:
        return None


def value_raw(kind, value_text):
    """The stored value a typed filter value stands for, when it can be
    worked out without Revit: Yes/No -> 1/0, whole numbers -> int. Lengths
    and other doubles are parsed through Revit by the reader; names of
    levels and other lists are matched to cells (see raw_from_cells)."""
    if kind == V.KIND_YESNO:
        parsed = V.parse_yesno(value_text)
        return parsed.raw if parsed.ok else None
    if kind == V.KIND_INTEGER:
        parsed = V.parse_integer(value_text)
        return parsed.raw if parsed.ok else None
    return None


def raw_from_cells(cells, value_text):
    """The raw value of the first cell whose text matches value_text
    (ignoring case and spaces), or None. Used for list values such as a
    level's name, which Revit stores as an id."""
    want = _norm(value_text)
    for cell in cells:
        if cell.raw is not None and _norm(cell.text) == want:
            return cell.raw
    return None


def passes(op, kind, raw, text, value_text, value_raw_=None):
    """Whether one cell passes one filter.

    `raw`/`text` are the cell's stored value and display text, `kind` its
    values.KIND_*. `value_raw_` is the filter value in the same storage as
    raw, when known (a parsed length, a Yes/No, a level's id); without it
    the display text is compared. Text tests ignore case, as Revit's
    schedule filters do. An element without the parameter reads as blank.
    """
    text = text or u""
    blank = not text.strip()
    if op == "HasValue":
        return not blank
    if op == "HasNoValue":
        return blank
    low, want = _norm(text), _norm(value_text)
    if op in TEXT_OPS:
        if op == "Contains":
            return want in low
        if op == "NotContains":
            return want not in low
        if op == "BeginsWith":
            return low.startswith(want)
        return low.endswith(want)
    numeric = (value_raw_ is not None and raw is not None
               and kind in (V.KIND_DOUBLE, V.KIND_INTEGER, V.KIND_YESNO,
                            V.KIND_ELEMENT))
    if op in ("Equal", "NotEqual"):
        if numeric:
            if kind == V.KIND_DOUBLE:
                same = abs(float(raw) - float(value_raw_)) <= TOLERANCE * max(
                    1.0, abs(float(value_raw_)))
            else:
                same = raw == value_raw_
        else:
            same = low == want
        return same if op == "Equal" else not same
    if op in COMPARE_OPS:
        if numeric and kind != V.KIND_ELEMENT:
            a, b = float(raw), float(value_raw_)
        else:
            a, b = _number(text), _number(value_text)
            if a is None or b is None:
                if blank:
                    return False
                a, b = low, want
        if op == "GreaterThan":
            return a > b
        if op == "GreaterThanOrEqual":
            return a >= b
        if op == "LessThan":
            return a < b
        return a <= b
    return True


# ----- working views ---------------------------------------------------------

class BuilderState(object):
    """The working view on screen.

    name        saved name, or None while unsaved
    category    {"id": int, "name": text}
    fields      [ref + {"shown": bool}] the view's columns, in order (the
                grid shows them in this order; dragging a header or the
                pane's move buttons change it)
    rules       [{"field": ref, "op", "value", "on"}] the tool's filters
    sorts       [{"field": ref, "desc": bool}] sort order, like Revit's
                Sorting/Grouping tab: sort by the first, then by the next
    """

    def __init__(self, category, name=None, fields=None, rules=None,
                 sorts=None):
        self.category = dict(category)
        self.name = name
        self.fields = [dict(f) for f in (fields or [])]
        self.rules = [dict(r, field=dict(r["field"])) for r in (rules or [])]
        self.sorts = [{"field": dict(x["field"]), "desc": bool(x.get("desc"))}
                      for x in (sorts or [])]

    def copy(self):
        return BuilderState(self.category, self.name, self.fields,
                            self.rules, self.sorts)

    def field_index(self, ref):
        for i, field in enumerate(self.fields):
            if same_ref(field, ref):
                return i
        return None

    def add_field(self, ref):
        """Add a column at the end (shown). True if it wasn't there."""
        i = self.field_index(ref)
        if i is not None:
            if self.fields[i].get("shown", True):
                return False
            self.fields[i]["shown"] = True
            return True
        field = dict(ref)
        field["shown"] = True
        self.fields.append(field)
        return True

    def remove_field(self, ref):
        i = self.field_index(ref)
        if i is not None:
            del self.fields[i]

    def reorder_fields(self, refs):
        """Put the fields in the order of `refs` (the grid's order); any
        field not named keeps its place at the end."""
        ordered, rest = [], list(self.fields)
        for ref in refs:
            for field in rest:
                if same_ref(field, ref):
                    ordered.append(field)
                    rest.remove(field)
                    break
        self.fields = ordered + rest

    def field_keys(self, available):
        """The column keys of the fields this model has, in field order
        (the grid's column order)."""
        keys = []
        for field in self.fields:
            entry = resolve(field, available)
            if entry is not None and entry["key"] not in keys:
                keys.append(entry["key"])
        return keys

    def reorder_to_keys(self, keys, available):
        """Put the fields in the order of column `keys` (a dragged header
        or a move button). Fields this model doesn't have keep their place
        at the end."""
        refs = []
        for key in keys:
            for field in self.fields:
                entry = resolve(field, available)
                if entry is not None and entry["key"] == key:
                    refs.append(field)
                    break
        self.reorder_fields(refs)

    def present_fields(self, available):
        """The fields this model has: what Save workspace keeps (a missing
        parameter is dropped, as the banner says)."""
        return [dict(f) for f in self.fields
                if resolve(f, available) is not None]

    def title(self):
        """The workspace dropdown's text."""
        return self.name or u"No workspace"

    def token(self):
        return token(self.category["id"])

    def on_rules(self):
        return [r for r in self.rules if r.get("on", True)]

    def stricter_than(self, old):
        """True when these filters can hide rows the old ones showed (a
        filter added, switched on or changed), so edits on them could be
        lost."""
        if old is None:
            return False
        before = [_rule_key(r) for r in old.on_rules()]
        return any(_rule_key(r) not in before for r in self.on_rules())

    def to_dict(self):
        """Plain JSON types only. Ids from Revit arrive as .NET Int64
        (ElementId.Value), which IronPython's json can't write ("-2000100L
        is not JSON serializable"), so every number goes through int()."""
        return {"category": {"id": int(self.category["id"]),
                             "name": _text(self.category.get("name") or u"")},
                "fields": [_clean_ref(f, keep_shown=True)
                           for f in self.fields],
                "rules": [{"field": _clean_ref(r["field"]), "op": r["op"],
                           "value": _text(r.get("value") or u""),
                           "on": bool(r.get("on", True))}
                          for r in self.rules],
                "sorts": [{"field": _clean_ref(x["field"]),
                           "desc": bool(x.get("desc"))} for x in self.sorts]}

    @classmethod
    def from_dict(cls, name, data):
        """A saved view, or None when the entry is unreadable."""
        try:
            category = data["category"]
            category = {"id": int(category["id"]),
                        "name": _text(category.get("name") or u"")}
            fields = [_clean_ref(f, keep_shown=True)
                      for f in data.get("fields") or []]
            rules = []
            for r in data.get("rules") or []:
                op = r.get("op")
                if op not in dict(OPERATORS):
                    continue
                rules.append(make_rule(_clean_ref(r["field"]), op,
                                       _text(r.get("value") or u""),
                                       r.get("on", True)))
            sorts = [{"field": _clean_ref(x["field"]),
                      "desc": bool(x.get("desc"))}
                     for x in data.get("sorts") or []]
        except (KeyError, TypeError, ValueError, AttributeError):
            return None
        return cls(category, name, [f for f in fields if f], rules, sorts)


def sort_label(sort):
    """'Base Level, ascending' for the Sort pane."""
    return u"{0}, {1}".format(ref_label(sort["field"]),
                              u"descending" if sort.get("desc")
                              else u"ascending")


def sort_key(kind, raw, text):
    """How one cell sorts, as Revit sorts a schedule field: numbers and
    lengths by value, everything else by text with numbers inside it in
    order ("Level 2" before "Level 10"). Blank cells sort first."""
    text = text or u""
    if not text.strip():
        return (0, 0, [])
    if kind in (V.KIND_DOUBLE, V.KIND_INTEGER) and raw is not None:
        try:
            return (1, float(raw), [])
        except (TypeError, ValueError):
            pass
    parts = [(0, int(p), u"") if p.isdigit() else (1, 0, p.lower())
             for p in re.split(r"(\d+)", text) if p != u""]
    return (2, 0, parts)


def move(items, index, step):
    """A copy of items with items[index] moved by step (-1 up, +1 down),
    clamped to the ends."""
    items = list(items)
    if not 0 <= index < len(items):
        return items
    target = max(0, min(len(items) - 1, index + step))
    item = items.pop(index)
    items.insert(target, item)
    return items


def _rule_key(rule):
    f = rule["field"]
    return (f.get("bip"), (f.get("guid") or u"").lower(), _norm(f.get("name")),
            bool(f.get("is_type")), rule.get("op"), _norm(rule.get("value")))


def _clean_ref(data, keep_shown=False):
    bip = data.get("bip")
    ref = {"name": _text(data.get("name") or u""),
           "is_type": bool(data.get("is_type")),
           "bip": int(bip) if bip is not None else None,
           "guid": _text(data["guid"]) if data.get("guid") else None}
    if keep_shown:
        ref["shown"] = bool(data.get("shown", True))
    return ref


def unique_name(name, existing):
    """name, or 'name 2', 'name 3'... so it's not in `existing` (any case)."""
    taken = set(_norm(n) for n in existing)
    name = (name or u"").strip() or u"Schedule"
    if _norm(name) not in taken:
        return name
    n = 2
    while _norm(u"{0} {1}".format(name, n)) in taken:
        n += 1
    return u"{0} {1}".format(name, n)


# ----- the per-user file -----------------------------------------------------

def _plain(value):
    """json.dumps fallback: a .NET number (Int64...) as a Python int."""
    try:
        return int(value)
    except (TypeError, ValueError):
        raise TypeError(u"{0!r} is not JSON serializable".format(value))


def default_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "pyRevit", "FlyLowBeTools", FILE_NAME)


def load(path):
    """Saved views as {name: BuilderState}. A missing file is empty; a
    damaged one raises ValueError so it's never silently overwritten."""
    if not os.path.isfile(path):
        return {}
    with io.open(path, encoding="utf-8") as handle:
        text = handle.read()
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError(u"Couldn't read {0}: {1}".format(path, exc))
    if not isinstance(data, dict) or not isinstance(data.get("views"), dict):
        raise ValueError(u"{0} isn't a Schedule Master views file."
                         .format(path))
    views = {}
    for name, entry in data["views"].items():
        state = BuilderState.from_dict(name, entry)
        if state is not None:
            views[name] = state
    return views


def save(path, views):
    """Write every view, through a temporary file so a crash mid-write
    can't leave half a file behind."""
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    data = {"version": VERSION,
            "views": dict((name, state.to_dict())
                          for name, state in views.items())}
    text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False,
                      default=_plain)
    if not isinstance(text, _text):
        text = text.decode("utf-8")
    temp = path + ".tmp"
    with io.open(temp, "w", encoding="utf-8") as handle:
        handle.write(text)
    if os.path.exists(path):
        os.remove(path)
    os.rename(temp, path)


def category_entries(categories):
    """[(id, label)] for the Category dropdown: every category a schedule
    can be made for, with its element count ("Columns  (24)"; empty ones
    too). `categories` is [(id, name, count)], already sorted by name."""
    return [(cid, u"{0}  ({1})".format(name, count))
            for cid, name, count in categories or []]


def workspace_entries(views):
    """[(name, label)] for the Workspace dropdown: every saved workspace by
    name, whatever its category ("Column heights  ·  Columns")."""
    return [(name, u"{0}  ·  {1}".format(name, views[name].category["name"]))
            for name in sorted(views, key=lambda n: n.lower())]
