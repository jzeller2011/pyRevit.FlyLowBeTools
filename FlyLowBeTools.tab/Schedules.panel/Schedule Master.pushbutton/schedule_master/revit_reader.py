# -*- coding: utf-8 -*-
"""Schedule -> TableModel. IronPython only; runs in the ExternalEvent."""
import re

from System.Diagnostics import Stopwatch

from Autodesk.Revit.DB import (
    BuiltInCategory, Category, CheckoutStatus, FilteredElementCollector,
    ScheduleFieldType, ScheduleFilter, ScheduleSortOrder, SectionType,
    SpecTypeId, Transaction, UnitFormatUtils, ViewSchedule, WorksharingUtils,
)
import clr
from System import String
from System.Collections.Generic import List

from schedule_master import config, qa
from schedule_master import values as V
from schedule_master.choices import settle_columns
from schedule_master.revit_choices import ChoiceSource
from schedule_master.revit_common import (
    FailureRecorder, ParamResolver, eid_value, is_invalid, make_eid,
    param_kind, read_param, spec_type_id,
)
from schedule_master.table_model import Cell, Column, Row, TableModel

EXCLUDED_CATEGORIES = set(int(c) for c in (
    BuiltInCategory.OST_Sheets, BuiltInCategory.OST_Views,
    BuiltInCategory.OST_Revisions, BuiltInCategory.OST_KeynoteTags,
))

RELATED_FIELDS = {
    "Room": "Room", "FromRoom": "FromRoom", "ToRoom": "ToRoom",
    "Space": "Space",
}

CALC_TEXT = u"(calculated)"


def is_eligible(view):
    """Regular model schedules only (see spec Scope)."""
    if not isinstance(view, ViewSchedule) or view.IsTemplate:
        return False
    for flag in ("IsTitleblockRevisionSchedule", "IsInternalKeynoteSchedule"):
        if getattr(view, flag, False):
            return False
    definition = view.Definition
    for flag in ("IsKeySchedule", "IsMaterialTakeoff", "IsNoteBlock"):
        if getattr(definition, flag, False):
            return False
    if getattr(view, "IsNoteBlock", False):
        return False
    return eid_value(definition.CategoryId) not in EXCLUDED_CATEGORIES


def eligible_schedules(doc):
    """[(id value, name)] sorted by name."""
    schedules = FilteredElementCollector(doc).OfClass(
        clr.GetClrType(ViewSchedule)).ToElements()
    found = [(eid_value(v.Id), v.Name) for v in schedules if is_eligible(v)]
    return sorted(found, key=lambda item: item[1].lower())


def _natural_key(text):
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", text or u"")]


def _read_columns(definition, columns):
    """Append a Column for every schedule field, hidden ones included (they
    start unticked in the parameter pane). Returns {field id: column}."""
    field_ids = {}
    used = set(col.key for col in columns)
    for i in range(definition.GetFieldCount()):
        field = definition.GetField(i)
        heading = field.ColumnHeading or field.GetName()
        field_type = field.FieldType
        param_id = None if is_invalid(field.ParameterId) else eid_value(
            field.ParameterId)
        lock = None
        if getattr(field, "IsCalculatedField", False) or param_id is None:
            lock = u"Calculated field (formula, count or percentage)."
        elif getattr(field, "IsCombinedParameterField", False):
            lock = u"Combined parameters field."
        elif field_type not in (ScheduleFieldType.Instance,
                                ScheduleFieldType.ElementType):
            lock = u"Reads from a related element ({0}).".format(field_type)
        column = Column(len(columns), heading,
                        field_id=field.FieldId.IntegerValue,
                        param_id=param_id,
                        is_type=field_type == ScheduleFieldType.ElementType,
                        lock_reason=lock,
                        is_count=field_type == ScheduleFieldType.Count)
        column.field_type = str(field_type)
        column.spec = None
        if param_id is not None and field_type in (
                ScheduleFieldType.Instance, ScheduleFieldType.ElementType):
            key = qa.field_key(param_id, column.is_type)
            if key not in used:
                column.key = key  # matches the parameter pane
        used.add(column.key)
        column.hidden_field = bool(field.IsHidden)
        column.shown = not field.IsHidden
        column.in_body = not field.IsHidden  # a column of the table body
        field_ids[field.FieldId.IntegerValue] = column.index
        columns.append(column)
    return field_ids


