# -*- coding: utf-8 -*-
"""What goes in a master PDF, and in what order. Pure Python.

The order comes from a Sheet List schedule. revit_data.schedule_grid()
gives its body as rows of cell text; schedule_numbers() finds the
column that holds sheet numbers (the one with the most matches) and
reads them top to bottom, skipping headers, group rows and blanks.
"""
from flylow_printset import naming


def schedule_numbers(rows, numbers):
    """Sheet numbers in schedule order. `rows`: list of lists of cell
    text; `numbers`: every sheet number in the model."""
    known = dict((naming.number_key(n), n) for n in numbers)
    if not rows:
        return []
    width = max(len(r) for r in rows)
    best, best_hits = None, 0
    for col in range(width):
        hits = sum(1 for r in rows if col < len(r)
                   and naming.number_key(r[col]) in known)
        if hits > best_hits:
            best, best_hits = col, hits
    if best is None:
        return []
    out, seen = [], set()
    for r in rows:
        if best < len(r):
            n = known.get(naming.number_key(r[best]))
            if n is not None and n not in seen:
                seen.add(n)
                out.append(n)
    return out


class Page(object):
    __slots__ = ("number", "name", "path", "issuance", "bookmark")

    def __init__(self, number, name, path, issuance):
        self.number = number
        self.name = name
        self.path = path
        self.issuance = issuance
        self.bookmark = u"{0} - {1}".format(number, name) if name \
            else number


class MasterPlan(object):

    def __init__(self):
        self.pages = []           # [Page] in schedule order
        self.never_printed = []   # scheduled sheet numbers with no PDF
        self.unscheduled = []     # sheets with a PDF but not in the schedule

    def summary(self):
        text = u"{0} in the master".format(plural(len(self.pages), u"sheet"))
        if self.never_printed:
            text += u"; {0} in the schedule never printed".format(
                plural(len(self.never_printed), u"sheet"))
        if self.unscheduled:
            text += u"; {0} printed but not in the schedule (left out)" \
                .format(plural(len(self.unscheduled), u"sheet"))
        return text


def build(order, scan_result, names):
    """`order`: sheet numbers from schedule_numbers(); `scan_result`: a
    scan.ScanResult; `names`: sheet number -> sheet name."""
    plan = MasterPlan()
    for number in order:
        found = scan_result.latest(number)
        if found is None:
            plan.never_printed.append(number)
        else:
            plan.pages.append(Page(number, names.get(number, u""),
                                   found.path, found.issuance))
    scheduled = set(order)
    plan.unscheduled = sorted((n for n in scan_result.prints
                               if n not in scheduled), key=naming.natural_key)
    return plan


def plural(count, word):
    return u"{0} {1}{2}".format(count, word, u"" if count == 1 else u"s")
