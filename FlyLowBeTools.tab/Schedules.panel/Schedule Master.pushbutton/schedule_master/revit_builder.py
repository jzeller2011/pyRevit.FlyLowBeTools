# -*- coding: utf-8 -*-
"""Builder mode, Revit side: categories, reading a working view, and
"Make Revit schedule". IronPython only; runs in the ExternalEvent.

A working view lists every element of one category in the model
(FilteredElementCollector), not the rows of a Revit schedule. The
parameters it can show come from a temporary schedule of that category,
made and rolled back inside one transaction, so the list matches what
Revit's own schedule would offer and "Make Revit schedule" can add every
one of them.
"""
from System.Diagnostics import Stopwatch

from Autodesk.Revit.DB import (
    AreaScheme, BuiltInCategory, BuiltInParameter, CategoryType, CheckoutStatus,
    FilteredElementCollector, ScheduleFieldType, ScheduleFilter,
    ScheduleFilterType, ScheduleSortGroupField, ScheduleSortOrder,
    SharedParameterElement, Transaction, ViewSchedule,
    WorksharingUtils,
)
import clr
from System import Double, Int32, String

from schedule_master import builder as B
from schedule_master import config
from schedule_master import values as V
from schedule_master.choices import settle_columns
from schedule_master.revit_common import (
    FailureRecorder, eid_value, is_invalid, make_eid, parse_double,
)
from schedule_master.revit_common import ParamResolver
from schedule_master.revit_reader import (
    _Lists, _read_cell, available_fields,
)
from schedule_master.table_model import Column, Row, TableModel

AREAS = int(BuiltInCategory.OST_Areas)

# Columns a new view starts with, when the category has them: Family and
# Type, the first level parameter found, Mark, Comments.
DEFAULT_FIELDS = (
    ("ELEM_FAMILY_AND_TYPE_PARAM",),
    ("FAMILY_BASE_LEVEL_PARAM", "FAMILY_LEVEL_PARAM", "SCHEDULE_LEVEL_PARAM",
     "WALL_BASE_CONSTRAINT", "LEVEL_PARAM"),
    ("ALL_MODEL_MARK",),
    ("ALL_MODEL_INSTANCE_COMMENTS",),
)


def _bip_id(name):
    value = getattr(BuiltInParameter, name, None)
    return int(value) if value is not None else None


def list_categories(doc):
    """[(category id, name, element count)] of every model category a
    schedule can be made for, empty ones included, by name."""
    found = []
    for category in doc.Settings.Categories:
        try:
            if category.CategoryType != CategoryType.Model:
                continue
            if not ViewSchedule.IsValidCategoryForSchedule(category.Id):
                continue
            count = FilteredElementCollector(doc).OfCategoryId(
                category.Id).WhereElementIsNotElementType().GetElementCount()
        except Exception:
            continue
        found.append((eid_value(category.Id), category.Name, count))
    found.sort(key=lambda item: item[1].lower())
    return found


def _first_area_scheme(doc):
    schemes = list(FilteredElementCollector(doc).OfClass(
        clr.GetClrType(AreaScheme)).ToElements())
    return schemes[0] if schemes else None


def _create_schedule(doc, category_id):
    """A new schedule of the category. An area schedule needs an area
    scheme: the model's first one. Returns (schedule, note or None)."""
    if category_id == AREAS:
        scheme = _first_area_scheme(doc)
        if scheme is None:
            raise RuntimeError(u"This model has no area schemes.")
        return (ViewSchedule.CreateSchedule(doc, make_eid(category_id),
                                            scheme.Id),
                u"An area schedule lists one area scheme; it uses '{0}'."
                .format(scheme.Name))
    return ViewSchedule.CreateSchedule(doc, make_eid(category_id)), None


def category_elements(doc, category_id):
    return list(FilteredElementCollector(doc).OfCategoryId(
        make_eid(category_id)).WhereElementIsNotElementType().ToElements())


def builder_element_ids(doc, category_id):
    """Element id values of the category now (after a save)."""
    return set(eid_value(i) for i in FilteredElementCollector(doc)
               .OfCategoryId(make_eid(category_id))
               .WhereElementIsNotElementType().ToElementIds())