def _extra_columns(columns, extra):
    """Append the parameters added from the pane (tool only, never added to
    the Revit schedule)."""
    used = set(col.key for col in columns)
    for key, param_id, is_type, name in extra:
        if key in used:
            continue
        column = Column(len(columns), name, param_id=param_id,
                        is_type=is_type, key=key)
        column.field_type = "ElementType" if is_type else "Instance"
        column.spec = None
        column.extra = True
        column.in_body = False
        used.add(key)
        columns.append(column)


def _virtual_column(columns, key, heading, lock):
    column = Column(len(columns), heading, lock_reason=lock, key=key)
    column.virtual = True
    column.in_body = False
    columns.append(column)
    return column


def _bound_param_ids(doc, definition):
    """Ids of project/shared parameters bound to the schedule's category,
    or None when the schedule has no single category."""
    try:
        category = Category.GetCategory(doc, definition.CategoryId)
    except Exception:
        category = None
    if category is None:
        return None
    found = set()
    iterator = doc.ParameterBindings.ForwardIterator()
    while iterator.MoveNext():
        try:
            if iterator.Current.Categories.Contains(category):
                found.add(eid_value(iterator.Key.Id))
        except Exception:
            continue
    return found


PRESENT_SAMPLE = 300


def _present_param_ids(doc, elements):
    """Ids of every parameter on a sample of the elements and their types."""
    found, types = set(), set()
    for element in elements[:PRESENT_SAMPLE]:
        targets = [element]
        type_id = element.GetTypeId()
        if not is_invalid(type_id) and eid_value(type_id) not in types:
            types.add(eid_value(type_id))
            type_element = doc.GetElement(type_id)
            if type_element is not None:
                targets.append(type_element)
        for target in targets:
            for param in target.Parameters:
                try:
                    found.add(eid_value(param.Id))
                except Exception:
                    continue
    return found


def available_fields(doc, definition, elements=()):
    """The instance or type parameters this schedule could show, for the
    parameter pane: [{"key", "name", "param_id", "is_type"}]. Trimmed to
    the schedule's category (see qa.trim_available)."""
    found = []
    for field in definition.GetSchedulableFields():
        field_type = field.FieldType
        if field_type not in (ScheduleFieldType.Instance,
                              ScheduleFieldType.ElementType):
            continue
        if is_invalid(field.ParameterId):
            continue
        is_type = field_type == ScheduleFieldType.ElementType
        param_id = eid_value(field.ParameterId)
        try:
            name = field.GetName(doc)
        except Exception:
            continue
        found.append({"key": qa.field_key(param_id, is_type), "name": name,
                      "param_id": param_id, "is_type": is_type})
    bound = _bound_param_ids(doc, definition)
    present = _present_param_ids(doc, list(elements))
    return qa.trim_available(found, bound or set(), present,
                             category_known=bound is not None)


def _filter_value_text(doc, field, schedule_filter):
    f = schedule_filter
    try:
        if f.IsNullValue:
            return u""
        if f.IsStringValue:
            return f.GetStringValue() or u""
        spec = None
        try:
            spec = field.GetSpecTypeId() if field is not None else None
        except Exception:
            spec = None
        if f.IsIntegerValue:
            value = f.GetIntegerValue()
            if spec is not None and spec == SpecTypeId.Boolean.YesNo:
                return V.yesno_text(value)
            return u"{0}".format(value)
        if f.IsDoubleValue:
            value = f.GetDoubleValue()
            try:
                return UnitFormatUtils.Format(doc.GetUnits(), spec, value,
                                              False)
            except Exception:
                return u"{0:g}".format(value)
        if f.IsElementIdValue:
            element = doc.GetElement(f.GetElementIdValue())
            return getattr(element, "Name", None) or u"(none)"
    except Exception:
        pass
    return u""


def read_filters(doc, definition):
    """The schedule's filters as [{"index", "label"}], in Revit's order."""
    found = []
    for i in range(definition.GetFilterCount()):
        schedule_filter = definition.GetFilter(i)
        field = None
        try:
            field = definition.GetField(schedule_filter.FieldId)
            name = field.ColumnHeading or field.GetName()
        except Exception:
            name = u"(field)"
        filter_type = str(schedule_filter.FilterType)
        value = _filter_value_text(doc, field, schedule_filter)
        found.append({"index": i, "name": name, "type": filter_type,
                      "value": value,
                      "field_id": schedule_filter.FieldId.IntegerValue,
                      "label": qa.filter_label(name, filter_type, value)})
    return found


