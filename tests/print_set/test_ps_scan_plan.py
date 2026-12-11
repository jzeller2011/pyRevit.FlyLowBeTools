# -*- coding: utf-8 -*-
import os
import time

from flylow_printset import config, issuelog, naming, plan, scan

NUMBERS = [u"G0.01", u"A2.01", u"A2.02", u"S2.01", u"M1.01"]
NAMES = {u"G0.01": u"Cover", u"A2.01": u"Plan L2", u"A2.02": u"Plan L3",
         u"S2.01": u"Framing", u"M1.01": u"HVAC"}


def _touch(path, stamp=None):
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with open(path, "wb") as handle:
        handle.write(b"%PDF-1.4\n")
    if stamp:
        os.utime(path, (stamp, stamp))
    return path


def test_date_in_name():
    assert scan.date_in_name(u"2026-12-11 Bulletin 2") == u"2026-12-11"
    assert scan.date_in_name(u"Permit 2026.11.20") == u"2026-11-20"
    assert scan.date_in_name(u"20261105_IFC") == u"2026-11-05"
    assert scan.date_in_name(u"Addendum 1 12-11-2026") == u"2026-12-11"
    assert scan.date_in_name(u"ASI 3 12.1.26") == u"2026-12-01"
    assert scan.date_in_name(u"Bulletin 2") == u""


def test_scan_newest_issuance_wins(tmp_path):
    root = str(tmp_path)
    _touch(os.path.join(root, u"2026-11-20 Permit", u"A2.01 - Plan L2.pdf"))
    _touch(os.path.join(root, u"2026-11-20 Permit", u"A2.02 - Plan L3.pdf"))
    _touch(os.path.join(root, u"2026-11-20 Permit",
                        u"2417 Permit 2026-11-20.pdf"))        # combined
    _touch(os.path.join(root, u"2026-12-11 Bulletin 2",
                        u"A2.01 - Plan L2.pdf"))
    _touch(os.path.join(root, u"2026-12-11 Bulletin 2", u"Structural",
                        u"S2.01 Framing.pdf"))                 # consultant
    _touch(os.path.join(root, u"2026-12-11 Bulletin 2",
                        u"A2.01 Combined.pdf"))                # excluded
    _touch(os.path.join(root, u"_history", u"A2.02 - old.pdf"))
    _touch(os.path.join(root, u"A2.02 - loose.pdf"))
    m = naming.SheetMatcher(NUMBERS, u"{number} - {name}", u"*Combined*")
    r = scan.scan(root, m)
    assert r.latest(u"A2.01").issuance == u"2026-12-11 Bulletin 2"
    assert len(r.prints[u"A2.01"]) == 2
    assert r.latest(u"A2.02").issuance == u"2026-11-20 Permit"
    assert r.latest(u"S2.01").issuance == u"2026-12-11 Bulletin 2"
    assert [os.path.basename(p) for p in r.unmatched] == \
        [u"2417 Permit 2026-11-20.pdf"]
    assert [os.path.basename(p) for p in r.excluded] == \
        [u"A2.01 Combined.pdf"]
    assert r.issuances[0][0] == u"2026-12-11 Bulletin 2"


def test_scan_uses_log_dates_and_skips_our_issue_pdfs(tmp_path):
    root = str(tmp_path)
    _touch(os.path.join(root, u"Bulletin 1", u"A2.01 - Plan L2.pdf"))
    _touch(os.path.join(root, u"Bulletin 2", u"A2.01 - Plan L2.pdf"))
    _touch(os.path.join(root, u"Bulletin 2", u"A2.01 issue set.pdf"))
    log = {"issuances": []}
    issuelog.add(log, {"folder": u"Bulletin 1", "date": u"2026-12-20"})
    issuelog.add(log, {"folder": u"Bulletin 2", "date": u"2026-12-01",
                       "issue_pdf": u"A2.01 issue set.pdf"})
    issuelog.save(root, log)
    r = scan.scan(root, naming.SheetMatcher(NUMBERS, u"{number} - {name}"))
    assert r.latest(u"A2.01").issuance == u"Bulletin 1"
    assert len(r.prints[u"A2.01"]) == 2           # issue pdf not counted
    assert len(r.excluded) == 1


