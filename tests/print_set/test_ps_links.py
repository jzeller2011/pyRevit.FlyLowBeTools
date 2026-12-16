# -*- coding: utf-8 -*-
"""Sheet-to-sheet links, modelled on Jim's Revit samples (2026-12-12):
each page has a named destination "ViewDestination<id>" and its
callout heads are /Link annotations with GoTo actions to those names,
written only for targets inside the same export."""
import datetime
import os

import pytest

from flylow_printset import config, job, pdf_ops

pypdf = pytest.importorskip("pypdf")
from pypdf.generic import (ArrayObject, DictionaryObject,  # noqa: E402
                           FloatObject, NameObject, TextStringObject)

DAY = datetime.date(2026, 12, 12)


class Sheet(object):
    def __init__(self, number, name, sid, points_to=(), placeholder=False):
        self.number, self.name = number, name
        self.dest = u"ViewDestination{0}".format(sid)
        self.points_to = list(points_to)
        self.placeholder = placeholder
        self.id = sid

    def tokens(self):
        return {u"number": self.number, u"name": self.name, u"rev": u"1"}


SHEETS = dict((s.number, s) for s in [
    Sheet(u"A101", u"Plans", 359502, [u"A201", u"A202"]),
    Sheet(u"A201", u"Elevations", 600220, [u"A101"]),
    Sheet(u"A202", u"Elevations", 600255, [u"A101"]),
    Sheet(u"S101", u"Framing", 700001, [], placeholder=True)])
ORDER = [u"S101", u"A101", u"A201", u"A202"]


def revit_like_export(make_pdf, calls):
    """export_many stand-in: one page per sheet, links only to targets in
    the same export, a named destination per page."""
    def export_many(sheets, folder, stem, setup):
        calls.append([s.number for s in sheets])
        plain = make_pdf(os.path.join(folder, u"plain.pdf"), pages=len(sheets))
        reader = pypdf.PdfReader(plain)
        writer = pypdf.PdfWriter()
        inside = set(s.number for s in sheets)
        for i, s in enumerate(sheets):
            page = writer.add_page(reader.pages[i])
            annots = ArrayObject()
            for k, t in enumerate(s.points_to):
                if t not in inside:
                    continue
                link = DictionaryObject({
                    NameObject("/Type"): NameObject("/Annot"),
                    NameObject("/Subtype"): NameObject("/Link"),
                    NameObject("/Rect"): ArrayObject(
                        [FloatObject(v) for v in (10, 10 + 30 * k, 30,
                                                  30 + 30 * k)]),
                    NameObject("/A"): DictionaryObject({
                        NameObject("/S"): NameObject("/GoTo"),
                        NameObject("/D"): TextStringObject(
                            SHEETS[t].dest)})})
                annots.append(writer._add_object(link))
            if annots:
                page[NameObject("/Annots")] = annots
            writer.add_named_destination(s.dest, i)
        path = os.path.join(folder, stem + u".pdf")
        with open(path, "wb") as handle:
            writer.write(handle)
        return path
    return export_many


def _links(path):
    r = pypdf.PdfReader(path)
    names = set(r.named_destinations)
    out = []
    for p in r.pages:
        for a in p.get("/Annots") or []:
            d = a.get_object()["/A"]["/D"]
            out.append((d, d in names))
    return out


@pytest.fixture
def env(tmp_path, make_pdf):
    root = str(tmp_path)
    settings = config.normalise({
        "issue_pdf": u"", "links": u"referenced", "sets": [{
            "name": u"CDs", "folder": os.path.join(root, u"CDs"),
            "master": os.path.join(root, u"CDs - Current.pdf"),
            "schedule": u"Index"}]})
    calls, single = [], []

    def export(sheet, folder, stem, setup):
        single.append(sheet.number)
        return make_pdf(os.path.join(folder, stem + u".pdf"))

    linker = job.Linker(revit_like_export(make_pdf, calls),
                        lambda nums: set(t for n in nums
                                         for t in SHEETS[n].points_to))
    return root, settings, export, linker, calls, single


