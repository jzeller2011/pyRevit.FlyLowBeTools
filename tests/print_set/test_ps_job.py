# -*- coding: utf-8 -*-
import datetime
import os

import pytest

from flylow_printset import config, issuelog, job, pdf_ops

DAY = datetime.date(2026, 12, 11)
NOW = datetime.datetime(2026, 12, 11, 14, 2)


class Sheet(object):
    def __init__(self, number, name, rev=u"1", placeholder=False):
        self.number, self.name, self.rev = number, name, rev
        self.placeholder = placeholder

    def tokens(self):
        return {u"number": self.number, u"name": self.name, u"rev": self.rev}


SHEETS = dict((s.number, s) for s in [
    Sheet(u"G0.01", u"Cover"), Sheet(u"A2.01", u"Plan L2", u"4"),
    Sheet(u"A2.02", u"Plan L3"), Sheet(u"S2.01", u"Framing",
                                       placeholder=True)])
ORDER = [u"G0.01", u"S2.01", u"A2.01", u"A2.02"]


@pytest.fixture
def setup(tmp_path, make_pdf):
    pytest.importorskip("pypdf")
    root = str(tmp_path)
    settings = config.normalise({
        "sheet_file": u"{number} - {name}",
        "issuance_folder": u"{date} {description}",
        "issue_pdf": u"{project} {description} {date}",
        "exclude": u"*Combined*",
        "sets": [
            {"name": u"CDs", "folder": os.path.join(root, u"CDs"),
             "master": os.path.join(root, u"2417 CDs - Current.pdf"),
             "schedule": u"Sheet Index"},
            {"name": u"Client", "folder": os.path.join(root, u"Client"),
             "master": os.path.join(root, u"Client", u"Client - Current.pdf"),
             "schedule": u"Client Index", "pdf_setup": u"Colour"}]})
    exported = []

    def export(sheet, folder, stem, setup):
        exported.append((sheet.number, setup))
        path = make_pdf(os.path.join(folder, stem + u".pdf"), sheet.number)
        stamp = 1.7e9 + 100 * len(exported)     # each print is newer
        os.utime(path, (stamp, stamp))
        return path

    return root, settings, export, exported


def _spec(**kw):
    base = dict(sets=[u"CDs"], numbers=[u"A2.01", u"G0.01", u"S2.01"],
                description=u"Bulletin 2", date=DAY,
                orders={u"CDs": ORDER, u"Client": [u"A2.01"]},
                project={u"project": u"2417"})
    base.update(kw)
    return job.Spec(**base)


def test_print_and_rebuild(setup, make_pdf):
    import pypdf
    root, settings, export, exported = setup
    # an earlier issuance with A2.02, and a consultant's split sheet
    make_pdf(os.path.join(root, u"CDs", u"2026-11-20 Permit",
                          u"A2.02 - Plan L3.pdf"), u"A2.02 old")
    make_pdf(os.path.join(root, u"CDs", u"2026-11-20 Permit",
                          u"S2.01 - Framing.pdf"), u"S2.01 consultant")
    make_pdf(os.path.join(root, u"CDs", u"2026-11-20 Permit",
                          u"A2.02 Combined.pdf"), u"combined")
    steps = []
    rep = job.run(_spec(), settings, SHEETS, export, pdf_ops.merge,
                  lambda d, t, x: steps.append((d, t)), user=u"jim", now=NOW)
    assert rep.blocked == [] and not rep.stopped
    folder = os.path.join(root, u"CDs", u"2026-12-11 Bulletin 2")
    assert rep.issuance_folders == [folder]
    # schedule order, placeholder skipped
    assert [n for n, _ in rep.printed] == [u"G0.01", u"A2.01"]
    assert rep.placeholders == [u"S2.01"]
    assert os.path.isfile(os.path.join(folder, u"A2.01 - Plan L2.pdf"))
    assert rep.issue_pdfs == [os.path.join(folder,
                                           u"2417 Bulletin 2 2026-12-11.pdf")]
    sr = rep.sets[0]
    assert sr.error == u"" and sr.pages == 4
    assert [p.number for p in sr.plan.pages] == ORDER
    reader = pypdf.PdfReader(sr.master)
    out = reader.outline
    assert [o.title for o in out if not isinstance(o, list)] == \
        [u"General", u"Structural", u"Architectural"]
    assert [o.title for o in out[5]] == [u"A2.01 - Plan L2",
                                         u"A2.02 - Plan L3"]
    assert reader.page_labels == [u"G0.01 - Cover", u"S2.01 - Framing",
                                  u"A2.01 - Plan L2", u"A2.02 - Plan L3"]
    assert sr.diff.first and len(sr.diff.added) == 4
    assert os.path.isfile(sr.changes_file)
    assert "A2.02 old" in reader.pages[3].extract_text()
    log = issuelog.load(os.path.join(root, u"CDs"))["issuances"][0]
    assert log["sheets"] == {u"G0.01": u"1", u"A2.01": u"4"}
    assert log["by"] == u"jim" and log["sets"] == [u"CDs"]
    assert steps[-1] == (4, 4)

    # second run, same day: backup made, issue PDF not read as a sheet
    rep2 = job.run(_spec(numbers=[u"A2.01"]), settings, SHEETS, export,
                   pdf_ops.merge, now=NOW + datetime.timedelta(minutes=5))
    assert rep2.sets[0].backup and os.path.isfile(rep2.sets[0].backup)
    assert rep2.sets[0].pages == 4
    d = rep2.sets[0].diff
    assert not d.first and [o["number"] for o, e in d.revised] == [u"A2.01"]
    assert d.unchanged == 3 and not d.added and not d.removed
    with open(rep2.sets[0].changes_file, encoding="utf-8-sig") as handle:
        log = handle.read()
    assert log.index(u"Revised  A2.01") < log.index(u"First record")

    # a sheet leaves the schedule: removed, with why
    rep3 = job.run(_spec(numbers=[], orders={u"CDs": ORDER[:3]}), settings,
                   SHEETS, export, pdf_ops.merge)
    d = rep3.sets[0].diff
    assert [(o["number"], why) for o, why in d.removed] == \
        [(u"A2.02", u"no longer in the schedule")]


