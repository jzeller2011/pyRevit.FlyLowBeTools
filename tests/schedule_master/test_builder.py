# -*- coding: utf-8 -*-
"""Builder mode: parameter references, the tool's filters, saved views."""
import json

from schedule_master import builder as B
from schedule_master import qa
from schedule_master import values as V
from schedule_master.table_model import Cell, Column

AVAILABLE = [
    {"key": u"p-1002052:inst", "name": u"Family and Type",
     "param_id": -1002052, "is_type": False, "guid": None},
    {"key": u"p-1001203:inst", "name": u"Mark", "param_id": -1001203,
     "is_type": False, "guid": None},
    {"key": u"p501:inst", "name": u"Fire Rating", "param_id": 501,
     "is_type": False, "guid": u"AB12-CD"},
    {"key": u"p502:type", "name": u"Finish", "param_id": 502,
     "is_type": True, "guid": None},
    {"key": u"p503:inst", "name": u"Finish", "param_id": 503,
     "is_type": False, "guid": None},
]


# ----- references -----------------------------------------------------------

def test_builtin_ref_resolves_by_id_even_if_renamed():
    ref = B.ref_of(AVAILABLE[1])
    assert ref == {"name": u"Mark", "is_type": False, "bip": -1001203,
                   "guid": None}
    ref["name"] = u"Kennzeichen"  # another language
    assert B.resolve(ref, AVAILABLE)["key"] == u"p-1001203:inst"


def test_shared_ref_resolves_by_guid_across_projects():
    other_project = [dict(AVAILABLE[2], param_id=9999, key=u"p9999:inst",
                          name=u"Fire rating (old)")]
    ref = B.ref_of(AVAILABLE[2])
    assert ref["bip"] is None and ref["guid"] == u"AB12-CD"
    assert B.resolve(ref, other_project)["param_id"] == 9999


def test_project_ref_resolves_by_name_and_instance_or_type():
    type_ref = {"name": u"finish ", "is_type": True, "bip": None,
                "guid": None}
    inst_ref = dict(type_ref, is_type=False)
    assert B.resolve(type_ref, AVAILABLE)["key"] == u"p502:type"
    assert B.resolve(inst_ref, AVAILABLE)["key"] == u"p503:inst"


def test_missing_ref_is_none():
    assert B.resolve({"name": u"Nope", "is_type": False, "bip": None,
                      "guid": None}, AVAILABLE) is None


def test_ref_label_marks_type():
    assert B.ref_label(B.ref_of(AVAILABLE[3])) == u"Finish (type)"
    assert B.ref_label(B.ref_of(AVAILABLE[1])) == u"Mark"


# ----- filters --------------------------------------------------------------

def test_rule_labels():
    ref = B.ref_of(AVAILABLE[1])
    assert B.rule_label(B.make_rule(ref, "Equal", u"C1")) == u"Mark equals C1"
    assert B.rule_label(B.make_rule(ref, "HasNoValue", u"ignored")) == \
        u"Mark has no value"
    assert B.rule_label(B.make_rule(ref, "Equal", u"")) == \
        u"Mark equals (blank)"


def test_no_value_rule_drops_its_value():
    rule = B.make_rule(B.ref_of(AVAILABLE[1]), "HasValue", u"x")
    assert rule["value"] == u""


def test_text_filters_ignore_case():
    k = V.KIND_STRING
    assert B.passes("Contains", k, u"Level 2", u"Level 2", u"level")
    assert not B.passes("NotContains", k, u"Level 2", u"Level 2", u"LEVEL")
    assert B.passes("BeginsWith", k, u"C-101", u"C-101", u"c-")
    assert B.passes("EndsWith", k, u"C-101", u"C-101", u"01")
    assert B.passes("Equal", k, u"Steel", u"steel ", u"STEEL")
    assert B.passes("NotEqual", k, u"Steel", u"Steel", u"Wood")


def test_has_value():
    assert B.passes("HasValue", V.KIND_STRING, u"x", u"x", u"")
    assert not B.passes("HasValue", V.KIND_STRING, u"", u"  ", u"")
    assert B.passes("HasNoValue", V.KIND_NONE, None, u"", u"")