def _spec(numbers):
    return job.Spec([u"CDs"], numbers, u"B1", DAY, False, {u"CDs": ORDER})


def test_printed_sheet_keeps_links_and_master_resolves_them(env, make_pdf):
    root, settings, export, linker, calls, single = env
    # first issuance prints everything: links between all sheets
    rep = job.run(_spec([u"A101", u"A201", u"A202", u"S101"]), settings,
                  SHEETS, export, pdf_ops.merge, linker=linker)
    assert single == [] and calls == [[u"A101", u"A201", u"A202"]]
    a101 = [p for n, p in rep.printed if n == u"A101"][0]
    assert len(pypdf.PdfReader(a101).pages) == 1
    assert len(_links(a101)) == 2            # links kept in the sheet file
    sr = rep.sets[0]
    assert sr.links == 4
    assert all(ok for _, ok in _links(sr.master))

    # later: only A201 revised. A101 is exported alongside, not saved.
    calls[:] = []
    rep = job.run(job.Spec([u"CDs"], [u"A201"], u"B2",
                           DAY + datetime.timedelta(days=1), False,
                           {u"CDs": ORDER}), settings, SHEETS, export,
                  pdf_ops.merge, linker=linker)
    assert calls == [[u"A201", u"A101"]]
    assert rep.link_targets == [u"A101"]
    assert [n for n, _ in rep.printed] == [u"A201"]
    folder = rep.issuance_folders[0]
    assert sorted(os.listdir(folder)) == [u"A201 - Elevations.pdf"]
    assert all(ok for _, ok in _links(rep.sets[0].master))
    assert rep.sets[0].links == 4


def test_whole_set_mode_and_off(env):
    root, settings, export, linker, calls, single = env
    settings["links"] = u"set"
    job.run(_spec([u"A201"]), settings, SHEETS, export, pdf_ops.merge,
            linker=linker)
    assert calls == [[u"A201", u"A101", u"A202"]]   # placeholder left out
    settings["links"] = u"off"
    calls[:] = []
    job.run(_spec([u"A201"]), settings, SHEETS, export, pdf_ops.merge,
            linker=linker)
    assert calls == [] and single == [u"A201"]


def test_falls_back_to_single_exports(env, make_pdf):
    root, settings, export, linker, calls, single = env

    def broken(sheets, folder, stem, setup):
        raise IOError("export failed")
    rep = job.run(_spec([u"A101"]), settings, SHEETS, export, pdf_ops.merge,
                  linker=job.Linker(broken, linker.referenced))
    assert single == [u"A101"] and any(u"without links" in w
                                       for w in rep.warnings)

    def short(sheets, folder, stem, setup):     # one page too few
        return make_pdf(os.path.join(folder, stem + u".pdf"),
                        pages=len(sheets) - 1)
    single[:] = []
    rep = job.run(_spec([u"A101"]), settings, SHEETS, export, pdf_ops.merge,
                  linker=job.Linker(short, linker.referenced))
    assert single == [u"A101"] and any(u"couldn't be matched" in w
                                       for w in rep.warnings)


def test_merge_writes_destination_per_sheet(tmp_path, make_pdf):
    a = make_pdf(str(tmp_path / "a.pdf"))
    b = make_pdf(str(tmp_path / "b.pdf"), pages=2)
    out = str(tmp_path / "m.pdf")
    res = pdf_ops.merge([(a, u"A", None, u"ViewDestination2"),
                         (b, u"B", None, u"ViewDestination1"),
                         (a, u"C", None, None)], out)
    r = pypdf.PdfReader(out)
    d = r.named_destinations
    assert res.dests == 2
    assert r.get_destination_page_number(d[u"ViewDestination1"]) == 1
    assert r.get_destination_page_number(d[u"ViewDestination2"]) == 0
