# -*- coding: utf-8 -*-
"""Package layout (Jim's template, 2026-12-12) and consultant splits:

    <Assembled Package>\\
        Architectural\\<DATE - DESCRIPTION>\\Compiled Print Set.pdf, sheets
        Civil\\  Interiors\\  MEP\\  Structural\\   (same inside)
"""
import datetime
import os

import pytest

from flylow_printset import config, consultant, disciplines, job, pdf_ops, \
    scan

pypdf = pytest.importorskip("pypdf")
DAY = datetime.date(2026, 12, 12)


class Sheet(object):
    def __init__(self, number, name, placeholder=False):
        self.number, self.name, self.placeholder = number, name, placeholder

    def tokens(self):
        return {u"number": self.number, u"name": self.name, u"rev": u"1"}


SHEETS = dict((s.number, s) for s in [
    Sheet(u"A101", u"Floor Plans"), Sheet(u"A201", u"Elevations"),
    Sheet(u"S101", u"Structural Plans", True),
    Sheet(u"S102", u"Structural Plans", True),
    Sheet(u"M101", u"Mechanical Plans", True)])
ORDER = [u"S101", u"S102", u"M101", u"A101", u"A201"]


@pytest.fixture
def env(tmp_path, make_pdf):
    root = str(tmp_path)
    for d in (u"Architectural", u"Civil", u"Interiors", u"MEP",
              u"Structural"):
        os.makedirs(os.path.join(root, u"CDs", d))
    os.makedirs(os.path.join(root, u"DD"))
    settings = config.normalise({
        "issuance_folder": u"{date} - {description}",
        "issue_pdf": u"Compiled Print Set",
        "sets": [
            {"name": u"CDs", "folder": os.path.join(root, u"CDs"),
             "print_folder": u"Architectural",
             "master": os.path.join(root, u"CDs", u"CDs - Current.pdf"),
             "schedule": u"Index"},
            {"name": u"Client", "folder": os.path.join(root, u"DD"),
             "master": os.path.join(root, u"DD", u"Client.pdf"),
             "schedule": u"Index"}]})
    exported = []

    def export(sheet, folder, stem, setup):
        exported.append(sheet.number)
        return make_pdf(os.path.join(folder, stem + u".pdf"), sheet.number)
    return root, settings, export, exported


def _consultant_set(make_pdf, path):
    """A consultant's combined PDF with Bluebeam-style page labels."""
    plain = make_pdf(path + u".plain.pdf", pages=4)
    w = pypdf.PdfWriter()
    for p in pypdf.PdfReader(plain).pages:
        w.add_page(p)
    for i, label in enumerate([u"S101 - Structural Plans",
                               u"S102 - Structural Plans",
                               u"M101", u"Cover Letter"]):
        w.set_page_label(i, i, prefix=label)
    with open(path, "wb") as handle:
        w.write(handle)
    return path


def test_revit_prints_go_to_print_folder_and_copy_for_second_set(env):
    root, settings, export, exported = env
    spec = job.Spec([u"CDs", u"Client"], [u"A101"], u"IFP", DAY, True,
                    {u"CDs": ORDER, u"Client": ORDER})
    rep = job.run(spec, settings, SHEETS, export, pdf_ops.merge)
    assert rep.blocked == []
    assert rep.issuance_folders == [
        os.path.join(root, u"CDs", u"Architectural", u"20261212 - IFP"),
        os.path.join(root, u"DD", u"20261212 - IFP")]
    assert exported == [u"A101"]                  # second set: copied
    for f in rep.issuance_folders:
        assert sorted(os.listdir(f)) == [u"A101 - Floor Plans.pdf",
                                         u"Compiled Print Set.pdf"]
    assert os.path.isfile(os.path.join(root, u"CDs", u"Architectural",
                                       u"_printset_log.json"))


