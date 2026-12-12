# -*- coding: utf-8 -*-
import os

import pytest

from flylow_printset import changes, config, disciplines, pdf_ops


def _e(n, f, iss=u"B1", mtime=1.0, name=u"x"):
    return {"number": n, "name": name, "file": f, "issuance": iss,
            "mtime": mtime}


def test_compare_kinds():
    old = [_e(u"A1", u"a1"), _e(u"A2", u"a2"), _e(u"A3", u"a3"),
           _e(u"A4", u"a4")]
    new = [_e(u"A1", u"a1"), _e(u"A3", u"a3"),
           _e(u"A2", u"a2b", u"B2"), _e(u"A5", u"a5", u"B2"),
           _e(u"A4", u"a4", mtime=50.0)]
    d = changes.compare(old, new, {})
    assert [e["number"] for e in d.added] == [u"A5"]
    assert [o["number"] for o, e in d.revised] == [u"A2", u"A4"]
    assert d.removed == [] and d.unchanged + len(d.moved) == 2
    d = changes.compare(old, [old[1], old[0], old[3]], {u"A3": u"gone"})
    assert len(d.moved) == 1 and d.unchanged == 2
    assert (old[2], u"gone") in d.removed
    text = u"\n".join(changes.lines(d))
    assert u"Removed  A3 - x  (gone)" in text
    assert changes.compare(None, new).first


def test_change_log_newest_first(tmp_path):
    master = str(tmp_path / u"CDs - Current.pdf")
    changes.write_log(master, u"run 1", [u"a"])
    changes.write_log(master, u"run 2", [u"b"])
    with open(changes.changes_path(master), encoding="utf-8-sig") as h:
        text = h.read()
    assert text.index(u"run 2") < text.index(u"run 1")
    assert changes.changes_path(master).endswith(u"CDs - Current - Changes.txt")
    changes.save_state(master, [_e(u"A1", u"f")])
    assert changes.load_state(master)[0]["number"] == u"A1"


def test_disciplines():
    t = disciplines.parse(disciplines.DEFAULT + u"; FP=Fire Protection")
    assert disciplines.discipline(u"A2.01", t) == u"Architectural"
    assert disciplines.discipline(u"s-101", t) == u"Structural"
    assert disciplines.discipline(u"FP101", t) == u"Fire Protection"
    assert disciplines.discipline(u"AD101", t) == u"Architectural"
    assert disciplines.discipline(u"101", t) == disciplines.OTHER
    assert disciplines.discipline(u"K1", t) == disciplines.OTHER
    assert disciplines.problems(u"A=Arch; Structural")
    data = config.normalise({})
    assert config.discipline_table(data)[u"M"] == u"Mechanical"


def test_labels_and_flat_bookmarks(tmp_path, make_pdf):
    pypdf = pytest.importorskip("pypdf")
    a = make_pdf(str(tmp_path / "A1.pdf"), pages=2)
    b = make_pdf(str(tmp_path / "S1.pdf"))
    out = str(tmp_path / "m.pdf")
    pdf_ops.merge([(a, u"A1 - Plan"), (b, u"S1 - Framing")], out)
    r = pypdf.PdfReader(out)
    assert r.page_labels == [u"A1 - Plan", u"A1 - Plan (2)", u"S1 - Framing"]
    assert [o.title for o in r.outline] == [u"A1 - Plan", u"S1 - Framing"]
    pdf_ops.merge([(a, u"A1 - Plan")], out, labels=False)
    assert pypdf.PdfReader(out).page_labels == [u"1", u"2"]


def test_layout_groups_consecutive_runs():
    got = pdf_ops.layout([("a", "A1", "Arch"), ("b", "A2", "Arch"),
                          ("c", "S1", "Struct"), ("d", "A9", "Arch")])
    assert [g[3] for g in got] == [True, False, True, True]
