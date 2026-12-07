"""Editors that match Revit's schedule: list-only cells (Workset, Phase,
Level...), Yes/No checkboxes and text suggestions."""
from schedule_master import choices as CH
from schedule_master import values as V
from schedule_master.choices import Choices, observed_choices, settle_columns
from schedule_master.table_model import (
    EDITOR_CHECK, EDITOR_LIST, EDITOR_SUGGEST, EDITOR_TEXT, INVALID, OK,
    VARIES, Cell, Column, Row, TableModel,
)

# Columns: 0 Name (string), 1 Workset (integer, list), 2 Occupied (yes/no),
#          3 Base level (element, list), 4 Count (integer), 5 Host (element,
#          no list)
WORKSETS = [(0, u"Shared Levels and Grids"), (10, u"Interior"),
            (11, u"Exterior")]
LEVELS = [(311, u"Level 1"), (312, u"Level 2")]


def make_model(n=4):
    columns = [
        Column(0, u"Name", field_id=1, param_id=-1, kind=V.KIND_STRING),
        Column(1, u"Workset", field_id=2, param_id=-2, kind=V.KIND_INTEGER),
        Column(2, u"Occupied", field_id=3, param_id=-3, kind=V.KIND_YESNO),
        Column(3, u"Base Level", field_id=4, param_id=-4,
               kind=V.KIND_ELEMENT),
        Column(4, u"Count", field_id=5, param_id=-5, kind=V.KIND_INTEGER),
        Column(5, u"Host", field_id=6, param_id=-6, kind=V.KIND_ELEMENT),
    ]
    columns[1].choices = Choices(WORKSETS, u"workset")
    columns[3].choices = Choices(LEVELS, u"level")
    rows = []
    for i in range(n):
        rows.append(Row(100 + i, u"uid-{0}".format(i), None, [
            Cell(u"Room {0}".format(i), u"Room {0}".format(i), V.KIND_STRING),
            Cell(10, u"Interior", V.KIND_INTEGER),
            Cell(0, u"No", V.KIND_YESNO),
            Cell(311, u"Level 1", V.KIND_ELEMENT),
            Cell(i, u"{0}".format(i), V.KIND_INTEGER),
            Cell(77, u"Wall 1", V.KIND_ELEMENT, lock=CH.ELEMENT_LOCK),
        ]))
    rows[1].cells[0] = Cell(u"Office", u"Office", V.KIND_STRING)
    return TableModel(columns, rows, u"Rooms")


ROWS = list(range(4))
COLS = list(range(6))


# ----- Choices ---------------------------------------------------------------

def test_match_ignores_case_and_spaces():
    ch = Choices(WORKSETS, u"workset")
    parsed = ch.match(u"  exterior ")
    assert parsed.ok and parsed.raw == 11 and parsed.text == u"Exterior"


def test_off_list_name_is_refused_with_the_noun():
    parsed = Choices(WORKSETS, u"workset").match(u"Kitchen")
    assert not parsed.ok
    assert u"'Kitchen' isn't a workset" in parsed.message


def test_blank_is_refused():
    assert not Choices(WORKSETS, u"workset").match(u"").ok


def test_copied_spec_must_match_raw_and_label():
    ch = Choices(WORKSETS, u"workset")
    assert ch.accepts_spec(("raw", V.KIND_INTEGER, 10, u"Interior")) == (
        10, u"Interior")
    # A plain 10 copied from a number column doesn't name workset 10.
    assert ch.accepts_spec(("raw", V.KIND_INTEGER, 10, u"10")) is None
    assert ch.accepts_spec(("text", u"Interior")) is None


def test_observed_choices_only_for_named_integers():
    plain = [Cell(1, u"1", V.KIND_INTEGER), Cell(1000, u"1,000",
                                                  V.KIND_INTEGER)]
    assert observed_choices(plain) is None
    named = [Cell(1, u"Interior", V.KIND_INTEGER),
             Cell(0, u"Exterior", V.KIND_INTEGER),
             Cell(1, u"Interior", V.KIND_INTEGER)]
    ch = observed_choices(named)
    assert ch.labels() == [u"Exterior", u"Interior"]
    assert ch.match(u"interior").raw == 1


def test_suggestions_are_distinct_sorted_and_skip_blanks():
    assert CH.suggestions([u"B", u"", u"a", u"B", u"  ", u"Room 10",
                           u"Room 9"]) == [u"a", u"B", u"Room 9", u"Room 10"]
    assert len(CH.suggestions([u"x{0}".format(i) for i in range(500)])) == \
        CH.SUGGESTION_LIMIT


def test_settle_locks_element_columns_without_a_list():
    columns = [Column(0, u"Host", field_id=1, param_id=-1,
                      kind=V.KIND_ELEMENT)]
    rows = [Row(1, cells=[Cell(5, u"Wall", V.KIND_ELEMENT)])]
    settle_columns(columns, rows)
    assert rows[0].cells[0].lock == CH.ELEMENT_LOCK


def test_settle_offers_the_empty_value_a_list_cell_shows():
    columns = [Column(0, u"Top", field_id=1, param_id=-1,
                      kind=V.KIND_ELEMENT)]
    columns[0].choices = Choices(LEVELS, u"level")
    rows = [Row(1, cells=[Cell(CH.NO_ELEMENT, u"Unconnected",
                               V.KIND_ELEMENT)])]
    settle_columns(columns, rows)
    assert columns[0].choices.label(CH.NO_ELEMENT) == u"Unconnected"
    assert rows[0].cells[0].lock is None


