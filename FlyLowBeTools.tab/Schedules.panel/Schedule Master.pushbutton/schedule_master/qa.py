# -*- coding: utf-8 -*-
"""QA/QC view options: the parameter pane, the filter pane and the
"All areas" view. Pure Python, 2/3 compatible.

None of this ever changes the Revit schedule. Extra parameter columns live
only in the tool, a switched-off filter only changes which rows the tool
shows, and Save & Update still writes parameter values to elements only.
An element joins the schedule by itself once its values pass the
schedule's filters.
"""

# Keys of the tool's own read-only columns (see Column.key).
IN_SCHEDULE_KEY = u"in_schedule"
SCHEME_KEY = u"scheme"

# Picker entry for every area in the model, across area schemes. Offered
# only while an area schedule is open.
ALL_AREAS = u"all_areas"
ALL_AREAS_LABEL = u"All areas (every scheme)"

IN_SCHEDULE_LOCK = (u"Shows whether the Revit schedule lists this element. "
                    u"Change its values so it passes the schedule's filters, "
                    u"then Save & Update.")
SCHEME_LOCK = u"Area scheme. Change it in Revit."

# ScheduleFilterType name -> how the filter pane reads it.
OPERATORS = {
    "Equal": u"equals",
    "NotEqual": u"does not equal",
    "GreaterThan": u"is greater than",
    "GreaterThanOrEqual": u"is at least",
    "LessThan": u"is less than",
    "LessThanOrEqual": u"is at most",
    "Contains": u"contains",
    "NotContains": u"does not contain",
    "BeginsWith": u"begins with",
    "NotBeginsWith": u"does not begin with",
    "EndsWith": u"ends with",
    "NotEndsWith": u"does not end with",
    "HasParameter": u"has the parameter",
    "HasValue": u"has a value",
    "HasNoValue": u"has no value",
}
NO_VALUE_TYPES = ("HasParameter", "HasValue", "HasNoValue")


def field_key(param_id, is_type):
    """Stable key of a parameter column across reloads."""
    return u"p{0}:{1}".format(param_id, u"type" if is_type else u"inst")


def filter_label(field_name, filter_type, value_text=u""):
    """'Is Unit? equals Yes' for one schedule filter."""
    op = OPERATORS.get(filter_type, filter_type)
    if filter_type in NO_VALUE_TYPES:
        return u"{0} {1}".format(field_name, op)
    value = value_text if value_text not in (None, u"") else u"(blank)"
    return u"{0} {1} {2}".format(field_name, op, value)


def exclusion_text(reasons):
    """Tooltip for a row the schedule doesn't list."""
    if not reasons:
        return u"Not in the Revit schedule."
    lines = [u"Not in the Revit schedule. Excluded by:"]
    lines.extend(u"  " + r for r in reasons)
    return u"\n".join(lines)


class ViewOptions(object):
    """What the tool shows on top of the schedule.

    extra     parameter keys added from the pane, in the order added
              ([(key, param_id, is_type, name)])
    disabled  indexes of schedule filters switched off in the filter pane
    all_areas every area in the model, across schemes (area schedules only)
    builder   a builder.BuilderState in Builder mode (a working view of a
              category, not a Revit schedule), else None
    order     column keys in the order the grid shows them (dragged headers
              or the pane's move buttons); columns not named follow in
              their own order. Builder keeps its order in builder.fields.
    """

    def __init__(self, extra=None, disabled=None, all_areas=False,
                 builder=None, order=None):
        self.extra = list(extra or [])
        self.disabled = set(disabled or ())
        self.all_areas = bool(all_areas)
        self.builder = builder
        self.order = list(order or [])

    def copy(self):
        return ViewOptions(self.extra, self.disabled, self.all_areas,
                           self.builder.copy() if self.builder else None,
                           self.order)

    def extra_keys(self):
        return [e[0] for e in self.extra]

    def add_extra(self, key, param_id, is_type, name):
        if key not in self.extra_keys():
            self.extra.append((key, param_id, is_type, name))

    def shows_excluded(self):
        """True when the grid can hold rows the schedule doesn't list."""
        if self.builder is not None:
            return False
        return self.all_areas or bool(self.disabled)

    def hides_rows_of(self, old):
        """True when moving from `old` to these options can drop rows (a
        filter switched back on, or leaving All areas), so edits on those
        rows would be lost."""
        if self.builder is not None:
            return self.builder.stricter_than(old.builder)
        if old.all_areas and not self.all_areas:
            return True
        if self.all_areas:
            return False
        return bool(old.disabled - self.disabled)


# Parameter pane groups, in the order the pane shows them (Filters sit
# between "hidden" and "other").
GROUP_SCHEDULE = "schedule"   # In schedule
GROUP_HIDDEN = "hidden"       # Hidden in schedule
GROUP_OTHER = "other"         # Not shown: everything else


def display_order(columns, order):
    """Model column indexes in display order: the keys in `order` first, in
    that order, then every other column in model order."""
    rank = dict((key, i) for i, key in enumerate(order or []))
    big = len(rank)
    return sorted(range(len(columns)),
                  key=lambda c: (rank.get(columns[c].key, big), c))


