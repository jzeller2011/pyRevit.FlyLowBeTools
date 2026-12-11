# -*- coding: utf-8 -*-
import os

from flylow_printset import issuelog, naming, rows, scan


class Sheet(object):
    def __init__(self, number, name, rev=u"", placeholder=False, revs=()):
        self.number, self.name, self.rev = number, name, rev
        self.placeholder = placeholder
        self.revision_ids = set(revs)


def _touch(path):
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path))
    open(path, "wb").close()


def test_status_and_ticks(tmp_path):
    root = str(tmp_path)
    sheets = dict((s.number, s) for s in [
        Sheet(u"A1.01", u"Plan", u"3", revs=[7]),
        Sheet(u"A1.02", u"RCP", u"2", revs=[7, 8]),
        Sheet(u"A1.10", u"Sections"),
        Sheet(u"S1.01", u"Framing", placeholder=True, revs=[7]),
        Sheet(u"X9.99", u"Scratch")])
    for n in (u"A1.01 - Plan", u"A1.02 - RCP", u"S1.01 Framing"):
        _touch(os.path.join(root, u"2026-12-01 B1", n + u".pdf"))
    log = {"issuances": [{"folder": u"2026-12-01 B1", "date": u"2026-12-01",
                          "sheets": {u"A1.01": u"3", u"A1.02": u"1"}}]}
    issuelog.save(root, log)
    res = scan.scan(root, naming.SheetMatcher(list(sheets),
                                              u"{number} - {name}"))
    order = [u"A1.01", u"A1.02", u"A1.10", u"S1.01"]
    got = rows.build(sheets, [u"CDs"], {u"CDs": order}, {u"CDs": res},
                     {u"CDs": issuelog.load(root)})
    by = dict((r.Number, r) for r in got)
    assert [r.Number for r in got] == [u"A1.01", u"A1.02", u"A1.10",
                                       u"S1.01", u"X9.99"]
    assert by[u"A1.01"].Status == rows.UP_TO_DATE
    assert by[u"A1.02"].Status == rows.REVISED
    assert by[u"A1.10"].Status == rows.NOT_PRINTED
    assert by[u"S1.01"].Status == rows.PLACEHOLDER
    assert by[u"S1.01"].Last == u"2026-12-01 B1"
    assert by[u"X9.99"].InMaster == u""
    assert rows.tick(got, ("revision", 7)) == 2        # placeholder never
    assert rows.tick(got, ("changed",)) == 2           # A1.02, A1.10
    assert rows.tick(got, ("schedule",)) == 3
    assert rows.tick(got, ("sheetset", u"S"), {u"S": {u"X9.99"}}) == 1
    assert rows.tick(got, ("none",)) == 0
    assert rows.matches(by[u"A1.02"], u"revised rcp")
    assert not rows.matches(by[u"A1.02"], u"plan")
