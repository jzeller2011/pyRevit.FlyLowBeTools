# -*- coding: utf-8 -*-
"""QA/QC view: filter labels, view options, the parameter pane, and rows
the Revit schedule doesn't list."""
from schedule_master import qa
from schedule_master import values as V
from schedule_master.table_model import Cell, Column, Row, TableModel


def make_model(left=(), with_flag=True):
    """Areas: [In schedule], Name, Is Unit? (yes/no), and an extra column."""
    columns = []
    if with_flag:
        flag = Column(0, u"In schedule", lock_reason=qa.IN_SCHEDULE_LOCK,
                      key=qa.IN_SCHEDULE_KEY)
        flag.virtual = True
        columns.append(flag)
    name = Column(len(columns), u"Name", field_id=1, param_id=-10,
                  kind=V.KIND_STRING, key=qa.field_key(-10, False))
    columns.append(name)
    unit = Column(len(columns), u"Is Unit?", field_id=2, param_id=55,
                  kind=V.KIND_YESNO, key=qa.field_key(55, False))
    unit.hidden_field = True
    unit.shown = False
    columns.append(unit)
    extra = Column(len(columns), u"Comments", param_id=-20,
                   kind=V.KIND_STRING, key=qa.field_key(-20, False))
    extra.extra = True
    columns.append(extra)
    rows = []
    for i in range(4):
        out = i in left
        cells = []
        if with_flag:
            cells.append(Cell(None, u"No" if out else u"Yes", V.KIND_NONE))
        cells += [Cell(u"UNIT", u"UNIT", V.KIND_STRING),
                  Cell(0 if out else 1, u"No" if out else u"Yes",
                       V.KIND_YESNO),
                  Cell(u"", u"", V.KIND_STRING)]
        row = Row(100 + i, u"uid-{0}".format(i), None, cells,
                  group_key=(u"UNIT",))
        row.left = out
        row.excluded = [u"Is Unit? equals Yes"] if out else []
        rows.append(row)
    return TableModel(columns, rows, u"Area Schedule", 7)


# ----- filter labels ---------------------------------------------------------

def test_filter_label_reads_like_a_sentence():
    assert qa.filter_label(u"Is Unit?", "Equal", u"Yes") == \
        u"Is Unit? equals Yes"
    assert qa.filter_label(u"Level", "NotEqual", u"") == \
        u"Level does not equal (blank)"


def test_filter_label_without_value():
    assert qa.filter_label(u"Comments", "HasValue", u"x") == \
        u"Comments has a value"


def test_unknown_filter_type_falls_back_to_its_name():
    assert qa.filter_label(u"A", "Mystery", u"1") == u"A Mystery 1"


def test_yes_no_filter_reads_yes_not_1():
    f = {"name": u"Areas - Units", "type": "Equal", "value": u"1",
         "label": u"Areas - Units equals 1"}
    assert qa.yesno_filter_label(f) == u"Areas - Units equals Yes"
    f["value"] = u"0"
    assert qa.yesno_filter_label(f) == u"Areas - Units equals No"
    f["value"] = u"x"
    assert qa.yesno_filter_label(f) == u"Areas - Units equals 1"


def test_exclusion_text_lists_reasons():
    text = qa.exclusion_text([u"Is Unit? equals Yes"])
    assert u"Not in the Revit schedule" in text
    assert u"Is Unit? equals Yes" in text
    assert qa.exclusion_text([]) == u"Not in the Revit schedule."


# ----- view options ----------------------------------------------------------

def test_turning_a_filter_off_never_hides_rows():
    old = qa.ViewOptions()
    new = old.copy()
    new.disabled.add(0)
    assert not new.hides_rows_of(old)
    assert new.shows_excluded()


def test_turning_a_filter_back_on_can_hide_rows():
    old = qa.ViewOptions(disabled={0, 1})
    new = qa.ViewOptions(disabled={1})
    assert new.hides_rows_of(old)


def test_entering_all_areas_shows_more_and_leaving_hides():
    plain = qa.ViewOptions()
    everything = qa.ViewOptions(all_areas=True)
    assert not everything.hides_rows_of(plain)
    assert plain.hides_rows_of(everything)


def test_copy_is_independent():
    old = qa.ViewOptions(disabled={1})
    new = old.copy()
    new.disabled.add(2)
    new.add_extra(u"k", 5, False, u"K")
    assert old.disabled == {1} and old.extra == []


def test_add_extra_once():
    options = qa.ViewOptions()
    options.add_extra(u"k", 5, False, u"K")
    options.add_extra(u"k", 5, False, u"K")
    assert options.extra_keys() == [u"k"]


# ----- parameter pane --------------------------------------------------------