def _listed_ids(doc, schedule):
    return set(eid_value(i) for i in FilteredElementCollector(
        doc, schedule.Id).WhereElementIsNotElementType().ToElementIds())


def preview_filters(doc, schedule, disabled):
    """Let Revit itself say which elements the schedule would list with
    some filters switched off, then undo it.

    Inside a transaction that is always rolled back, the schedule's filters
    are replaced (ScheduleDefinition.SetFilters) and the schedule's element
    list is read: once with only the filters still on, then once per
    switched-off filter with only that filter, to tell which filter drops
    which element. Nothing is committed, so the schedule never changes.
    Returns (ids shown, {filter index: ids that pass it}).
    """
    definition = schedule.Definition
    filters = list(definition.GetFilters())
    transaction = Transaction(doc, config.TRANSACTION_PREFIX
                              + ": preview filters")
    FailureRecorder().attach(transaction)
    transaction.Start()
    try:
        def listed_with(subset):
            definition.SetFilters(List[ScheduleFilter](subset))
            doc.Regenerate()
            return _listed_ids(doc, schedule)

        shown = listed_with([f for i, f in enumerate(filters)
                             if i not in disabled])
        passes = dict((i, listed_with([filters[i]])) for i in disabled)
    finally:
        if transaction.HasStarted() and not transaction.HasEnded():
            transaction.RollBack()
    return shown, passes


def _related_element(element, field_type):
    name = RELATED_FIELDS.get(field_type)
    if not name:
        return None
    try:
        return getattr(element, name, None)
    except Exception:
        return None


def _read_cell(doc, resolver, element, type_element, row_in_group, column,
               lists=None):
    if column.lock_reason:
        if column.param_id is None:
            return Cell(None, CALC_TEXT, V.KIND_NONE)
        related = _related_element(element, column.field_type)
        param = resolver.get(related, column.param_id)
        text = read_param(param)[1] if param is not None else u""
        return Cell(None, text, V.KIND_NONE)

    target = type_element if column.is_type else element
    param = resolver.get(target, column.param_id)
    if param is None:
        return Cell(None, u"", V.KIND_NONE,
                    lock=u"This element doesn't have this parameter.")
    kind = param_kind(param)
    raw, text = read_param(param, kind)
    lock = None
    if param.IsReadOnly:
        lock = u"Read-only parameter."
    elif kind == V.KIND_NONE:
        lock = u"This kind of value can't be edited here."
    if (lists is not None and column.choices is None
            and kind in (V.KIND_INTEGER, V.KIND_ELEMENT)
            and column.key not in lists.tried):
        # The first element that has the parameter decides the column's
        # list (Workset, Phase, Level, Material). Element references with
        # no list are locked by settle_columns once every row is read.
        column.choices = lists.source.for_param(param)
        if column.choices is not None or kind == V.KIND_INTEGER:
            lists.tried.add(column.key)
    elif row_in_group and not column.is_type and not getattr(
            param.Definition, "VariesAcrossGroups", True):
        lock = (u"In a model group, and this parameter is the same for "
                u"every group instance.")
    if kind == V.KIND_DOUBLE and column.spec is None:
        column.spec = spec_type_id(param)
    if column.kind == V.KIND_NONE and kind != V.KIND_NONE:
        column.kind = kind
    return Cell(raw, text, kind, lock)


class _Lists(object):
    """Choice lists for one read, and the columns already settled."""

    def __init__(self, doc):
        self.source = ChoiceSource(doc)
        self.tried = set()


MAX_KEY_COLUMNS = 6


def _sort_fields(definition, field_ids):
    """[(column index or None, field, descending)] for each sort/group field.

    Column index is None for a hidden field.
    """
    found = []
    for i in range(definition.GetSortGroupFieldCount()):
        sort_field = definition.GetSortGroupField(i)
        try:
            field = definition.GetField(sort_field.FieldId)
        except Exception:
            continue
        found.append((field_ids.get(sort_field.FieldId.IntegerValue), field,
                      sort_field.SortOrder == ScheduleSortOrder.Descending))
    return found


def _hidden_field_text(resolver, element, type_element, field):
    """Display text of a hidden sort field, or u"" if it can't be read."""
    if is_invalid(field.ParameterId):
        return u""
    if field.FieldType == ScheduleFieldType.Instance:
        target = element
    elif field.FieldType == ScheduleFieldType.ElementType:
        target = type_element
    else:
        return u""
    param = resolver.get(target, eid_value(field.ParameterId))
    return read_param(param)[1] if param is not None else u""