def reorder_subset(keys, subset):
    """`keys` with the members of `subset` put in subset's order, in the
    places they already held (the pane's move buttons reorder the shown
    columns among themselves; hidden columns keep their places)."""
    members = set(subset)
    queue = list(subset)
    out = []
    for key in keys:
        out.append(queue.pop(0) if key in members and queue else key)
    return out


def move_to(keys, key, target, after=False):
    """`keys` with `key` moved next to `target`: just before it, or just
    after it when `after` (a pane field dropped on the lower half of
    another). Unchanged when either isn't in the list."""
    if key not in keys or target not in keys or key == target:
        return list(keys)
    out = [k for k in keys if k != key]
    at = out.index(target) + (1 if after else 0)
    out.insert(at, key)
    return out


def pane_items(available, columns, extra_tag=u"tool only", order=None):
    """Rows of the parameter pane.

    available: [{"key", "name", "param_id", "is_type"}] from the schedule's
    schedulable fields. columns: the model's columns. Returns
    [{"key", "name", "tag", "checked", "column", "group"}]: the schedule's
    visible fields in schedule order, its hidden fields in schedule order,
    then every other parameter by name. A parameter's group and place
    depend only on the schedule, never on its tick, so ticking one (which
    adds a tool-only column) never moves it. `column` is the model column
    index, or None until the parameter is read.
    """
    by_key = {}
    for c, column in enumerate(columns):
        if column.key and not getattr(column, "virtual", False):
            by_key.setdefault(column.key, c)
    seen, groups = set(), {GROUP_SCHEDULE: [], GROUP_HIDDEN: [],
                           GROUP_OTHER: []}

    def add(group, key, name, is_type, extra=False):
        seen.add(key)
        c = by_key.get(key)
        checked = c is not None and bool(columns[c].shown)
        # "tool only" marks a column showing in the grid only, so it goes
        # when the parameter is unticked (the column is kept, hidden).
        tag = extra_tag if extra and checked else u""
        if is_type:
            tag = (tag + u" · type") if tag else u"type"
        groups[group].append({
            "key": key, "name": name, "tag": tag, "column": c,
            "checked": checked, "group": group})

    for c in display_order(columns, order):
        column = columns[c]
        if (getattr(column, "virtual", False) or not column.param_id
                or column.extra or column.key in seen):
            continue
        add(GROUP_HIDDEN if column.hidden_field else GROUP_SCHEDULE,
            column.key, column.heading, column.is_type)
    for field in available:
        if field["key"] not in seen:
            add(GROUP_OTHER, field["key"], field["name"], field["is_type"],
                extra=field["key"] in by_key)
    for column in columns:  # a tool-only column the list didn't offer
        if column.extra and column.key not in seen:
            add(GROUP_OTHER, column.key, column.heading, column.is_type,
                extra=True)
    groups[GROUP_OTHER].sort(key=lambda item: item["name"].lower())
    return (groups[GROUP_SCHEDULE] + groups[GROUP_HIDDEN]
            + groups[GROUP_OTHER])


def trim_available(fields, bound_ids, present_ids, category_known=True):
    """Keep only the parameters that really belong to this schedule.

    GetSchedulableFields returns every project and shared parameter in the
    model, whatever category it's bound to, so an area schedule offers
    'Window Frame Width'. Built-in parameters (negative ids) are already
    the category's own and are kept. A project or shared parameter is kept
    when it's bound to the schedule's category (`bound_ids`) or when an
    element the schedule lists, or its type, actually has it
    (`present_ids`, which catches shared parameters from families).
    With no single category (multi-category schedules) only the
    `present_ids` test applies.

    Then one entry per name and instance/type: when two parameters share a
    name, the one the elements have wins, then the first.
    """
    kept = []
    for field in fields:
        pid = field["param_id"]
        if pid < 0 or pid in present_ids or (category_known
                                             and pid in bound_ids):
            kept.append(field)
    best = {}
    order = []
    for field in kept:
        name_key = (field["name"].strip().lower(), field["is_type"])
        if name_key not in best:
            best[name_key] = field
            order.append(name_key)
        elif (field["param_id"] in present_ids
              and best[name_key]["param_id"] not in present_ids):
            best[name_key] = field
    return [best[k] for k in order]


def yesno_filter_label(f):
    """Relabel a filter on a Yes/No field: '... equals 1' -> '... equals
    Yes'. `f` is a filter dict from the reader; returns its label."""
    value = f.get("value")
    if value in (u"0", u"1"):
        return filter_label(f["name"], f["type"],
                            u"Yes" if value == u"1" else u"No")
    return f["label"]


def pane_count(ticked, total, verb):
    """A side-pane heading's count: '3 of 5 shown', or 'none' when the
    group is empty (the group then collapses to its heading line)."""
    if not total:
        return u"none"
    return u"{0} of {1} {2}".format(ticked, total, verb)


def matches(item, needle):
    """Parameter pane search."""
    needle = (needle or u"").strip().lower()
    return not needle or needle in item["name"].lower()
