# -*- coding: utf-8 -*-
"""Rows for the print window's sheet list, and its "Tick" choices.
Pure Python.

Status of a sheet, judged against the master sets ticked at the top:
    Not printed     no PDF of it in any ticked set's folder
    Revised since   its current revision differs from the one logged
                    when its newest PDF was printed
    Up to date      the logged revision matches
    Printed         a PDF exists but wasn't printed by this tool (e.g. a
                    consultant's sheet), so its revision isn't known
    Placeholder     a placeholder sheet: can't be printed from Revit;
                    its PDF comes from a consultant
"""
from flylow_printset import issuelog, naming

NOT_PRINTED = u"Not printed"
REVISED = u"Revised since"
UP_TO_DATE = u"Up to date"
PRINTED = u"Printed"
PLACEHOLDER = u"Placeholder"
NEEDS_PRINT = (NOT_PRINTED, REVISED)


class Row(object):
    """Bound to the window's grid: attribute names are column bindings."""

    def __init__(self, sheet):
        self.Print = False
        self.Number = sheet.number
        self.Name = sheet.name
        self.Rev = sheet.rev or u""
        self.InMaster = u""
        self.Last = u""
        self.Status = u""
        self.placeholder = sheet.placeholder
        self.revision_ids = getattr(sheet, "revision_ids", set())


def build(sheets, targets, orders, scans, logs):
    """sheets: number -> sheet; targets: set names; orders: set name ->
    numbers; scans: set name -> scan.ScanResult; logs: set name -> log."""
    logged = dict((t, issuelog.by_folder(logs.get(t) or {}))
                  for t in targets)
    rows = []
    for number in sorted(sheets, key=naming.natural_key):
        sheet = sheets[number]
        row = Row(sheet)
        row.InMaster = u", ".join(t for t in targets
                                  if number in (orders.get(t) or ()))
        newest, newest_set = None, None
        for t in targets:
            res = scans.get(t)
            found = res.latest(number) if res is not None else None
            if found is not None and (newest is None or
                                      found.rank > newest.rank):
                newest, newest_set = found, t
        if newest is not None:
            row.Last = newest.issuance
        if sheet.placeholder:
            row.Status = PLACEHOLDER
        elif newest is None:
            row.Status = NOT_PRINTED
        else:
            entry = logged[newest_set].get(newest.issuance.lower()) or {}
            was = (entry.get("sheets") or {}).get(number)
            if was is None:
                row.Status = PRINTED
            elif was == (sheet.rev or u"-"):
                row.Status = UP_TO_DATE
            else:
                row.Status = REVISED
        rows.append(row)
    return rows


def tick(rows, choice, sheet_sets=None):
    """Tick rows for a choice; returns how many are ticked.
    choice: ("revision", id) | ("changed",) | ("schedule",) |
            ("sheetset", name) | ("none",)"""
    kind = choice[0]
    for r in rows:
        if kind == "revision":
            on = choice[1] in r.revision_ids
        elif kind == "changed":
            on = r.Status in NEEDS_PRINT and bool(r.InMaster)
        elif kind == "schedule":
            on = bool(r.InMaster)
        elif kind == "sheetset":
            on = r.Number in (sheet_sets or {}).get(choice[1], ())
        else:
            on = False
        r.Print = on and not r.placeholder
    return sum(1 for r in rows if r.Print)


def matches(row, text):
    """Search box filter: every word in number, name or status."""
    hay = u" ".join((row.Number, row.Name, row.Status, row.Last)).lower()
    return all(w in hay for w in (text or u"").lower().split())