def builder_fields(doc, category_id, elements):
    """The instance and type parameters a schedule of the category offers
    (trimmed as in schedule mode), each with its shared GUID when it has
    one. Uses a temporary schedule inside a rolled-back transaction."""
    transaction = Transaction(doc, config.TRANSACTION_PREFIX
                              + ": list parameters")
    FailureRecorder().attach(transaction)
    transaction.Start()
    try:
        temp, _ = _create_schedule(doc, category_id)
        found = available_fields(doc, temp.Definition, elements)
    finally:
        if transaction.HasStarted() and not transaction.HasEnded():
            transaction.RollBack()
    for entry in found:
        entry["guid"] = None
        if entry["param_id"] >= 0:
            element = doc.GetElement(make_eid(entry["param_id"]))
            if isinstance(element, SharedParameterElement):
                entry["guid"] = str(element.GuidValue)
    return found


def _default_fields(available):
    fields = []
    for names in DEFAULT_FIELDS:
        for name in names:
            pid = _bip_id(name)
            entry = next((e for e in available if e["param_id"] == pid
                          and not e["is_type"]), None)
            if entry is not None:
                ref = B.ref_of(entry)
                ref["shown"] = True
                fields.append(ref)
                break
    return fields


def _view_column(columns, entry, shown):
    column = Column(len(columns), entry["name"], param_id=entry["param_id"],
                    is_type=entry["is_type"], key=entry["key"])
    column.field_type = "ElementType" if entry["is_type"] else "Instance"
    column.spec = None
    column.in_body = False
    column.shown = bool(shown)
    columns.append(column)
    return column


def _rule_value_raw(doc, rule, column, cells):
    """The filter value in the column's storage, or None to compare text."""
    op, text = rule["op"], rule.get("value") or u""
    if op in B.NO_VALUE_OPS or op in B.TEXT_OPS:
        return None
    kind = column.kind
    if kind == V.KIND_DOUBLE:
        if not column.spec:
            return None
        ok, raw, _, _ = parse_double(doc, column.spec, text)
        return raw if ok else None
    if kind == V.KIND_ELEMENT:
        return B.raw_from_cells(cells, text)
    if kind == V.KIND_INTEGER:
        found = B.raw_from_cells(cells, text)  # an enumeration's name
        return found if found is not None else B.value_raw(kind, text)
    return B.value_raw(kind, text)