def test_lengths_compare_on_the_parsed_value():
    k = V.KIND_DOUBLE
    # 10' cell vs a filter typed as 10'-0" that Revit parsed to 10.0
    assert B.passes("Equal", k, 10.0, u"10' - 0\"", u"10'", 10.0)
    assert B.passes("GreaterThan", k, 12.5, u"12' - 6\"", u"10'", 10.0)
    assert not B.passes("LessThan", k, 12.5, u"12' - 6\"", u"10'", 10.0)
    assert B.passes("GreaterThanOrEqual", k, 10.0, u"10'", u"10'", 10.0)


def test_numbers_without_a_parsed_value_compare_by_leading_number():
    k = V.KIND_DOUBLE
    assert B.passes("GreaterThan", k, 3.2, u"3.2 m", u"3", None)
    assert not B.passes("LessThan", k, 3.2, u"3.2 m", u"3", None)
    # A blank cell never passes a comparison.
    assert not B.passes("LessThan", k, None, u"", u"3", None)


def test_yesno_and_list_values_compare_raw():
    assert B.passes("Equal", V.KIND_YESNO, 1, u"Yes", u"yes",
                    B.value_raw(V.KIND_YESNO, u"yes"))
    assert B.passes("NotEqual", V.KIND_YESNO, 0, u"No", u"Yes", 1)
    # A level: raw is the element id found from a cell showing that name.
    cells = [Cell(311, u"Level 1", V.KIND_ELEMENT),
             Cell(312, u"Level 2", V.KIND_ELEMENT)]
    raw = B.raw_from_cells(cells, u"level 2")
    assert raw == 312
    assert B.passes("Equal", V.KIND_ELEMENT, 312, u"Level 2", u"level 2",
                    raw)
    assert not B.passes("Equal", V.KIND_ELEMENT, 311, u"Level 1",
                        u"level 2", raw)


def test_value_raw():
    assert B.value_raw(V.KIND_YESNO, u"No") == 0
    assert B.value_raw(V.KIND_INTEGER, u"1,200") == 1200
    assert B.value_raw(V.KIND_INTEGER, u"abc") is None
    assert B.value_raw(V.KIND_STRING, u"x") is None


# ----- working views --------------------------------------------------------

def _state():
    fields = [dict(B.ref_of(AVAILABLE[0]), shown=True),
              dict(B.ref_of(AVAILABLE[3]), shown=False)]
    rules = [B.make_rule(B.ref_of(AVAILABLE[1]), "BeginsWith", u"C")]
    return B.BuilderState({"id": -2000100, "name": u"Columns"}, u"Col QA",
                          fields, rules)


def test_state_copy_is_deep():
    state = _state()
    clone = state.copy()
    clone.rules[0]["on"] = False
    clone.fields[0]["shown"] = False
    clone.rules[0]["field"]["name"] = u"x"
    assert state.rules[0]["on"] and state.fields[0]["shown"]
    assert state.rules[0]["field"]["name"] == u"Mark"


def test_title_and_token():
    state = _state()
    assert state.title() == u"Col QA"
    state.name = None
    assert state.title() == u"No workspace"
    assert state.token() == u"builder:-2000100"
    assert B.is_token(state.token()) and not B.is_token(12345)


def test_stricter_filters_can_hide_rows():
    old = _state()
    same = old.copy()
    assert not same.stricter_than(old)
    off = old.copy()
    off.rules[0]["on"] = False
    assert not off.stricter_than(old)      # fewer filters: more rows
    assert old.stricter_than(off)          # switched back on
    changed = old.copy()
    changed.rules[0]["value"] = u"D"
    assert changed.stricter_than(old)
    added = old.copy()
    added.rules.append(B.make_rule(B.ref_of(AVAILABLE[2]), "HasValue"))
    assert added.stricter_than(old)


def test_view_options_carry_the_builder_state():
    options = qa.ViewOptions(builder=_state())
    clone = options.copy()
    clone.builder.rules.append(B.make_rule(B.ref_of(AVAILABLE[2]),
                                           "HasValue"))
    assert len(options.builder.rules) == 1
    assert clone.hides_rows_of(options)
    assert not options.hides_rows_of(clone)
    assert not options.shows_excluded()


def _fields(*indexes, **kw):
    out = []
    for i in indexes:
        field = B.ref_of(AVAILABLE[i])
        field["shown"] = True
        out.append(field)
    return out


