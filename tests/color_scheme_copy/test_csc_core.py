# -*- coding: utf-8 -*-
"""ColorSchemeCopy pure-Python core: entry plans, groups, report text."""
import pytest

from flylow_colorscheme import entries as E, groups as G, hints as H


def entry(value, color=(1, 2, 3), in_use=False, storage="string",
          pattern=7, visible=True, caption=None):
    return {"storage": storage, "value": value, "color": color,
            "pattern": pattern, "visible": visible,
            "caption": value if caption is None else caption,
            "in_use": in_use}


def values(result):
    return [e["value"] for e in result["entries"]]


# ----- value keys ----------------------------------------------------------

def test_value_keys_compare_by_storage():
    assert E.value_key(entry(u"1BR")) == E.value_key(entry(u"1BR"))
    assert E.value_key(entry(u"1BR")) != E.value_key(entry(u"1br"))
    a = entry(10.0000001, storage="double")
    b = entry(10.0, storage="double")
    assert E.value_key(a) == E.value_key(b)
    assert E.value_key(entry(5, storage="integer")) != \
        E.value_key(entry(5, storage="elementid"))


# ----- Replace -------------------------------------------------------------

def test_replace_into_empty_target_copies_everything_in_order():
    src = [entry(u"STUDIO"), entry(u"1BR"), entry(u"2BR")]
    result = E.plan(src, [], E.REPLACE)
    assert values(result) == [u"STUDIO", u"1BR", u"2BR"]
    assert result["added"] == 3
    assert not any(e["in_use"] for e in result["entries"])


def test_replace_recolours_matches_and_removes_unused_extras():
    src = [entry(u"A", (9, 9, 9)), entry(u"B")]
    tgt = [entry(u"B"), entry(u"A", (0, 0, 0), in_use=True), entry(u"Z")]
    result = E.plan(src, tgt, E.REPLACE)
    assert values(result) == [u"A", u"B"]
    assert result["updated"] == 1 and result["unchanged"] == 1
    assert result["removed"] == 1
    a = result["entries"][0]
    assert a["color"] == (9, 9, 9) and a["in_use"] is True


def test_replace_keeps_in_use_extras_at_the_end_unchanged():
    src = [entry(u"A")]
    tgt = [entry(u"LOBBY", (5, 5, 5), in_use=True), entry(u"A")]
    result = E.plan(src, tgt, E.REPLACE)
    assert values(result) == [u"A", u"LOBBY"]
    assert result["kept_in_use"] == 1
    assert result["entries"][1]["color"] == (5, 5, 5)


def test_replace_copies_pattern_visibility_and_caption():
    src = [entry(u"A", pattern=11, visible=False, caption=u"Apt A")]
    tgt = [entry(u"A")]
    out = E.plan(src, tgt, E.REPLACE)["entries"][0]
    assert (out["pattern"], out["visible"], out["caption"]) == \
        (11, False, u"Apt A")


# ----- Merge ---------------------------------------------------------------

def test_merge_keeps_target_order_and_appends_new_values():
    src = [entry(u"A", (9, 9, 9)), entry(u"NEW")]
    tgt = [entry(u"Z"), entry(u"A")]
    result = E.plan(src, tgt, E.MERGE)
    assert values(result) == [u"Z", u"A", u"NEW"]
    assert result["entries"][1]["color"] == (9, 9, 9)
    assert (result["added"], result["updated"], result["kept"],
            result["removed"]) == (1, 1, 1, 0)


def test_merge_with_identical_target_changes_nothing():
    src = [entry(u"A"), entry(u"B")]
    result = E.plan(src, [dict(e) for e in src], E.MERGE)
    assert result["unchanged"] == 2
    assert not E.changes_anything(result)


def test_unknown_mode_raises():
    with pytest.raises(ValueError):
        E.plan([], [], "swap")


def test_duplicate_source_values_are_copied_once():
    result = E.plan([entry(u"A"), entry(u"A", (4, 4, 4))], [], E.REPLACE)
    assert values(result) == [u"A"]


# ----- groups --------------------------------------------------------------

def group(schemes, kind="rooms"):
    return {"key": (1, -1), "kind": kind, "label": G.label(kind, u"X"),
            "schemes": schemes}


def test_labels_match_revit():
    assert G.label("areas", u"Rentable") == u"Areas (Rentable)"
    assert G.label("rooms") == u"Rooms"
    assert G.label("spaces") == u"Spaces"


def test_action_update_create_source_and_no_base():
    g = group([{"id": 1, "name": u"Legend"}, {"id": 2, "name": u"Other"}])
    assert G.action(g, u"legend", 99) == (G.UPDATE, g["schemes"][0])
    assert G.action(g, u"Legend", 1)[0] == G.SKIP_SOURCE
    assert G.action(g, u"New", 1) == (G.CREATE, None)
    assert G.action(group([]), u"New", 1) == (G.NO_BASE, None)


def test_base_scheme_prefers_by_value():
    g = group([{"id": 1, "name": u"A", "by_range": True},
               {"id": 2, "name": u"B", "by_range": False}])
    assert G.base_scheme(g)["id"] == 2
    assert G.base_scheme(group([])) is None


def test_check_name():
    assert G.check_name(u"  Rentable Legend ") == (True, u"Rentable Legend")
    assert G.check_name(u" ")[0] is False
    ok, msg = G.check_name(u"A:B")
    assert not ok and u":" in msg


def test_match_parameter_by_id_then_name():
    supported = [{"id": -1001, "name": u"Name"},
                 {"id": 55, "name": u"Unit Type"}]
    assert G.match_parameter({"id": -1001, "name": u"x"}, supported)["id"] \
        == -1001
    assert G.match_parameter({"id": 77, "name": u"unit type"},
                             supported)["id"] == 55
    assert G.match_parameter({"id": 77, "name": u"Rent"}, supported) is None


# ----- report text ---------------------------------------------------------

def test_summary_lines():
    results = [
        (u"Rooms", {"status": "created", "name": u"Legend", "added": 3,
                    "updated": 0, "removed": 0, "kept_in_use": 2}),
        (u"Spaces", {"status": "skipped",
                     "reason": u"no Unit Type parameter"}),
    ]
    lines = H.summary(results)
    assert lines[0] == (u"Rooms: created “Legend”, 3 added; "
                        u"2 values in use kept.")
    assert lines[1] == u"Spaces: skipped (no Unit Type parameter)."
    assert lines[-1].startswith(u"Ctrl+Z")


def test_summary_without_changes_has_no_undo_line():
    lines = H.summary([(u"Rooms", {"status": "failed", "reason": u"x"})])
    assert lines == [u"Rooms: unable to copy (x)."]


def test_problems_text_asks_to_continue_only_when_something_can_run():
    text = H.problems_text([(u"Spaces", u"no Unit Type parameter")], 2)
    assert text.endswith(u"Copy to the other 2 targets anyway?")
    assert u"anyway" not in H.problems_text([(u"Spaces", u"x")], 0)


def test_copy_others_label_names_the_outcome():
    assert H.copy_others_label(1) == u"Copy to 1 target"
    assert H.copy_others_label(3) == u"Copy to 3 targets"


def test_source_text():
    assert u"By range" in H.source_text(u"T", u"Name", 3, by_range=True)
    assert H.source_text(u"T", u"Name", 1).endswith(u"1 entry")
