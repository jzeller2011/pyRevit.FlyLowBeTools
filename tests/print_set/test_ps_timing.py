# -*- coding: utf-8 -*-
"""Run timing: steps, sheets, live figures, history and comparison."""
import pytest

from flylow_printset import timing


class Clock(object):

    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def _timer(events=None):
    clock = Clock()

    def listen(timer, kind, name, detail, seconds):
        if events is not None:
            events.append((kind, name, detail, seconds))
    return timing.RunTimer(listener=listen, clock=clock), clock


def test_steps_and_sheets_are_timed():
    events = []
    t, clock = _timer(events)
    t.plan(3, 1, u"print", names=[u"A101", u"A102", u"A103"])
    for number, secs in ((u"A101", 2.0), (u"A102", 4.0)):
        with t.step(timing.EXPORT, number, sheet=True):
            clock.now += secs
    with t.step(timing.MERGE, u"CDs"):
        clock.now += 1.5
    assert t.steps[timing.EXPORT] == [6.0, 2]
    assert t.sheets_done == 2 and t.per_sheet() == 3.0
    assert t.remaining() == 3.0                 # one sheet left
    assert t.fraction() == pytest.approx(2.0 / 3)
    st = t.status()
    assert st["sheets"].startswith(u"Sheet 2 of 3") and u"1 left" in st["sheets"]
    assert [e[0] for e in events] == ["plan", "begin", "end", "begin", "end",
                                      "begin", "end"]
    assert events[2] == ("end", timing.EXPORT, u"A101", 2.0)


def test_combined_export_counts_every_sheet():
    t, clock = _timer()
    t.plan(4, 1, u"print")
    with t.step(timing.COMBINED, u"4 printed", sheet=True, count=4):
        clock.now += 20.0
    assert t.sheets_done == 4 and t.per_sheet() == 5.0
    assert t.sheet_times == []                  # no single-sheet times
    assert t.fraction() == 1.0


def test_failed_step_is_recorded_and_raises():
    events = []
    t, clock = _timer(events)
    with pytest.raises(ValueError):
        with t.step(timing.EXPORT, u"A101", sheet=True):
            clock.now += 1.0
            raise ValueError("boom")
    assert events[-1][0] == "fail"
    assert u"problem after" in timing.log_lines(t)[0]


def test_listener_errors_never_break_the_run():
    def bad(*args):
        raise RuntimeError("window closed")
    t = timing.RunTimer(listener=bad, clock=Clock())
    with t.step(timing.SCAN, u"x"):
        pass
    assert t.steps[timing.SCAN][1] == 1


def test_slow_sheets_are_flagged():
    t, clock = _timer()
    for secs in (2.0, 2.0, 2.0):
        with t.step(timing.EXPORT, u"x", sheet=True):
            clock.now += secs
    assert t.is_slow(9.0) and not t.is_slow(3.5)
    assert not t.is_slow(2.5)


def test_finish_record_and_slowest():
    t, clock = _timer()
    t.plan(2, 1, u"print")
    with t.step(timing.EXPORT, u"A101", sheet=True):
        clock.now += 1.0
    with t.step(timing.EXPORT, u"A102", sheet=True):
        clock.now += 3.0
    rec = t.finish({"model": u"Job"})
    assert rec["total"] == 4.0 and rec["sheets"] == 2
    assert rec["per_sheet"] == 2.0 and rec["kind"] == u"print"
    assert rec["slowest"][0] == [u"A102", 3.0]
    assert rec["model"] == u"Job"
    clock.now += 50                              # stopped clock after finish
    assert t.elapsed() == 4.0


def test_fmt():
    assert timing.fmt(None) == u"—"
    assert timing.fmt(0.84) == u"0.8 s"
    assert timing.fmt(0) == u"0.0 s"            # ints: IronPython bug, v0.5
    assert timing.fmt(42) == u"42 s"
    assert timing.fmt(42.2) == u"42 s"
    assert timing.fmt(185) == u"3 min 05 s"
    assert timing.fmt(3720) == u"1 h 02 min"