def read_builder(doc, options):
    """Read a working view into a TableModel. Returns (model, stats)."""
    clock = Stopwatch.StartNew()
    state = options.builder
    category_id = state.category["id"]
    elements = category_elements(doc, category_id)
    available = builder_fields(doc, category_id, elements)

    fields = state.fields
    if not fields and state.name is None:
        fields = _default_fields(available)
        state.fields = [dict(f) for f in fields]

    columns, missing = [], []
    for ref in fields:
        entry = B.resolve(ref, available)
        if entry is None:
            missing.append(B.ref_label(ref))
            continue
        if any(col.key == entry["key"] for col in columns):
            continue
        _view_column(columns, entry, ref.get("shown", True))
    # Parameters a filter or a sort needs but the view doesn't show: read,
    # hidden, and left out of the view's columns.
    def needed(ref):
        entry = B.resolve(ref, available)
        if entry is not None and not any(col.key == entry["key"]
                                         for col in columns):
            column = _view_column(columns, entry, False)
            column.extra = True
        return entry

    rule_entries = [needed(rule["field"]) for rule in state.rules]
    sort_entries = [needed(sort["field"]) for sort in state.sorts]

    resolver = ParamResolver(doc)
    lists = _Lists(doc)
    type_cache = {}
    workshared = doc.IsWorkshared
    rows = []
    for element in elements:
        element_value = eid_value(element.Id)
        type_id = element.GetTypeId()
        type_value = None if is_invalid(type_id) else eid_value(type_id)
        if type_value is not None and type_value not in type_cache:
            type_cache[type_value] = doc.GetElement(type_id)
        type_element = type_cache.get(type_value)
        in_group = not is_invalid(element.GroupId)
        owner = None
        if workshared:
            name = clr.Reference[String]()
            status = WorksharingUtils.GetCheckoutStatus(doc, element.Id, name)
            if status == CheckoutStatus.OwnedByOtherUser:
                owner = name.Value or u"another user"
        cells = [_read_cell(doc, resolver, element, type_element, in_group,
                            column, lists) for column in columns]
        # Its own group key: a working view is always itemized.
        rows.append(Row(element_value, element.UniqueId, type_value, cells,
                        owner, in_group, group_key=(element_value,)))

    settle_columns(columns, rows)

    # The tool's own filters. Nothing here touches the model. Values are
    # worked out against every element first (a level's id comes from any
    # cell showing that level), then rows that fail any filter drop out.
    col_of = dict((col.key, c) for c, col in enumerate(columns))
    pane_rules, tests, total = [], [], len(rows)
    for i, (rule, entry) in enumerate(zip(state.rules, rule_entries)):
        info = {"index": i, "label": B.rule_label(rule),
                "on": rule.get("on", True), "missing": entry is None}
        pane_rules.append(info)
        if entry is None or not info["on"]:
            continue
        c = col_of[entry["key"]]
        column = columns[c]
        raw = _rule_value_raw(doc, rule, column, [row.cells[c] for row in rows])
        # What "Make Revit schedule" needs to turn it into a ScheduleFilter.
        info.update({"param_id": entry["param_id"],
                     "is_type": entry["is_type"], "op": rule["op"],
                     "value": rule.get("value") or u"", "kind": column.kind,
                     "raw": raw, "spec": column.spec})
        tests.append((c, rule["op"], column.kind, rule.get("value"), raw))

    def keep(row):
        for c, op, kind, value, raw in tests:
            cell = row.cells[c]
            if not B.passes(op, kind, cell.raw, cell.text, value, raw):
                return False
        return True

    rows = [row for row in rows if keep(row)]

    # Sort as Revit does: by the first sort field, then the next... With no
    # sort set, by the first three shown columns.
    col_of = dict((col.key, c) for c, col in enumerate(columns))
    pane_sorts, keys = [], []
    for i, (sort, entry) in enumerate(zip(state.sorts, sort_entries)):
        info = {"index": i, "label": B.sort_label(sort),
                "name": B.ref_label(sort["field"]), "desc": sort["desc"],
                "missing": entry is None}
        pane_sorts.append(info)
        if entry is not None:
            info.update({"param_id": entry["param_id"],
                         "is_type": entry["is_type"]})
            keys.append((col_of[entry["key"]], sort["desc"]))
    if not keys:
        keys = [(c, False) for c, col in enumerate(columns) if col.shown][:3]
    for c, desc in reversed(keys):
        kind = columns[c].kind
        rows.sort(key=lambda row: B.sort_key(kind, row.cells[c].raw,
                                             row.cells[c].text),
                  reverse=desc)

    model = TableModel(columns, rows, state.title(), state.token())
    model.set_itemized(True)
    model.builder = state
    model.available = available
    model.filters = []
    model.rules = pane_rules
    model.sorts = pane_sorts
    model.missing = missing
    model.category_count = total
    model.listed_count = None
    stats = {"rows": len(rows), "columns": len(columns),
             "ms": int(clock.Elapsed.TotalMilliseconds), "itemized": True,
             "display_filled": 0, "excluded": 0,
             "filtered": total - len(rows)}
    return model, stats


# ----- Make Revit schedule ---------------------------------------------------

def _schedule_names(doc):
    return [v.Name for v in FilteredElementCollector(doc).OfClass(
        clr.GetClrType(ViewSchedule)).ToElements()]