def test_add_field_appends_once_and_reshows_a_hidden_one():
    state = B.BuilderState({"id": -2000100, "name": u"Columns"},
                           fields=_fields(0))
    assert state.add_field(B.ref_of(AVAILABLE[1]))
    assert not state.add_field(B.ref_of(AVAILABLE[1]))
    assert [f["name"] for f in state.fields] == [u"Family and Type", u"Mark"]
    state.fields[0]["shown"] = False
    assert state.add_field(B.ref_of(AVAILABLE[0]))
    assert state.fields[0]["shown"] is True


def test_remove_field():
    state = B.BuilderState({"id": 1, "name": u"C"}, fields=_fields(0, 1))
    state.remove_field(B.ref_of(AVAILABLE[0]))
    assert [f["name"] for f in state.fields] == [u"Mark"]
    state.remove_field(B.ref_of(AVAILABLE[2]))  # not there: no error
    assert len(state.fields) == 1


def test_field_keys_follow_field_order_and_skip_missing():
    missing = {"name": u"Gone", "is_type": False, "bip": None,
               "guid": None, "shown": True}
    state = B.BuilderState({"id": 1, "name": u"C"},
                           fields=_fields(2, 0) + [missing])
    assert state.field_keys(AVAILABLE) == [u"p501:inst", u"p-1002052:inst"]
    assert [f["name"] for f in state.present_fields(AVAILABLE)] == [
        u"Fire Rating", u"Family and Type"]


def test_reorder_to_keys_keeps_missing_fields_at_the_end():
    missing = {"name": u"Gone", "is_type": False, "bip": None,
               "guid": None, "shown": True}
    state = B.BuilderState({"id": 1, "name": u"C"},
                           fields=_fields(0, 1) + [missing] + _fields(2))
    state.reorder_to_keys([u"p501:inst", u"p-1002052:inst",
                           u"p-1001203:inst"], AVAILABLE)
    assert [f["name"] for f in state.fields] == [
        u"Fire Rating", u"Family and Type", u"Mark", u"Gone"]


def test_sorts_round_trip_and_copy_is_independent(tmp_path):
    state = B.BuilderState({"id": -2000100, "name": u"Columns"}, u"QA",
                           fields=_fields(0),
                           sorts=[{"field": B.ref_of(AVAILABLE[1]),
                                   "desc": True}])
    clone = state.copy()
    clone.sorts[0]["desc"] = False
    assert state.sorts[0]["desc"] is True
    path = str(tmp_path / "views.json")
    B.save(path, {u"QA": state})
    loaded = B.load(path)[u"QA"]
    assert loaded.sorts == [{"field": B.ref_of(AVAILABLE[1]), "desc": True}]


def test_old_workspaces_without_sorts_still_load():
    data = {"category": {"id": 1, "name": u"Walls"}, "fields": [],
            "rules": []}
    assert B.BuilderState.from_dict(u"Old", data).sorts == []


def test_sort_label():
    sort = {"field": B.ref_of(AVAILABLE[3]), "desc": True}
    assert B.sort_label(sort) == u"Finish (type), descending"


def test_sort_key_orders_like_revit():
    texts = [u"Level 10", u"", u"level 2", u"Level 1"]
    ordered = sorted(texts, key=lambda t: B.sort_key(V.KIND_STRING, None, t))
    assert ordered == [u"", u"Level 1", u"level 2", u"Level 10"]
    # Numbers and lengths by value, not by their text.
    cells = [(u"10' - 0\"", 10.0), (u"9' - 6\"", 9.5), (u"", None)]
    ordered = sorted(cells, key=lambda c: B.sort_key(V.KIND_DOUBLE, c[1],
                                                     c[0]))
    assert [c[0] for c in ordered] == [u"", u"9' - 6\"", u"10' - 0\""]


def test_move_clamps_at_the_ends():
    assert B.move([1, 2, 3], 0, -1) == [1, 2, 3]
    assert B.move([1, 2, 3], 0, 1) == [2, 1, 3]
    assert B.move([1, 2, 3], 2, 1) == [1, 2, 3]
    assert B.move([1, 2, 3], 5, 1) == [1, 2, 3]


def test_unique_name():
    assert B.unique_name(u"Columns", [u"Doors"]) == u"Columns"
    assert B.unique_name(u"Columns", [u"columns", u"Columns 2"]) == \
        u"Columns 3"
    assert B.unique_name(u"  ", []) == u"Schedule"