def _available():
    return [
        {"key": qa.field_key(-30, False), "name": u"area", "param_id": -30,
         "is_type": False},
        {"key": qa.field_key(55, False), "name": u"Is Unit?",
         "param_id": 55, "is_type": False},
        {"key": qa.field_key(-40, True), "name": u"Assembly", "param_id": -40,
         "is_type": True},
        {"key": qa.field_key(-20, False), "name": u"Comments",
         "param_id": -20, "is_type": False},
    ]


def test_pane_groups_in_schedule_hidden_then_not_shown():
    model = make_model()
    items = qa.pane_items(_available(), model.columns)
    # Not shown is by name, ignoring case; the tool-only Comments column
    # sits in its alphabetical place there, ticked.
    assert [(i["group"], i["name"]) for i in items] == [
        (qa.GROUP_SCHEDULE, u"Name"),
        (qa.GROUP_HIDDEN, u"Is Unit?"),
        (qa.GROUP_OTHER, u"area"),
        (qa.GROUP_OTHER, u"Assembly"),
        (qa.GROUP_OTHER, u"Comments"),
    ]
    by_name = dict((i["name"], i) for i in items)
    assert by_name[u"Name"]["checked"] and by_name[u"Name"]["column"] == 1
    assert not by_name[u"Is Unit?"]["checked"]
    assert by_name[u"Comments"]["checked"]
    assert by_name[u"Comments"]["tag"] == u"tool only"
    assert by_name[u"area"]["column"] is None
    assert by_name[u"Assembly"]["tag"] == u"type"


def test_tool_only_label_clears_when_unticked():
    """Unticking a tool-only parameter hides its column (it stays read), and
    the "tool only" label goes with it (bug: it used to stay)."""
    model = make_model()
    comments = [c for c in model.columns if c.extra][0]
    comments.shown = False
    by_name = dict((i["name"], i) for i in qa.pane_items(_available(),
                                                         model.columns))
    assert not by_name[u"Comments"]["checked"]
    assert by_name[u"Comments"]["tag"] == u""
    comments.shown = True
    by_name = dict((i["name"], i) for i in qa.pane_items(_available(),
                                                         model.columns))
    assert by_name[u"Comments"]["tag"] == u"tool only"


def test_ticking_never_moves_a_parameter():
    model = make_model()
    before = [i["key"] for i in qa.pane_items(_available(), model.columns)]
    for column in model.columns:
        column.shown = not column.shown   # every tick flipped
    after = [i["key"] for i in qa.pane_items(_available(), model.columns)]
    assert before == after
    # Removing the tool-only column (as before it was added) keeps the
    # order too.
    model.columns.pop()
    again = [i["key"] for i in qa.pane_items(_available(), model.columns)]
    assert again == before


def test_pane_never_lists_the_tools_own_columns():
    items = qa.pane_items([], make_model().columns)
    assert u"In schedule" not in [i["name"] for i in items]


def test_pane_search():
    item = {"name": u"Is Unit?"}
    assert qa.matches(item, u"unit")
    assert qa.matches(item, u"")
    assert not qa.matches(item, u"level")


# ----- rows the schedule doesn't list ---------------------------------------

def test_excluded_rows_stay_editable():
    model = make_model(left=(2,))
    assert model.lock_reason(2, 2) is None
    model.set_text(2, 2, u"Yes")
    assert model.cell_state(2, 2) == u"edited"
    assert model.cell_state(2, 1) == u"left"


def test_excluded_row_tooltip_names_the_filter():
    model = make_model(left=(2,))
    assert u"Is Unit? equals Yes" in model.tooltip(2, 1)


def test_in_schedule_column_is_read_only():
    model = make_model(left=(2,))
    assert model.lock_reason(2, 0) == qa.IN_SCHEDULE_LOCK
    assert model.cell_text(2, 0) == u"No"


def test_saving_an_excluded_row_into_the_schedule_flips_the_flag():
    model = make_model(left=(2,))
    model.set_text(2, 2, u"Yes")
    item = model.save_items()[0]
    model.apply_save_results(
        {item["key"]: {"status": "saved", "raw": 1, "text": u"Yes"}},
        present_ids={100, 101, 102, 103})
    assert not model.rows[2].left
    assert model.rows[2].excluded == []
    assert model.cell_text(2, 0) == u"Yes"
    assert model.cell_state(2, 1) == u""


def test_editing_a_row_out_of_the_schedule_flips_the_flag():
    model = make_model()
    model.apply_save_results({}, present_ids={100, 101, 103})
    assert model.rows[2].left
    assert model.cell_text(2, 0) == u"No"


def test_grouping_never_merges_listed_and_excluded_rows():
    model = make_model(left=(2,))
    model.set_itemized(False)
    assert model.display_count() == 2
    assert [len(model.members(g)) for g in range(2)] == [3, 1]


