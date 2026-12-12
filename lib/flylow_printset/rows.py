# -*- coding: utf-8 -*-
"""Rows for the print window's sheet list, and its "Tick" choices.
Pure Python.

Status of a sheet, judged against the master sets ticked at the top:
    Not exported    no PDF of it in any ticked set's folder
    Revised since   its current revision differs from the one logged
                    when its newest PDF was exported
    Up to date      the logged revision matches
    Other PDF       a PDF exists but wasn't exported by this tool (e.g. a
                    consultant's sheet), so its revision isn't known
    Placeholder     a placeholder sheet: can't be exported from Revit;
                    its PDF comes from a consultant
"""
from flylow_printset import naming

NOT_PRINTED = u"Not exported"
REVISED = u"Revised since"
UP_TO_DATE = u"Up to date"
PRINTED = u"Other PDF"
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


def build(sheets, targets, orders, scans, logs=None):
    """sheets: number -> sheet; targets: set names; orders: set name ->
    numbers; scans: set name -> scan.ScanResult (which carries its
    folders' issuance logs). `logs` is no longer needed."""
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
            entry = scans[newest_set].log_entry(newest)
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


def set_print(rows, on):
    """Tick (on=True) or untick rows; placeholders never tick. Returns
    how many rows changed."""
    changed = 0
    for r in rows:
        value = bool(on) and not r.placeholder
        if r.Print != value:
            r.Print = value
            changed += 1
    return changed


def click_targets(shown, row, selected, anchor=None, shift=False):
    """Which rows a click on `row`'s tick box sets, and to what.

    shift + an anchor (the last tick box clicked) in view: every row
        from the anchor to this one, set to the anchor's state.
    `row` is one of several selected rows: all selected rows, set to
        the opposite of the clicked box's current state.
    Otherwise None: an ordinary click on one box.
    Returns (rows, on) or None."""
    if shift and anchor is not None and anchor in shown and row in shown:
        a, b = sorted((shown.index(anchor), shown.index(row)))
        return shown[a:b + 1], anchor.Print
    if row in selected and len(selected) > 1:
        return list(selected), not row.Print
    return None