def test_workspace_dropdown_lists_every_workspace_by_name():
    views = {u"b check": _state(), u"A check": _state()}
    entries = B.workspace_entries(views)
    assert [e[0] for e in entries] == [u"A check", u"b check"]
    assert entries[0][1] == u"A check  ·  Columns"


def test_category_dropdown_shows_counts_including_empty():
    entries = B.category_entries([(-2000100, u"Columns", 24),
                                  (-2000023, u"Doors", 0)])
    assert entries == [(-2000100, u"Columns  (24)"),
                       (-2000023, u"Doors  (0)")]


# ----- the per-user file ----------------------------------------------------

def test_save_and_load_round_trip(tmp_path):
    path = str(tmp_path / "sub" / B.FILE_NAME)
    B.save(path, {u"Col QA": _state()})
    loaded = B.load(path)
    assert list(loaded) == [u"Col QA"]
    state = loaded[u"Col QA"]
    assert state.name == u"Col QA"
    assert state.category == {"id": -2000100, "name": u"Columns"}
    assert [f["shown"] for f in state.fields] == [True, False]
    assert state.rules[0]["op"] == "BeginsWith"
    assert state.rules[0]["field"]["bip"] == -1001203
    with open(path) as handle:
        assert json.load(handle)["version"] == B.VERSION


def test_missing_file_is_empty(tmp_path):
    assert B.load(str(tmp_path / "none.json")) == {}


def test_damaged_file_raises_rather_than_being_overwritten(tmp_path):
    path = tmp_path / B.FILE_NAME
    path.write_text(u"{not json")
    try:
        B.load(str(path))
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_unreadable_entries_and_unknown_operators_are_skipped(tmp_path):
    path = tmp_path / B.FILE_NAME
    good = _state().to_dict()
    good["rules"].append({"field": good["rules"][0]["field"], "op": "Weird",
                          "value": u"x"})
    path.write_text(json.dumps({"version": 1, "views": {
        u"ok": good, u"bad": {"fields": []}}}))
    loaded = B.load(str(path))
    assert list(loaded) == [u"ok"]
    assert len(loaded[u"ok"].rules) == 1


def test_default_path_is_per_user(monkeypatch):
    monkeypatch.setenv("APPDATA", "/users/me/AppData/Roaming")
    path = B.default_path().replace("\\", "/")
    assert path == ("/users/me/AppData/Roaming/pyRevit/FlyLowBeTools/"
                    + B.FILE_NAME)


# ----- pane -----------------------------------------------------------------

def test_pane_tags_added_columns_with_the_given_word():
    view = Column(0, u"Family and Type", param_id=-1002052,
                  key=u"p-1002052:inst")
    added = Column(1, u"Finish", param_id=502, is_type=True,
                   key=u"p502:type")
    added.extra = True
    items = qa.pane_items(AVAILABLE, [view, added], extra_tag=u"added")
    finish = [i for i in items if i["key"] == u"p502:type"][0]
    assert finish["tag"] == u"added · type"
    assert [i["group"] for i in items if i["key"] == u"p-1002052:inst"] == \
        [qa.GROUP_SCHEDULE]


class _NetInt64(object):
    """Stands in for System.Int64 (ElementId.Value in IronPython), which
    json can't write: Aaron's 'Couldn't save your workspaces' crash."""

    def __init__(self, value):
        self.value = value

    def __int__(self):
        return self.value

    def __lt__(self, other):
        return self.value < other


def test_save_handles_dotnet_ids(tmp_path):
    entry = dict(AVAILABLE[1], param_id=_NetInt64(-1001203))
    ref = B.ref_of(entry)
    state = B.BuilderState({"id": _NetInt64(-2000100), "name": u"Columns"},
                           u"Col QA", [dict(ref, shown=True)],
                           [B.make_rule(ref, "HasValue")])
    path = str(tmp_path / B.FILE_NAME)
    B.save(path, {u"Col QA": state})
    loaded = B.load(path)[u"Col QA"]
    assert loaded.category["id"] == -2000100
    assert loaded.fields[0]["bip"] == -1001203
    assert loaded.rules[0]["field"]["bip"] == -1001203