def _filter_for(doc, field_id, rule):
    """A ScheduleFilter for one rule spec, or raise ValueError."""
    op = rule["op"]
    filter_type = getattr(ScheduleFilterType, op)
    if op in B.NO_VALUE_OPS:
        return ScheduleFilter(field_id, filter_type)
    kind, raw, text = rule["kind"], rule.get("raw"), rule.get("value") or u""
    if op in B.TEXT_OPS or kind == V.KIND_STRING:
        return ScheduleFilter(field_id, filter_type, String(text))
    if kind == V.KIND_DOUBLE:
        ok, value, _, message = parse_double(doc, rule.get("spec"), text)
        if not ok:
            raise ValueError(message)
        return ScheduleFilter(field_id, filter_type, Double(value))
    if kind == V.KIND_ELEMENT:
        if raw is None:
            raise ValueError(u"'{0}' isn't on the list.".format(text))
        return ScheduleFilter(field_id, filter_type, make_eid(raw))
    if kind in (V.KIND_YESNO, V.KIND_INTEGER) and raw is not None:
        return ScheduleFilter(field_id, filter_type, Int32(int(raw)))
    return ScheduleFilter(field_id, filter_type, String(text))


def make_schedule(doc, category_id, name, fields, rules, sorts=()):
    """Create a Revit schedule from the working view.

    fields: [(param_id, is_type, heading)] in order; rules:
    [{"param_id", "is_type", "label", "op", "value", "kind", "raw",
    "spec"}]; sorts: [(param_id, is_type, label, descending)] in order.
    Parameters only a filter or a sort uses are added as hidden fields.
    Returns {"id", "name", "skipped": [text], "note": text or None}.
    """
    skipped = []
    transaction = Transaction(doc, config.TRANSACTION_PREFIX
                              + ": make schedule")
    recorder = FailureRecorder()
    recorder.attach(transaction)
    transaction.Start()
    try:
        schedule, note = _create_schedule(doc, category_id)
        final_name = B.unique_name(name, _schedule_names(doc))
        schedule.Name = final_name
        definition = schedule.Definition
        offered = {}
        for field in definition.GetSchedulableFields():
            if field.FieldType not in (ScheduleFieldType.Instance,
                                       ScheduleFieldType.ElementType):
                continue
            if is_invalid(field.ParameterId):
                continue
            offered[(eid_value(field.ParameterId),
                     field.FieldType == ScheduleFieldType.ElementType)] = field
        added = {}

        def add(param_id, is_type, hidden, label):
            key = (param_id, bool(is_type))
            if key in added:
                return added[key]
            field = offered.get(key)
            if field is None:
                skipped.append(u"Column '{0}': Revit's schedule doesn't "
                               u"offer it.".format(label))
                return None
            schedule_field = definition.AddField(field)
            schedule_field.IsHidden = bool(hidden)
            added[key] = schedule_field
            return schedule_field

        for param_id, is_type, heading in fields:
            add(param_id, is_type, False, heading)
        count = 0
        for rule in rules:
            if count >= B.REVIT_FILTER_LIMIT:
                skipped.append(u"Filter '{0}': a Revit schedule takes at "
                               u"most {1} filters.".format(
                                   rule["label"], B.REVIT_FILTER_LIMIT))
                continue
            field = add(rule["param_id"], rule["is_type"], True,
                        rule["label"])
            if field is None:
                continue
            try:
                definition.AddFilter(_filter_for(doc, field.FieldId, rule))
                count += 1
            except Exception as exc:
                skipped.append(u"Filter '{0}': {1}".format(rule["label"],
                                                           exc))
        for param_id, is_type, label, desc in sorts:
            field = add(param_id, is_type, True, label)
            if field is None:
                continue
            try:
                definition.AddSortGroupField(ScheduleSortGroupField(
                    field.FieldId, ScheduleSortOrder.Descending if desc
                    else ScheduleSortOrder.Ascending))
            except Exception as exc:
                skipped.append(u"Sort '{0}': {1}".format(label, exc))
        status = transaction.Commit()
        if str(status) != "Committed":
            raise RuntimeError(u"Revit didn't make the schedule: {0}".format(
                u"; ".join(recorder.errors) or status))
        schedule_id = eid_value(schedule.Id)
    finally:
        if transaction.HasStarted() and not transaction.HasEnded():
            transaction.RollBack()
    return {"id": schedule_id, "name": final_name, "skipped": skipped,
            "note": note}


def open_view(uiapp, doc, view_id):
    """Ask Revit to make a view active once the API call ends."""
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None or not uidoc.Document.Equals(doc):
        return False
    view = doc.GetElement(make_eid(view_id))
    if view is None:
        return False
    uidoc.RequestViewChange(view)
    return True