def _group_key(resolver, element, type_element, cells, sort_fields):
    """What decides a row's group when the schedule isn't itemized: the
    text of every sort/group field, as Revit combines rows."""
    key = []
    for column_index, field, _ in sort_fields:
        if column_index is not None:
            key.append(_norm(cells[column_index].text))
        else:
            key.append(_norm(_hidden_field_text(resolver, element,
                                                type_element, field)))
    return tuple(key)


def _norm(text):
    return u" ".join((text or u"").split())


def _fill_from_schedule_text(schedule, definition, columns, rows):
    """Show calculated and related-element values as the schedule does.

    The API can't map schedule rows to elements, so each body row is matched
    to an element by the text of its editable columns. A value is filled in
    only when every body row with that key shows the same values, so an
    ambiguous match never shows another element's value. Itemized schedules
    only, and only rows the schedule lists. Returns the number filled.
    """
    body_cols = [c for c, col in enumerate(columns)
                 if getattr(col, "in_body", False)]
    display = [c for c in body_cols if columns[c].lock_reason]
    if not display or not definition.IsItemized:
        return 0
    keys = [c for c in body_cols if not columns[c].lock_reason
            and columns[c].kind in (V.KIND_STRING, V.KIND_INTEGER)]
    if not keys:
        keys = [c for c in body_cols if not columns[c].lock_reason
                and columns[c].kind == V.KIND_DOUBLE]
    keys = keys[:MAX_KEY_COLUMNS]
    if not keys:
        return 0
    body = schedule.GetTableData().GetSectionData(SectionType.Body)
    if body.NumberOfColumns != len(body_cols):
        return 0
    position = dict((c, j) for j, c in enumerate(body_cols))
    text = schedule.GetCellText
    options = {}
    for r in range(body.FirstRowNumber, body.LastRowNumber + 1):
        key = tuple(_norm(text(SectionType.Body, r, position[c]))
                    for c in keys)
        shown = tuple(text(SectionType.Body, r, position[c])
                      for c in display)
        options.setdefault(key, set()).add(shown)
    filled = 0
    for row in rows:
        if row.left:
            continue
        key = tuple(_norm(row.cells[c].text) for c in keys)
        found = options.get(key)
        if found and len(found) == 1:
            for c, value in zip(display, next(iter(found))):
                row.cells[c].text = value
            filled += 1
    return filled


def _is_area_schedule(definition):
    try:
        return eid_value(definition.CategoryId) == int(
            BuiltInCategory.OST_Areas)
    except Exception:
        return False


def _scheme_of(element):
    """(scheme id value, scheme name) of an area, or (None, u"")."""
    try:
        scheme = element.AreaScheme
        return eid_value(scheme.Id), scheme.Name
    except Exception:
        return None, u""