def test_compare_uses_same_kind_only():
    history = [
        {"kind": u"print", "total": 100.0, "per_sheet": 10.0,
         "steps": {timing.EXPORT: 80.0, timing.MERGE: 20.0}},
        {"kind": u"rebuild", "total": 5.0, "per_sheet": 0,
         "steps": {timing.MERGE: 5.0}},
        {"kind": u"print", "total": 60.0, "per_sheet": 6.0,
         "steps": {timing.EXPORT: 50.0, timing.MERGE: 10.0}},
    ]
    rec = {"kind": u"print", "total": 40.0, "per_sheet": 4.0,
           "steps": {timing.EXPORT: 30.0, timing.SCAN: 1.0}}
    rows = dict((r[0], r[1:]) for r in timing.compare(rec, history))
    assert rows[timing.EXPORT] == (30.0, 50.0, 65.0)
    assert rows[timing.MERGE] == (None, 10.0, 15.0)
    assert rows[timing.SCAN] == (1.0, None, None)
    assert rows[u"Total"] == (40.0, 60.0, 80.0)
    assert rows[u"Per sheet"] == (4.0, 6.0, 8.0)


def test_compare_with_no_history():
    rows = timing.compare({"kind": u"print", "total": 1.0, "per_sheet": 1.0,
                           "steps": {}}, [])
    assert rows[-1] == (u"Total", 1.0, None, None)


def test_history_round_trip_and_cap(tmp_path):
    h = timing.History(str(tmp_path / "sub" / "runs.json"))
    assert h.load() == []
    for i in range(timing.HISTORY_KEEP + 5):
        runs = h.add({"kind": u"print", "total": float(i)})
    assert len(runs) == timing.HISTORY_KEEP
    assert h.load()[-1]["total"] == float(timing.HISTORY_KEEP + 4)


def test_history_ignores_a_broken_file(tmp_path):
    path = tmp_path / "runs.json"
    path.write_text(u"{not json", encoding="utf-8")
    assert timing.History(str(path)).load() == []



def test_compare_prefers_the_same_project():
    history = [{"kind": u"print", "project": u"2417", "total": 10.0,
                "per_sheet": 1.0, "steps": {}},
               {"kind": u"print", "project": u"9999", "total": 99.0,
                "per_sheet": 9.0, "steps": {}}]
    rec = {"kind": u"print", "project": u"2417", "total": 12.0,
           "per_sheet": 1.0, "steps": {}}
    assert timing.compare(rec, history)[-1] == (u"Total", 12.0, 10.0, 10.0)
    rec["project"] = u"new"
    assert timing.compare(rec, history)[-1][2] == 99.0


def test_change_and_texts():
    assert timing.change(15.0, 10.0) == u"+50%"
    assert timing.change(5.0, 10.0) == u"-50%"
    assert timing.change(0.2, 0.4) == u""
    assert timing.change(None, 3.0) == u"" and timing.change(3.0, None) == u""
    texts = timing.compare_texts([(u"Total", 20.0, 10.0, 10.0),
                                  (u"Scan folders", None, 1.0, 1.0)])
    assert texts[0] == (u"Total", u"20 s", u"10 s", u"10 s", u"+100%")
    assert texts[1][1] == u""


def test_expectation_line():
    assert timing.expectation(u"print", u"2417", []) == u""
    line = timing.expectation(u"print", u"2417", [
        {"kind": u"print", "project": u"2417", "total": 250.0, "sheets": 12,
         "per_sheet": 20.8, "when": u"2026-12-11 14:02"}])
    assert line.startswith(u"Last export of this project: 4 min 10 s")
    assert u"12 sheets" in line and u"2026-12-11 14:02" in line


def test_active_step_is_known_while_running():
    t, clock = _timer()
    with t.step(timing.COMBINED, u"x", sheet=True, count=5):
        assert t.active == (timing.COMBINED, u"x", True, 5)
    assert t.active is None