def test_scan_undated_folders_fall_back_to_file_times(tmp_path):
    root = str(tmp_path)
    now = time.time()
    _touch(os.path.join(root, u"Old", u"A2.01 - x.pdf"), now - 86400 * 30)
    _touch(os.path.join(root, u"New", u"A2.01 - x.pdf"), now)
    r = scan.scan(root, naming.SheetMatcher(NUMBERS))
    assert r.latest(u"A2.01").issuance == u"New"


def test_scan_missing_folder(tmp_path):
    r = scan.scan(str(tmp_path / "nope"), naming.SheetMatcher(NUMBERS))
    assert r.missing_folder and r.prints == {}


def test_log_merges_same_folder(tmp_path):
    log = {"issuances": []}
    issuelog.add(log, {"folder": u"B2", "sheets": {u"A2.01": u"3"}})
    issuelog.add(log, {"folder": u"b2", "sheets": {u"A2.02": u"3"}})
    assert len(log["issuances"]) == 1
    assert log["issuances"][0]["sheets"] == {u"A2.01": u"3", u"A2.02": u"3"}
    assert issuelog.load(str(tmp_path)) == {"issuances": []}


def test_schedule_numbers_finds_column_and_order():
    rows = [[u"SHEET INDEX", u""],
            [u"Sheet Number", u"Sheet Name"],
            [u"GENERAL", u""],
            [u"G0.01", u"Cover"],
            [u"STRUCTURAL", u""],
            [u"S2.01", u"Framing"],
            [u"ARCHITECTURAL", u""],
            [u"A2.02", u"Plan L3"],
            [u"A2.01", u"Plan L2"],
            [u"", u""]]
    assert plan.schedule_numbers(rows, NUMBERS) == \
        [u"G0.01", u"S2.01", u"A2.02", u"A2.01"]
    swapped = [[r[1], r[0]] for r in rows]
    assert plan.schedule_numbers(swapped, NUMBERS)[0] == u"G0.01"
    assert plan.schedule_numbers([], NUMBERS) == []


def test_build_plan(tmp_path):
    root = str(tmp_path)
    _touch(os.path.join(root, u"2026-12-11 B2", u"A2.01 - Plan L2.pdf"))
    _touch(os.path.join(root, u"2026-12-11 B2", u"S2.01 - Framing.pdf"))
    _touch(os.path.join(root, u"2026-12-11 B2", u"M1.01 - HVAC.pdf"))
    r = scan.scan(root, naming.SheetMatcher(NUMBERS, u"{number} - {name}"))
    p = plan.build([u"G0.01", u"S2.01", u"A2.01"], r, NAMES)
    assert [pg.number for pg in p.pages] == [u"S2.01", u"A2.01"]
    assert p.pages[0].bookmark == u"S2.01 - Framing"
    assert p.never_printed == [u"G0.01"]
    assert p.unscheduled == [u"M1.01"]
    assert u"2 sheets in the master" in p.summary()


def test_config_roundtrip_and_problems():
    data = config.loads(u'{"sets": [{"name": "CDs", "junk": 1}], "x": 2}')
    assert data["sets"][0]["bookmarks"] is True
    assert "junk" not in data["sets"][0] and "x" not in data
    assert config.loads(u"not json")["sets"] == []
    again = config.loads(config.dumps(data))
    assert again == data
    msgs = config.problems(data)
    assert any(u"folder" in m for m in msgs)
    assert any(u"schedule" in m for m in msgs)
    data["sets"][0].update(folder=u"x", master=u"m.pdf", schedule=u"S")
    assert config.problems(data) == []
    data["sheet_file"] = u"{name}"
    assert config.problems(data)
    data["sheet_file"] = u"{number}"
    data["sets"].append(config.new_set(u"CDs"))
    assert any(u"two master sets" in m for m in config.problems(data))