def test_settle_gives_named_integers_a_list():
    columns = [Column(0, u"Function", field_id=1, param_id=-1,
                      kind=V.KIND_INTEGER)]
    rows = [Row(1, cells=[Cell(1, u"Interior", V.KIND_INTEGER)]),
            Row(2, cells=[Cell(0, u"Exterior", V.KIND_INTEGER)])]
    settle_columns(columns, rows)
    assert columns[0].choices.labels() == [u"Exterior", u"Interior"]


# ----- editors ---------------------------------------------------------------

def test_editor_per_column():
    model = make_model()
    assert [model.editor(c) for c in range(6)] == [
        EDITOR_SUGGEST, EDITOR_LIST, EDITOR_CHECK, EDITOR_LIST, EDITOR_TEXT,
        None]
    model.columns[5].lock_reason = None  # still no list: the cells are locked
    assert model.lock_reason(0, 5) == CH.ELEMENT_LOCK


def test_dropdown_items():
    model = make_model()
    assert model.dropdown(1) == [u"Shared Levels and Grids", u"Interior",
                                 u"Exterior"]
    assert model.dropdown(2) == [u"Yes", u"No"]
    assert model.dropdown(0) == [u"Office", u"Room 0", u"Room 2", u"Room 3"]
    assert model.dropdown(4) == []


# ----- the workset bug -------------------------------------------------------

def test_typing_a_workset_name_saves_its_id():
    """The bug: the name went into the integer ("not a whole number")."""
    model = make_model()
    model.set_text(0, 1, u"Exterior")
    edit = model.edits[(0, 1)]
    assert edit.state == OK and edit.raw == 11 and edit.text == u"Exterior"
    item = model.save_items()[0]
    assert item["raw"] == 11 and item["kind"] == V.KIND_INTEGER


def test_typed_off_list_value_is_refused_before_it_reaches_the_model():
    model = make_model()
    assert not model.accepts(1, u"Kitchen")
    assert model.accepts(1, u"exterior")
    assert model.accepts(1, VARIES)
    assert u"Kept the original value" in model.reject_message(1, u"Kitchen")
    assert not model.accepts(2, u"maybe")
    assert model.accepts(0, u"anything at all")
    assert model.accepts(4, u"not a number")  # shows red, as before


def test_pasted_off_list_value_is_flagged_not_saved():
    model = make_model()
    block = [[("text", u"Exterior")], [("text", u"Kitchen")]]
    model.paste(block, [(0, 1)], ROWS, COLS)
    assert model.edits[(0, 1)].raw == 11
    bad = model.edits[(1, 1)]
    assert bad.state == INVALID and bad.text == u"Kitchen"
    assert u"isn't a workset" in bad.message
    assert model.cell_state(1, 1) == u"invalid"
    assert [i["rows"] for i in model.save_items()] == [[0]]
    assert model.invalid_count() == 1


def test_fill_down_a_list_value_copies_it_never_counts():
    model = make_model()
    model.set_text(0, 1, u"Exterior")
    model.fill([(r, 1) for r in range(4)], ROWS, COLS, "down")
    assert all(model.edits[(r, 1)].raw == 11 for r in range(4))
    model.undo()
    model.undo()
    model.set_text(0, 3, u"Level 2")
    model.fill_drag((0, 3, 0, 3), (0, 3, 3, 3), ROWS, COLS)
    assert [model.edits[(r, 3)].raw for r in range(4)] == [312] * 4


def test_list_value_copies_by_name():
    model = make_model()
    texts, specs = model.copy_block([(0, 1)], ROWS, COLS)
    assert specs == [[("text", u"Interior")]]
    # Into a number column it lands as the name (invalid there), never as
    # the workset's id.
    model.paste(specs, [(0, 4)], ROWS, COLS)
    assert model.edits[(0, 4)].state == INVALID


def test_element_list_round_trip():
    model = make_model()
    model.set_text(2, 3, u"level 2")
    edit = model.edits[(2, 3)]
    assert edit.raw == 312 and edit.text == u"Level 2"
    model.set_text(2, 3, u"Level 1")  # back to the model value
    assert (2, 3) not in model.edits


# ----- Yes/No ----------------------------------------------------------------

def test_checkbox_click_toggles():
    model = make_model()
    model.toggle_yesno(0, 2)
    assert model.edits[(0, 2)].raw == 1
    model.toggle_yesno(0, 2)
    assert (0, 2) not in model.edits


def test_space_ticks_selection_then_unticks_it():
    model = make_model()
    selected = [(0, 2), (1, 2), (2, 0)]  # a text cell is left alone
    model.toggle_yesno_cells(selected, ROWS, COLS)
    assert model.edits[(0, 2)].raw == 1 and model.edits[(1, 2)].raw == 1
    assert (2, 0) not in model.edits
    model.toggle_yesno_cells(selected, ROWS, COLS)
    assert (0, 2) not in model.edits and (1, 2) not in model.edits
    model.undo()
    assert model.edits[(0, 2)].raw == 1


def test_yesno_paste_and_fill_still_work():
    model = make_model()
    model.paste([[("text", u"1")], [("text", u"true")], [("text", u"Y")]],
                [(0, 2)], ROWS, COLS)
    assert [model.edits[(r, 2)].raw for r in range(3)] == [1, 1, 1]
    model.fill_drag((0, 2, 0, 2), (0, 2, 3, 2), ROWS, COLS)
    assert model.edits[(3, 2)].raw == 1


def test_grouped_checkbox_sets_every_element():
    model = make_model()
    for row in model.rows:
        row.group_key = (u"same",)
    model.set_itemized(False)
    model.rows[1].cells[2] = Cell(1, u"Yes", V.KIND_YESNO)
    assert model.cell_text(0, 2) == VARIES
    model.toggle_yesno(0, 2)  # in-between ticks them all
    assert model.cell_text(0, 2) == u"Yes"