def test_rebuild_only_and_two_sets(setup, make_pdf):
    root, settings, export, exported = setup
    make_pdf(os.path.join(root, u"Client", u"2026-12-01 Pres",
                          u"A2.01 - Plan L2.pdf"))
    rep = job.run(_spec(sets=[u"Client"], numbers=[]), settings, SHEETS,
                  export, pdf_ops.merge)
    assert exported == [] and rep.issuance_folders == []
    assert rep.sets[0].pages == 1
    rep = job.run(_spec(sets=[u"CDs", u"Client"], numbers=[u"A2.01"]),
                  settings, SHEETS, export, pdf_ops.merge)
    assert exported == [(u"A2.01", u""), (u"A2.01", u"Colour")]
    assert len(rep.issuance_folders) == 2


def test_shared_folder_prints_once_and_warns(setup):
    root, settings, export, exported = setup
    settings["sets"][1]["folder"] = settings["sets"][0]["folder"]
    rep = job.run(_spec(sets=[u"CDs", u"Client"], numbers=[u"A2.01"]),
                  settings, SHEETS, export, pdf_ops.merge)
    assert exported == [(u"A2.01", u"")]
    assert any(u"different PDF setups" in w for w in rep.warnings)


def test_blocked_and_stopped(setup):
    root, settings, export, exported = setup
    rep = job.run(_spec(sets=[u"Gone"]), settings, SHEETS, export,
                  pdf_ops.merge)
    assert rep.blocked and exported == []
    settings["issuance_folder"] = u"{description}"
    rep = job.run(_spec(description=u""), settings, SHEETS, export,
                  pdf_ops.merge)
    assert rep.blocked
    settings["issuance_folder"] = u"{date}"
    rep = job.run(_spec(), settings, SHEETS, export, pdf_ops.merge,
                  lambda d, t, x: d < 2)
    assert rep.stopped and len(exported) == 1 and rep.sets == []


def test_export_failure_and_missing_schedule(setup):
    root, settings, export, exported = setup

    def bad(sheet, folder, stem, setup_name):
        raise IOError("disk full")
    rep = job.run(_spec(orders={}), settings, SHEETS, bad, pdf_ops.merge)
    assert [n for n, _ in rep.failed] == [u"A2.01", u"G0.01"]
    assert u"lists no sheets" in rep.sets[0].error
    assert rep.issue_pdfs == []


def test_run_is_timed_step_by_step(setup):
    from flylow_printset import timing
    root, settings, export, exported = setup
    seen = []
    timer = timing.RunTimer(listener=lambda t, k, n, d, s: seen.append((k, n)))
    rep = job.run(_spec(), settings, SHEETS, export, pdf_ops.merge,
                  user=u"jim", now=NOW, timer=timer)
    assert rep.timer is timer
    assert timer.sheets_total == 3 and timer.names[0] == u"A2.01"
    assert timer.steps[timing.EXPORT][1] == 2      # placeholder skipped
    for name in (timing.SCAN, timing.MERGE, timing.REPLACE, timing.CHANGES,
                 timing.LOG, timing.ISSUE_PDF):
        assert name in timer.steps, name
    assert ("end", timing.MERGE) in seen
    rec = timer.finish()
    assert rec["kind"] == u"print" and rec["sheets"] == 2