def test_row_label_skips_the_tools_columns():
    assert make_model().row_label(0) == u"UNIT"


def test_edits_follow_columns_by_key_across_reloads():
    old = make_model(left=(2,))
    old.set_text(2, 2, u"Yes")
    # The fresh read has no In schedule column (filters back on), so every
    # column index shifts by one.
    new = make_model(left=(2,), with_flag=False)
    kept, conflicts, dropped = new.carry_edits_from(old)
    assert (kept, conflicts, dropped) == (1, 0, 0)
    assert (2, 1) in new.edits


def test_schedule_field_key_defaults_to_field_id():
    assert Column(0, u"A", field_id=9).key == u"f9"
    assert Column(0, u"A").key is None


# ----- trimming the parameter list to the schedule --------------------------

def _f(pid, name, is_type=False):
    return {"key": qa.field_key(pid, is_type), "name": name,
            "param_id": pid, "is_type": is_type}


def test_trim_keeps_built_ins_and_drops_other_categories_params():
    fields = [_f(-1, u"Area"), _f(10, u"Window Frame Width"),
              _f(11, u"Areas - Units")]
    kept = qa.trim_available(fields, bound_ids={11}, present_ids=set())
    assert [f["name"] for f in kept] == [u"Area", u"Areas - Units"]


def test_trim_keeps_family_shared_params_the_elements_have():
    fields = [_f(20, u"Leaf Width"), _f(21, u"z Overall Height")]
    kept = qa.trim_available(fields, bound_ids=set(), present_ids={20})
    assert [f["name"] for f in kept] == [u"Leaf Width"]


def test_trim_without_a_category_uses_only_what_elements_have():
    fields = [_f(30, u"A"), _f(31, u"B")]
    kept = qa.trim_available(fields, bound_ids={30, 31}, present_ids={31},
                             category_known=False)
    assert [f["name"] for f in kept] == [u"B"]


def test_trim_lists_each_name_once_preferring_what_elements_have():
    fields = [_f(40, u"Width"), _f(41, u"Width"), _f(42, u"width"),
              _f(43, u"Width", is_type=True)]
    kept = qa.trim_available(fields, bound_ids={40, 41, 42, 43},
                             present_ids={41})
    assert [(f["param_id"], f["is_type"]) for f in kept] == [
        (41, False), (43, True)]


def test_pane_count_reads_none_when_empty():
    assert qa.pane_count(0, 0, u"on") == u"none"
    assert qa.pane_count(2, 3, u"on") == u"2 of 3 on"
    assert qa.pane_count(0, 26, u"shown") == u"0 of 26 shown"


# ----- column order -----------------------------------------------------------

class _Col(object):
    def __init__(self, key):
        self.key = key


def test_display_order_puts_named_keys_first_then_model_order():
    columns = [_Col(u"a"), _Col(u"b"), _Col(u"c"), _Col(u"d")]
    assert qa.display_order(columns, [u"c", u"a"]) == [2, 0, 1, 3]
    assert qa.display_order(columns, []) == [0, 1, 2, 3]
    assert qa.display_order(columns, [u"gone", u"d"]) == [3, 0, 1, 2]


def test_reorder_subset_keeps_other_columns_in_place():
    keys = [u"a", u"x", u"b", u"c", u"y"]
    assert qa.reorder_subset(keys, [u"c", u"a", u"b"]) == [
        u"c", u"x", u"a", u"b", u"y"]


def test_pane_follows_the_dragged_column_order():
    model = make_model()
    shown = [c.key for c in model.columns
             if c.param_id and not c.extra and not c.hidden_field
             and not getattr(c, "virtual", False)]
    items = qa.pane_items(_available(), model.columns,
                          order=list(reversed(shown)))
    names = [i["name"] for i in items if i["group"] == qa.GROUP_SCHEDULE]
    plain = [i["name"] for i in qa.pane_items(_available(), model.columns)
             if i["group"] == qa.GROUP_SCHEDULE]
    assert names == list(reversed(plain))


def test_view_options_copy_keeps_the_order():
    options = qa.ViewOptions(order=[u"a", u"b"])
    clone = options.copy()
    clone.order.append(u"c")
    assert options.order == [u"a", u"b"]


def test_move_to_drops_before_or_after_the_target():
    keys = [u"a", u"b", u"c", u"d"]
    assert qa.move_to(keys, u"d", u"b") == [u"a", u"d", u"b", u"c"]
    assert qa.move_to(keys, u"a", u"c", after=True) == [u"b", u"c", u"a",
                                                        u"d"]
    assert qa.move_to(keys, u"b", u"b") == keys
    assert qa.move_to(keys, u"x", u"b") == keys
