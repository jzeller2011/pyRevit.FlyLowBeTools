# -*- coding: utf-8 -*-
"""Timing for a Print Set run: every step and every sheet, live events
for the run window, and a history of earlier runs to compare against.
Pure Python (2/3).

    timer = RunTimer(listener=window.on_event)
    timer.plan(sheets=12, sets=2)
    with timer.step(u"Export sheet", u"A101", sheet=True):
        ...
    record = timer.finish()        # summary, saved by history.add()

Step names are fixed categories (EXPORT, COPY, ...); the detail says
which sheet or set. Times use a clock passed in (tests) or time.time.
"""
import io
import json
import os
import time

PREPARE = u"Read the model"
TARGETS = u"Find link targets"
COMBINED = u"Combined export"
SPLIT = u"Split combined export"
EXPORT = u"Export sheet"
COPY = u"Copy sheet"
ISSUE_PDF = u"Issuance PDF"
LOG = u"Issuance log"
SCAN = u"Scan folders"
MERGE = u"Join master PDF"
REPLACE = u"Back up and replace master"
CHANGES = u"Change summary"
SPLIT_PDF = u"Split consultant PDF"

HISTORY_KEEP = 50


class _Step(object):

    def __init__(self, timer, name, detail, sheet, count):
        self.timer, self.name, self.detail = timer, name, detail
        self.sheet, self.count = sheet, count

    def __enter__(self):
        self.start = self.timer.clock()
        self.timer.active = (self.name, self.detail, self.sheet, self.count)
        self.timer._emit("begin", self.name, self.detail, count=self.count)
        return self

    def __exit__(self, kind, value, tb):
        seconds = self.timer.clock() - self.start
        self.timer.active = None
        self.timer._record(self.name, self.detail, seconds, self.sheet,
                           self.count, failed=kind is not None)
        return False


class RunTimer(object):

    def __init__(self, listener=None, clock=None):
        self.clock = clock or time.time
        self.listener = listener
        self.started = self.clock()
        self.events = []          # (seconds from start, kind, name, detail, secs)
        self.steps = {}           # name -> [total seconds, count]
        self.sheet_times = []     # (number, seconds)
        self.sheets_total = 0
        self.sheets_done = 0
        self.sheet_seconds = 0.0  # time spent on sheet steps
        self.names = []           # sheet numbers, in print order
        self.sets_total = 0
        self.kind = u""
        self.ended = None
        self.active = None        # (name, detail, sheet, count) running now

    # ----- set-up and steps ------------------------------------------------

    def plan(self, sheets=0, sets=0, kind=u"", names=None):
        self.sheets_total, self.sets_total = sheets, sets
        if names is not None:
            self.names = list(names)
        self.kind = kind or self.kind
        self._emit("plan", u"", u"")

    def step(self, name, detail=u"", sheet=False, count=1):
        """with timer.step(...): count = sheets this step covers (a
        combined export of 12 sheets counts 12 when sheet=True)."""
        return _Step(self, name, detail, sheet, count)

    def note(self, text):
        self._emit("note", u"", text)

    def _record(self, name, detail, seconds, sheet, count, failed=False):
        total = self.steps.setdefault(name, [0.0, 0])
        total[0] += seconds
        total[1] += 1
        if sheet:
            self.sheets_done += count
            self.sheet_seconds += seconds
            if count == 1:
                self.sheet_times.append((detail, seconds))
        self._emit("fail" if failed else "end", name, detail, seconds)

    def _emit(self, kind, name, detail, seconds=None, count=1):
        at = self.clock() - self.started
        self.events.append((at, kind, name, detail, seconds))
        if self.listener is not None:
            try:
                self.listener(self, kind, name, detail, seconds)
            except Exception:
                pass

    # ----- live figures -------------------------------------------------------

    def elapsed(self):
        return (self.ended or self.clock()) - self.started

    def per_sheet(self):
        """Average seconds per sheet so far (a combined export of 12
        sheets counts as 12)."""
        if not self.sheets_done:
            return None
        return self.sheet_seconds / self.sheets_done

    def fraction(self):
        """0..1 of the planned sheets done (1 when nothing is planned)."""
        if not self.sheets_total:
            return 1.0 if self.ended else 0.0
        return min(1.0, float(self.sheets_done) / self.sheets_total)

    def is_slow(self, seconds, factor=2.0, floor=3.0):
        """A sheet that took much longer than the average so far."""
        avg = self.per_sheet()
        return avg is not None and seconds > floor and \
            seconds > factor * avg

    def status(self):
        """Live texts for the run window."""
        left = max(0, self.sheets_total - self.sheets_done)
        if self.sheets_total:
            sheets = u"Sheet {0} of {1}  \u00b7  {2} left".format(
                min(self.sheets_done, self.sheets_total),
                self.sheets_total, left)
        else:
            sheets = u"No sheets to export"
        return {"sheets": sheets, "elapsed": fmt(self.elapsed()),
                "per_sheet": fmt(self.per_sheet()),
                "remaining": fmt(self.remaining()) if left else fmt(0),
                "fraction": self.fraction()}

    def remaining(self):
        """Rough seconds left for the sheets not yet done."""
        avg = self.per_sheet()
        left = max(0, self.sheets_total - self.sheets_done)
        return None if avg is None else avg * left

    # ----- the end ------------------------------------------------------------

    def finish(self, extra=None):
        self.ended = self.clock()
        self._emit("finish", u"", u"")
        record = {
            "when": time.strftime("%Y-%m-%d %H:%M",
                                  time.localtime(self.started))
            if self.clock is time.time else u"",
            "kind": self.kind, "total": round(self.elapsed(), 2),
            "sheets": self.sheets_done, "sets": self.sets_total,
            "per_sheet": round(self.per_sheet() or 0, 2),
            "steps": dict((k, round(v[0], 2)) for k, v in self.steps.items()),
            "slowest": [[n, round(s, 2)] for n, s in sorted(
                self.sheet_times, key=lambda x: -x[1])[:5]],
        }
        record.update(extra or {})
        return record