def read_schedule(doc, schedule_id, options=None):
    """Read a schedule into a TableModel. Returns (model, stats dict).

    `options` (qa.ViewOptions) adds parameter columns from the pane, switches
    schedule filters off, or shows every area across schemes. None of it
    changes the schedule.
    """
    clock = Stopwatch.StartNew()
    options = options or qa.ViewOptions()
    schedule = doc.GetElement(make_eid(schedule_id))
    if schedule is None or not is_eligible(schedule):
        raise RuntimeError("That schedule can't be edited in v1.")
    definition = schedule.Definition
    is_area = _is_area_schedule(definition)
    all_areas = options.all_areas and is_area
    filters = read_filters(doc, definition)
    disabled = set() if all_areas else set(
        i for i in options.disabled if 0 <= i < len(filters))
    labels = dict((f["index"], f["label"]) for f in filters)

    listed = _listed_ids(doc, schedule)
    passes = {}
    if all_areas:
        elements = list(FilteredElementCollector(doc).OfCategory(
            BuiltInCategory.OST_Areas).WhereElementIsNotElementType()
            .ToElements())
    else:
        shown_ids = listed
        if disabled:
            shown_ids, passes = preview_filters(doc, schedule, disabled)
            # The rollback restored the schedule; read it afresh.
            schedule = doc.GetElement(make_eid(schedule_id))
            definition = schedule.Definition
        elements = [e for e in (doc.GetElement(make_eid(i))
                                for i in shown_ids) if e is not None]

    base_scheme_id, base_scheme = None, u""
    if is_area:
        try:
            scheme_eid = definition.AreaSchemeId
            if not is_invalid(scheme_eid):
                base_scheme_id = eid_value(scheme_eid)
                base_scheme = doc.GetElement(scheme_eid).Name
        except Exception:
            pass

    columns = []
    if all_areas or disabled:
        _virtual_column(columns, qa.IN_SCHEDULE_KEY, u"In schedule",
                        qa.IN_SCHEDULE_LOCK)
    if all_areas:
        _virtual_column(columns, qa.SCHEME_KEY, u"Area scheme",
                        qa.SCHEME_LOCK)
    field_ids = _read_columns(definition, columns)
    _extra_columns(columns, options.extra)

    resolver = ParamResolver(doc)
    lists = _Lists(doc)
    sort_fields = _sort_fields(definition, field_ids)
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

        left = element_value not in listed
        reasons = []
        scheme_id, scheme_name = (_scheme_of(element) if all_areas
                                  else (None, u""))
        if left:
            if all_areas and scheme_id != base_scheme_id:
                reasons = [u"Area scheme '{0}' (this schedule lists only "
                           u"'{1}')".format(scheme_name, base_scheme)]
            elif all_areas:
                reasons = [u"The schedule's filters"]
            else:
                reasons = [labels[i] for i in sorted(disabled)
                           if element_value not in passes.get(i, ())]
                if not reasons:
                    reasons = [u"The schedule's other settings"]

        cells = []
        for column in columns:
            if column.key == qa.IN_SCHEDULE_KEY:
                cells.append(Cell(None, u"No" if left else u"Yes",
                                  V.KIND_NONE))
            elif column.key == qa.SCHEME_KEY:
                cells.append(Cell(None, scheme_name, V.KIND_NONE))
            else:
                cells.append(_read_cell(doc, resolver, element, type_element,
                                        in_group, column, lists))
        row = Row(element_value, element.UniqueId, type_value, cells, owner,
                  in_group, group_key=_group_key(resolver, element,
                                                 type_element, cells,
                                                 sort_fields))
        row.left = left
        row.excluded = reasons
        rows.append(row)

    settle_columns(columns, rows)

    try:
        shown = _fill_from_schedule_text(schedule, definition, columns, rows)
    except Exception:
        shown = 0

    # Follow the schedule's own sort and grouping fields (hidden ones too).
    # In All areas, sort by scheme first so each scheme stays together.
    def sort_text(row, k, c):
        return row.cells[c].text if c is not None else row.group_key[k]

    for k in reversed(range(len(sort_fields))):
        c, _, descending = sort_fields[k]
        rows.sort(key=lambda row: _natural_key(sort_text(row, k, c)),
                  reverse=descending)
    if all_areas:
        rows.sort(key=lambda row: _natural_key(row.cells[1].text))

    # A Yes/No filter value reads as 0/1 when the field's unit type isn't
    # known; the column's kind (from the elements) says it's Yes/No.
    kinds = dict((col.field_id, col.kind) for col in columns
                 if col.field_id is not None)
    for f in filters:
        if kinds.get(f["field_id"]) == V.KIND_YESNO:
            f["label"] = qa.yesno_filter_label(f)

    model = TableModel(columns, rows, schedule.Name, schedule_id)
    model.set_itemized(definition.IsItemized)
    model.schedule_uid = schedule.UniqueId
    model.filters = filters
    model.disabled = disabled
    model.available = available_fields(doc, definition, elements)
    model.is_area = is_area
    model.all_areas = all_areas
    model.area_scheme = base_scheme
    model.listed_count = len(listed)
    stats = {"rows": len(rows), "columns": len(columns),
             "ms": int(clock.Elapsed.TotalMilliseconds),
             "itemized": definition.IsItemized, "display_filled": shown,
             "excluded": sum(1 for row in rows if row.left)}
    return model, stats


def schedule_element_ids(doc, schedule_id):
    """Element id values currently listed by a schedule."""
    schedule = doc.GetElement(make_eid(schedule_id))
    if schedule is None:
        return set()
    return _listed_ids(doc, schedule)


def parse_requests(doc, requests):
    """[(key, spec id, text)] -> {key: (ok, raw, text, message)}."""
    from schedule_master.revit_common import parse_double
    return dict((key, parse_double(doc, spec, text))
                for key, spec, text in requests)
