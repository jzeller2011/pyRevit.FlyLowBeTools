# -*- coding: utf-8 -*-
from flylow_areas import geometry as G, hints, params, rules as R
from flylow_areas.geometry import Seg


def test_defaults_match_spec():
    assert R.DEFAULTS == {"exterior": "exterior_face",
                          "interior": "centerline", "tag": True}


def test_tag_choice_is_remembered():
    saved = R.remember({}, u"Gross", {"exterior": "centerline",
                                      "interior": "centerline", "tag": False})
    assert R.for_scheme(R.load(R.dump(saved)), u"Gross")["tag"] is False
    assert R.clean({"tag": "yes"})["tag"] is True


def test_offsets_from_finish_face():
    rules = {"exterior": "exterior_face", "interior": "centerline"}
    assert R.offset_for(True, 1.0, rules) == 1.0
    assert R.offset_for(False, 0.5, rules) == 0.25
    both = {"exterior": "interior_face", "interior": "both_faces"}
    assert R.offset_for(True, 1.0, both) == 0.0
    assert R.offset_for(False, 0.5, both) == 0.0


def test_no_wall_means_no_offset():
    assert R.offset_for(True, None, R.DEFAULTS) == 0.0
    assert R.offset_for(False, 0, R.DEFAULTS) == 0.0


def test_saved_rules_round_trip_per_scheme():
    saved = R.remember({}, u"Rentable", {"exterior": "centerline",
                                         "interior": "both_faces"})
    back = R.load(R.dump(saved))
    assert R.for_scheme(back, u"Rentable")["interior"] == "both_faces"
    assert R.for_scheme(back, u"Gross Building") == R.DEFAULTS


def test_bad_saved_text_falls_back():
    assert R.load("not json") == {}
    assert R.load('{"schemes": {"A": {"exterior": "bogus"}}}') == {
        "A": R.DEFAULTS}


def test_params_blank_leaves_alone():
    assert params.parse("text", u"  ") == (True, None)
    assert params.parse("yesno", None) == (True, None)
    assert params.parse("yesno", True) == (True, 1)
    assert params.parse("yesno", False) == (True, 0)


def test_params_parse_and_reject():
    assert params.parse("integer", u"12") == (True, 12)
    assert params.parse("integer", u"1.5")[0] is False
    assert params.parse("number", u"3.5") == (True, 3.5)
    assert params.parse("number", u"x")[0] is False
    assert params.parse("number", u"10'", lambda t: (True, 10.0)) == (
        True, 10.0)
    assert params.parse("text", u"Note") == (True, u"Note")


def test_collect_reports_bad_fields():
    fields = [{"key": "1", "name": "Comments", "kind": "text"},
              {"key": "2", "name": "Count", "kind": "integer"},
              {"key": "3", "name": "Ok", "kind": "yesno"}]
    values, bad = params.collect(fields, {"1": u"hi", "2": u"x", "3": None})
    assert values == {"1": u"hi"} and bad == ["Count"]


def test_summary_mentions_counts_and_undo():
    text = u"\n".join(hints.summary({"areas": 2, "lines": 9,
                                     "lines_skipped": 3, "failed": 1}))
    assert u"2 areas" in text and u"9 boundary lines" in text
    assert u"didn't work" in text and u"Ctrl+Z" in text
    tagged = u"\n".join(hints.summary({"areas": 3, "tags": 3}))
    assert u"3 areas, 3 tagged" in tagged


def test_shared_centerline_is_drawn_once():
    # Two rooms either side of a 0.5 ft wall at x = 10 (finish faces at
    # 9.75 and 10.25). Centerline rule: both rooms land on x = 10.
    w = 0.5
    left = [Seg.line((0, 0), (9.75, 0)), Seg.line((9.75, 0), (9.75, 8)),
            Seg.line((9.75, 8), (0, 8)), Seg.line((0, 8), (0, 0))]
    right = [Seg.line((10.25, 0), (20, 0)), Seg.line((20, 0), (20, 8)),
             Seg.line((20, 8), (10.25, 8)), Seg.line((10.25, 8), (10.25, 0))]
    rules = R.DEFAULTS
    a = G.offset_loop(left, [0, R.offset_for(False, w, rules), 0, 0])
    b = G.offset_loop(right, [0, 0, 0, R.offset_for(False, w, rules)])
    drawn = list(a)
    new = []
    for seg in b:
        new.extend(G.uncovered(seg, drawn))
    # The right room's shared edge is already drawn by the left room.
    assert not [s for s in new if abs(s.p0[0] - 10) < 1e-6
                and abs(s.p1[0] - 10) < 1e-6]
    assert len(new) == 3
