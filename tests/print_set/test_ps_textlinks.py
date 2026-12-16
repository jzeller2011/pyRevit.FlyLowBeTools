# -*- coding: utf-8 -*-
"""Links from sheet-number text (v0.8): each sheet exported on its own,
then every sheet number in a page's text links to that sheet."""
import datetime
import os

import pytest

from flylow_printset import config, job, pdf_ops, textlinks

pypdf = pytest.importorskip("pypdf")
DAY = datetime.date(2026, 12, 16)


def test_candidates_split_trim_and_rotate():
    words = [(u"(A201)", 0, 0, 60, 10), (u"A201/A202", 100, 0, 190, 10),
             (u"SEE", 0, 20, 30, 30), (u"1'-0\"", 0, 40, 30, 50),
             (u"A301.", 300, 0, 310, 50)]           # running up the page
    c = textlinks.candidates(words)
    assert [t for t, _ in c] == [u"A201", u"A201", u"A202", u"A301"]
    assert c[1][1][2] < c[2][1][0] + 1                 # side by side
    assert c[3][1][3] - c[3][1][1] > c[3][1][2] - c[3][1][0]


def test_matches_skip_own_unknown_and_taken():
    c = [(u"A101", (0, 0, 10, 5)), (u"A201", (20, 0, 30, 5)),
         (u"A999", (40, 0, 50, 5)), (u"A202", (60, 0, 70, 5)),
         (u"a201", (80, 0, 90, 5))]
    hits = textlinks.matches(c, {u"A101", u"A201", u"A202"}, u"A101",
                             taken=[(59, -1, 71, 6)])
    assert [n for n, _ in hits] == [u"A201"]
    assert textlinks.own_number([u"ViewDestination5", u"Sheet A1.01"]) == \
        u"A1.01"


def _sheet(make_pdf, path, number, mentions):
    canvas = pytest.importorskip("reportlab.pdfgen.canvas")
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    c = canvas.Canvas(path)
    c.setFont("Helvetica", 10)
    for k, m in enumerate(mentions):
        c.drawString(100, 600 - 40 * k, m)
    c.setFont("Helvetica", 40)
    c.drawString(400, 60, number)                    # title block
    c.showPage()
    c.save()
    return path


class Sheet(object):
    def __init__(self, number, name, placeholder=False):
        self.number, self.name, self.placeholder = number, name, placeholder
        self.dest = None

    def tokens(self):
        return {u"number": self.number, u"name": self.name, u"rev": u"1"}


def test_export_once_and_link_by_text(tmp_path, make_pdf):
    root = str(tmp_path)
    sheets = dict((s.number, s) for s in [
        Sheet(u"A101", u"Plan"), Sheet(u"A201", u"Elevations"),
        Sheet(u"S101", u"Framing", placeholder=True)])
    order = [u"S101", u"A101", u"A201"]
    mentions = {u"A101": [u"A201", u"SEE S101 AND A999"],
                u"A201": [u"A101"]}
    settings = config.normalise({"issue_pdf": u"", "sets": [{
        "name": u"CDs", "folder": os.path.join(root, u"CDs"),
        "master": os.path.join(root, u"CDs - Current.pdf"),
        "schedule": u"Index"}]})
    assert settings["links"] == u"text"
    # a consultant's sheet, already in an issuance folder, mentions A101
    _sheet(make_pdf, os.path.join(root, u"CDs", u"20261201 SE",
                                  u"S101 - Framing.pdf"), u"S101", [u"A101"])
    exported = []

    def export(sheet, folder, stem, setup):
        exported.append(sheet.number)
        return _sheet(make_pdf, os.path.join(folder, stem + u".pdf"),
                      sheet.number, mentions[sheet.number])

    class Linker(object):
        def export_many(self, *a):
            raise AssertionError("no combined export in text mode")
        referenced = export_many
        split = None
    rep = job.run(job.Spec([u"CDs"], [u"A101", u"A201"], u"IFC", DAY, False,
                           {u"CDs": order}), settings, sheets, export,
                  pdf_ops.merge, linker=Linker())
    assert rep.blocked == [] and sorted(exported) == [u"A101", u"A201"]
    sr = rep.sets[0]
    assert sr.error == u"" and sr.links == 4
    master = pypdf.PdfReader(sr.master)
    names = master.named_destinations
    found = []
    for i, page in enumerate(master.pages):
        for a in page.get("/Annots") or []:
            d = u"{0}".format(a.get_object()["/A"]["/D"])
            found.append((master.page_labels[i].split(u" ")[0], d,
                          master.page_labels[
                              master.get_destination_page_number(names[d])]
                          .split(u" ")[0]))
    assert sorted(found) == [(u"A101", u"Sheet A201", u"A201"),
                             (u"A101", u"Sheet S101", u"S101"),
                             (u"A201", u"Sheet A101", u"A101"),
                             (u"S101", u"Sheet A101", u"A101")]
    cache = os.path.join(root, u"_history", u"CDs - Current.words.json")
    assert os.path.isfile(cache)
    # second rebuild reads words from the cache, same result
    rep2 = job.run(job.Spec([u"CDs"], [], u"", DAY, False, {u"CDs": order}),
                   settings, sheets, export, pdf_ops.merge)
    assert rep2.sets[0].links == 4