def fmt(seconds):
    """'0.8 s', '42 s', '3 min 05 s', '1 h 02 min'."""
    if seconds is None:
        return u"—"
    seconds = float(seconds)        # IronPython: no precision on ints
    if seconds < 10:
        return u"{0:.1f} s".format(seconds)
    if seconds < 60:
        return u"{0:.0f} s".format(seconds)
    m, s = divmod(int(round(seconds)), 60)
    if m < 60:
        return u"{0} min {1:02d} s".format(m, s)
    h, m = divmod(m, 60)
    return u"{0} h {1:02d} min".format(h, m)


def similar(record, history):
    """Earlier runs to compare with: same kind and project if there are
    any, otherwise same kind."""
    kind = [r for r in history if r.get("kind") == record.get("kind")]
    project = [r for r in kind if r.get("project") == record.get("project")]
    return project or kind


def compare(record, history, last=5):
    """Rows (step, this run, previous run, average of the last `last`
    similar runs) plus the totals, for the run window."""
    same = similar(record, history)
    prev = same[-1] if same else None
    recent = same[-last:]
    names = list(record["steps"])
    for r in recent:
        for n in r.get("steps", {}):
            if n not in names:
                names.append(n)
    rows = []
    for n in names + [u"Per sheet", u"Total"]:
        key = {u"Per sheet": "per_sheet", u"Total": "total"}.get(n)
        def get(r):
            if r is None:
                return None
            return r.get(key) if key else r.get("steps", {}).get(n)
        values = [v for v in (get(r) for r in recent) if v is not None]
        rows.append((n, get(record), get(prev),
                     sum(values) / len(values) if values else None))
    return rows


def change(this, ref):
    """'+25%' / '-40%' against a reference time; '' when either is
    missing or the times are too short to matter."""
    if this is None or not ref or (this < 1 and ref < 1):
        return u""
    pct = int(round(100.0 * (float(this) - ref) / ref))
    return u"{0}{1}%".format(u"+" if pct > 0 else u"", pct)


def compare_texts(rows):
    """compare() rows as display texts: step, this, last, average,
    change against the average."""
    return [(n, fmt(a) if a is not None else u"", fmt(b) if b is not None
             else u"", fmt(c) if c is not None else u"", change(a, c))
            for n, a, b, c in rows]


def expectation(record_kind, project, history):
    """'Last print here: 4 min 10 s for 12 sheets (21 s a sheet).' or ''."""
    same = similar({"kind": record_kind, "project": project}, history)
    if not same:
        return u""
    r = same[-1]
    label = {u"print": u"export"}.get(r.get("kind"), r.get("kind"))
    text = u"Last {0}{1}: {2}".format(
        label or u"run", u" of this project" if project and
        r.get("project") == project else u"", fmt(r.get("total")))
    if r.get("sheets"):
        text += u" for {0} sheet{1} ({2} a sheet)".format(
            r["sheets"], u"" if r["sheets"] == 1 else u"s",
            fmt(r.get("per_sheet")))
    if r.get("when"):
        text += u", " + r["when"]
    return text + u"."


class History(object):
    """Earlier runs on this computer, in a JSON list (newest last)."""

    def __init__(self, path):
        self.path = path

    def load(self):
        try:
            with io.open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, list) else []
        except (IOError, OSError, ValueError):
            return []

    def add(self, record):
        runs = self.load() + [record]
        runs = runs[-HISTORY_KEEP:]
        folder = os.path.dirname(self.path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        text = json.dumps(runs, indent=1)
        with io.open(self.path, "w", encoding="utf-8") as handle:
            handle.write(_u(text))
        return runs


def log_lines(timer):
    """The run as text lines: clock offset, step, detail, duration."""
    out = []
    for at, kind, name, detail, secs in timer.events:
        if kind in ("end", "fail"):
            out.append(u"{0:>8}  {1}{2}{3}  {4}".format(
                fmt(at), name, u": " if detail else u"", detail,
                (u"problem after " if kind == "fail" else u"") + fmt(secs)))
        elif kind == "note":
            out.append(u"{0:>8}  {1}".format(fmt(at), detail))
    out.append(u"Total {0} for {1} sheet(s).".format(
        fmt(timer.elapsed()), timer.sheets_done))
    return out


def report_text(title, timer, rows=None):
    """The whole run as plain text: title, log, then the comparison."""
    out = [title, u""] + log_lines(timer)
    if rows:
        out += [u"", u"{0:<28}{1:>12}{2:>12}{3:>12}{4:>8}".format(
            u"Step", u"This run", u"Last", u"Average", u"Change")]
        for n, a, b, c, d in compare_texts(rows):
            out.append(u"{0:<28}{1:>12}{2:>12}{3:>12}{4:>8}".format(
                n, a, b, c, d))
    return u"\n".join(out) + u"\n"


def _u(text):
    try:
        return unicode(text)        # noqa: F821
    except NameError:
        return text
