# -*- coding: utf-8 -*-
"""Find the newest PDF of each sheet in a master set's folder. Pure Python.

    <set folder>\\
        2026-11-20 Permit Set\\        <- one sub-folder per issuance
            A2.01 - Floor Plan Level 2.pdf
            S2.01 - Framing Plan.pdf       (a consultant's split sheet)
            2417 Permit Set 2026-11-20.pdf (combined set: no sheet number
                                            at the front, so ignored)
        2026-12-11 Bulletin 2\\
            A2.01 - Floor Plan Level 2.pdf <- newer: this one wins
        _history\\                       <- "_" folders are skipped
        _printset_log.json

Files are matched to sheets by name only (naming.SheetMatcher). Loose
PDFs directly in the set folder are not read: everything belongs to an
issuance. Sub-folders inside an issuance count as that issuance.

Which print is newest: the issuance date, from (1) the issuance log,
(2) a date in the folder name (2026-12-11, 2026.12.11, 20261211,
12-11-2026, 12.11.26), (3) the newest file in the folder; then the
file's own modified time breaks ties.
"""
import datetime
import os
import re

from flylow_printset import issuelog

DATE_PATTERNS = (
    (re.compile(r"(?<!\d)(\d{4})[-._ ](\d{1,2})[-._ ](\d{1,2})(?!\d)"),
     (0, 1, 2)),
    (re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)"), (0, 1, 2)),
    (re.compile(r"(?<!\d)(\d{1,2})[-._](\d{1,2})[-._](\d{4}|\d{2})(?!\d)"),
     (2, 0, 1)),
)


class Found(object):
    __slots__ = ("path", "number", "issuance", "date", "mtime")

    def __init__(self, path, number, issuance, date, mtime):
        self.path = path
        self.number = number
        self.issuance = issuance      # issuance folder name
        self.date = date              # "YYYY-MM-DD" (or "" if unknown)
        self.mtime = mtime

    @property
    def rank(self):
        return (self.date, self.mtime)

    def __repr__(self):
        return "Found({0!r}, {1!r})".format(self.number, self.path)


class ScanResult(object):

    def __init__(self):
        self.prints = {}          # sheet number -> [Found], newest first
        self.unmatched = []       # PDFs whose name matches no sheet
        self.excluded = []        # PDFs skipped by an exclude pattern
        self.issuances = []       # (name, date) newest first
        self.missing_folder = False

    def latest(self, number):
        found = self.prints.get(number)
        return found[0] if found else None


def date_in_name(name):
    """'YYYY-MM-DD' from a folder name, or ''."""
    for regex, order in DATE_PATTERNS:
        for m in regex.finditer(name):
            parts = m.groups()
            y, mo, d = (int(parts[order[0]]), int(parts[order[1]]),
                        int(parts[order[2]]))
            if y < 100:
                y += 2000
            try:
                return datetime.date(y, mo, d).strftime("%Y-%m-%d")
            except ValueError:
                continue
    return u""


def _stamp_date(stamp):
    try:
        return datetime.datetime.fromtimestamp(stamp).strftime("%Y-%m-%d")
    except (ValueError, OSError, OverflowError):
        return u""


def issuance_folders(folder):
    """Sub-folder names of a set folder, skipping '_' and '.' ones."""
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    return sorted(n for n in names
                  if not n.startswith((u"_", u"."))
                  and os.path.isdir(os.path.join(folder, n)))


def scan(folder, matcher, log=None):
    """Every sheet PDF under `folder`'s issuance folders, newest first."""
    result = ScanResult()
    names = issuance_folders(folder)
    if names is None:
        result.missing_folder = True
        return result
    log = log if log is not None else issuelog.load(folder)
    logged = issuelog.by_folder(log)
    ours = issuelog.issue_pdfs(log)
    for name in names:
        root = os.path.join(folder, name)
        pdfs = []
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith((u"_", u"."))]
            for f in files:
                if f.lower().endswith(u".pdf"):
                    path = os.path.join(base, f)
                    try:
                        mtime = os.path.getmtime(path)
                    except OSError:
                        mtime = 0.0
                    pdfs.append((f, path, mtime))
        entry = logged.get(name.lower()) or {}
        date = entry.get("date") or date_in_name(name)
        if not date and pdfs:
            date = _stamp_date(max(p[2] for p in pdfs))
        result.issuances.append((name, date))
        for f, path, mtime in pdfs:
            if f.lower() in ours or matcher.excluded(f):
                result.excluded.append(path)
                continue
            number = matcher.match(f)
            if number is None:
                result.unmatched.append(path)
                continue
            result.prints.setdefault(number, []).append(
                Found(path, number, name, date, mtime))
    for found in result.prints.values():
        found.sort(key=lambda x: x.rank, reverse=True)
    result.issuances.sort(key=lambda x: x[1], reverse=True)
    return result
