# -*- coding: utf-8 -*-
"""Consultant sheet links (v0.6): a consultant's Revit export names its
destinations after sheet ids in *their* model. Splitting re-points the
links to sheet-number destinations, which every master page carries."""
import datetime
import os

import pytest

from flylow_printset import config, consultant, job, pdf_ops

pypdf = pytest.importorskip("pypdf")
from pypdf.generic import (ArrayObject, DictionaryObject,  # noqa: E402
                           FloatObject, NameObject, NumberObject,
                           TextStringObject)

DAY = datetime.date(2026, 12, 12)


class Sheet(object):
    def __init__(self, number, name, sid, placeholder=True):
        self.number, self.name, self.placeholder = number, name, placeholder
        self.dest = u"ViewDestination{0}".format(sid)

    def tokens(self):
        return {u"number": self.number, u"name": self.name, u"rev": u"1"}


# our model: placeholders for the structural sheets, ids unlike theirs
SHEETS = dict((s.number, s) for s in [
    Sheet(u"A101", u"Floor Plans", 11, placeholder=False),
    Sheet(u"S101", u"Foundation Plan", 21), Sheet(u"S300", u"Sections", 22),
    Sheet(u"S500", u"Details", 23)])
ORDER = [u"A101", u"S101", u"S300", u"S500"]

# their export: label, their id, links to (page index, by name or page)
THEIRS = [(u"S101 - Foundation Plan", 9001, [(1, "name"), (2, "page")]),
          (u"S300 - Sections", 9002, [(0, "name")]),
          (u"S500 - Details", 9003, [(3, "name")]),
          (u"S900 - General Notes", 9004, [])]   # not in our model


def _link(writer, rect, target):
    link = DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"),
        NameObject("/Subtype"): NameObject("/Link"),
        NameObject("/Rect"): ArrayObject([FloatObject(v) for v in rect]),
        NameObject("/A"): DictionaryObject({
            NameObject("/S"): NameObject("/GoTo"),
            NameObject("/D"): target})})
    return writer._add_object(link)


def consultant_export(make_pdf, path):
    plain = make_pdf(path + u".plain.pdf", pages=len(THEIRS))
    reader = pypdf.PdfReader(plain)
    w = pypdf.PdfWriter()
    pages = [w.add_page(p) for p in reader.pages]
    for i, (label, sid, links) in enumerate(THEIRS):
        annots = ArrayObject()
        for k, (to, how) in enumerate(links):
            if how == "name":
                target = TextStringObject(
                    u"ViewDestination{0}".format(THEIRS[to][1]))
            else:                               # explicit [page /Fit]
                target = ArrayObject([pages[to].indirect_reference,
                                      NameObject("/Fit")])
            annots.append(_link(w, (10, 10 + 30 * k, 30, 30 + 30 * k),
                                target))
        if annots:
            pages[i][NameObject("/Annots")] = annots
        w.add_named_destination(u"ViewDestination{0}".format(sid), i)
        w.set_page_label(i, i, prefix=label)
    with open(path, "wb") as handle:
        w.write(handle)
    return path


def _links(path):
    r = pypdf.PdfReader(path)
    names = r.named_destinations
    out = []
    for i, p in enumerate(r.pages):
        for a in p.get("/Annots") or []:
            d = u"{0}".format(a.get_object()["/A"]["/D"])
            page = r.get_destination_page_number(names[d]) \
                if d in names else None
            out.append((i, d, page))
    return out


def test_page_number_and_retarget():
    rows = consultant.plan_rows([t[0] for t in THEIRS], SHEETS,
                                config.normalise({}))
    assert [consultant.page_number(r) for r in rows] == [
        u"S101", u"S300", u"S500", u"S900"]
    assert consultant.retarget(rows)[3] == u"Sheet S900"
    assert pdf_ops.renames({u"ViewDestination9001": 0, u"x": 9},
                           {0: u"Sheet S101"}) == \
        {u"ViewDestination9001": u"Sheet S101"}


def test_split_repoints_links_and_master_resolves_them(tmp_path, make_pdf):
    root = str(tmp_path)
    settings = config.normalise({"issue_pdf": u"", "sets": [{
        "name": u"CDs", "folder": os.path.join(root, u"CDs"),
        "master": os.path.join(root, u"CDs - Current.pdf"),
        "schedule": u"Index"}]})
    os.makedirs(os.path.join(root, u"CDs"))
    pdf = consultant_export(make_pdf, os.path.join(root, u"from SE.pdf"))
    rows = consultant.plan_rows(pdf_ops.page_labels(pdf), SHEETS, settings)
    spec = consultant.SplitSpec(pdf, [u"CDs"], rows, u"SE 1", DAY,
                                orders={u"CDs": ORDER})
    rep = consultant.run(spec, settings, SHEETS, pdf_ops.split,
                         pdf_ops.merge)
    assert rep.blocked == [] and rep.sets[0].error == u""
    assert rep.relinked == (4, 4)

    folder = rep.issuance_folders[0]
    # the whole-PDF copy keeps the consultant's own name by default
    assert os.path.isfile(os.path.join(folder, u"from SE.pdf"))
    single = _links(os.path.join(folder, u"S101 - Foundation Plan.pdf"))
    assert [d for _, d, _ in single] == [u"Sheet S300", u"Sheet S500"]

    # master: S101, S300, S500 are pages 1-3 (A101 never printed: absent)
    links = _links(settings["sets"][0]["master"])
    by_dest = dict((d, page) for _, d, page in links)
    master = pypdf.PdfReader(settings["sets"][0]["master"])
    labels = master.page_labels
    assert labels[by_dest[u"Sheet S300"]].startswith(u"S300")
    assert labels[by_dest[u"Sheet S500"]].startswith(u"S500")
    assert labels[by_dest[u"Sheet S101"]].startswith(u"S101")
    # only the link to S900 (not a sheet in our model) stays broken
    assert [d for _, d, page in links if page is None] == [u"Sheet S900"]
    # our own Revit names are still there for our sheets' links
    assert u"ViewDestination21" in master.named_destinations


def test_master_pages_get_both_names():
    assert job._dest(SHEETS, u"S300") == [u"ViewDestination22",
                                          u"Sheet S300"]
    assert job._dest({}, u"X1") == [u"Sheet X1"]