def test_consultant_split_into_discipline_folder_and_rebuild(env, make_pdf):
    root, settings, export, exported = env
    pdf = _consultant_set(make_pdf, os.path.join(root, u"from SE.pdf"))
    labels = pdf_ops.page_labels(pdf)
    assert labels[0] == u"S101 - Structural Plans"
    rows = consultant.plan_rows(labels, SHEETS, settings)
    assert [r.FileName for r in rows] == [
        u"S101 - Structural Plans", u"S102 - Structural Plans",
        u"M101 - Mechanical Plans", u"Cover Letter"]
    assert [r.number for r in rows] == [u"S101", u"S102", u"M101", None]
    s = config.find_set(settings, u"CDs")
    folders = consultant.discipline_folders([s])
    assert folders == [u"Architectural", u"Civil", u"Interiors", u"MEP",
                       u"Structural"]
    table = config.discipline_table(settings)
    assert consultant.guess_folder([u"S101", u"S102"], table, folders) == \
        u"Structural"
    assert consultant.guess_folder([u"M101", u"E101"], table, folders) == \
        u"MEP"
    rows[3].FileName = u""                         # drop the cover letter
    spec = consultant.SplitSpec(pdf, [u"CDs"], rows, u"SE Bulletin 1", DAY,
                                u"Structural", True, {u"CDs": ORDER})
    spec.copy_name = u"pattern"            # named like our issuance PDFs
    rep = consultant.run(spec, settings, SHEETS, pdf_ops.split,
                         pdf_ops.merge)
    folder = os.path.join(root, u"CDs", u"Structural",
                          u"20261212 - SE Bulletin 1")
    assert rep.blocked == [] and rep.issuance_folders == [folder]
    assert sorted(os.listdir(folder)) == [
        u"Compiled Print Set.pdf", u"M101 - Mechanical Plans.pdf",
        u"S101 - Structural Plans.pdf", u"S102 - Structural Plans.pdf"]
    sr = rep.sets[0]
    assert sr.error == u"" and [p.number for p in sr.plan.pages] == \
        [u"S101", u"S102", u"M101"]               # compiled set not read
    assert u"consultant split" in open(sr.changes_file,
                                       encoding="utf-8-sig").read()

    # an Architectural print later: master holds both disciplines
    job.run(job.Spec([u"CDs"], [u"A101"], u"IFP", DAY, False,
                     {u"CDs": ORDER}), settings, SHEETS, export,
            pdf_ops.merge)
    res = scan.scan_set(s, __import__("flylow_printset").naming.SheetMatcher(
        list(SHEETS), settings["sheet_file"]))
    assert sorted(res.prints) == [u"A101", u"M101", u"S101", u"S102"]
    assert pypdf.PdfReader(s["master"]).page_labels[0] == \
        u"S101 - Structural Plans"


def test_same_issuance_name_in_two_disciplines_keeps_logs_apart(env,
                                                                make_pdf):
    root, settings, export, exported = env
    pdf = _consultant_set(make_pdf, os.path.join(root, u"se.pdf"))
    rows = consultant.plan_rows(pdf_ops.page_labels(pdf), SHEETS, settings)
    consultant.run(consultant.SplitSpec(pdf, [u"CDs"], rows[:1], u"IFP", DAY,
                                        u"Structural"), settings, SHEETS,
                   pdf_ops.split, pdf_ops.merge)
    job.run(job.Spec([u"CDs"], [u"A101"], u"IFP", DAY, False,
                     {u"CDs": ORDER}), settings, SHEETS, export,
            pdf_ops.merge)
    s = config.find_set(settings, u"CDs")
    res = scan.scan_set(s, __import__("flylow_printset").naming.SheetMatcher(
        list(SHEETS), settings["sheet_file"]))
    assert res.log_entry(res.latest(u"A101"))["sheets"] == {u"A101": u"1"}
    assert res.log_entry(res.latest(u"S101"))["sheets"] == {}


def test_label_ranges():
    got = pdf_ops.labels_from_ranges(6, [(0, u"", u"r", 1),
                                         (2, u"A-", u"D", 8),
                                         (5, u"Cover", None, 1)])
    assert got == [u"i", u"ii", u"A-8", u"A-9", u"A-10", u"Cover"]
    assert pdf_ops.labels_from_ranges(2, []) == [u"1", u"2"]
    assert disciplines.discipline(u"M101", config.discipline_table(
        config.normalise({}))) == u"Mechanical"
