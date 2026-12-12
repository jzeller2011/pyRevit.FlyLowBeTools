# -*- coding: utf-8 -*-
"""What changed in a master between two rebuilds. Pure Python.

Each rebuild records the master's contents (which PDF each sheet came
from) in _history\\<master name>.contents.json. The next rebuild compares
against it:

    Added      in the master now, not before
    Removed    in the master before, not now (with why, when known)
    Revised    same sheet, a different PDF (newer issuance or re-print)
    Moved      same PDF, different position (schedule reordered)

The summary is shown in the results and added to the top of
"<master name> - Changes.txt" beside the master, newest run first.
"""
import io
import json
import os

from flylow_printset import files

CHANGES_SUFFIX = u" - Changes.txt"


def state_path(master):
    stem = os.path.splitext(os.path.basename(master))[0]
    return os.path.join(files.history_dir(master),
                        stem + u".contents.json")


def changes_path(master):
    stem = os.path.splitext(master)[0]
    return stem + CHANGES_SUFFIX


def contents(pages):
    """Record for plan pages: [{number, name, file, issuance, mtime}]."""
    out = []
    for p in pages:
        try:
            mtime = os.path.getmtime(p.path)
        except OSError:
            mtime = 0.0
        out.append({"number": p.number, "name": p.name, "file": p.path,
                    "issuance": p.issuance, "mtime": round(mtime, 1)})
    return out


def load_state(master):
    try:
        with io.open(state_path(master), encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else None
    except (IOError, OSError, ValueError):
        return None


def save_state(master, record):
    folder = files.history_dir(master)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    text = json.dumps(record, indent=1)
    with io.open(state_path(master), "w", encoding="utf-8") as handle:
        handle.write(_u(text))


class Diff(object):

    def __init__(self):
        self.first = False        # no earlier record to compare with
        self.added = []           # entries
        self.removed = []         # (entry, why)
        self.revised = []         # (old entry, new entry)
        self.moved = []           # entries
        self.unchanged = 0

    @property
    def any(self):
        return bool(self.added or self.removed or self.revised or self.moved)

    def counts(self):
        if self.first:
            return u"first record: {0} sheets".format(len(self.added))
        parts = [u"{0} added".format(len(self.added)),
                 u"{0} removed".format(len(self.removed)),
                 u"{0} revised".format(len(self.revised))]
        if self.moved:
            parts.append(u"{0} moved".format(len(self.moved)))
        parts.append(u"{0} unchanged".format(self.unchanged))
        return u", ".join(parts)


def compare(old, new, why_removed=None):
    """old: earlier record or None; new: contents(); why_removed: sheet
    number -> reason text."""
    diff = Diff()
    why_removed = why_removed or {}
    if old is None:
        diff.first = True
        diff.added = list(new)
        return diff
    before = dict((e["number"], e) for e in old)
    after = dict((e["number"], e) for e in new)
    old_pos = dict((e["number"], i) for i, e in enumerate(old))
    kept = [e["number"] for e in new if e["number"] in before]
    in_order = _longest_run(kept, old_pos)
    for e in new:
        o = before.get(e["number"])
        if o is None:
            diff.added.append(e)
        elif o.get("file") != e.get("file") or \
                abs(float(o.get("mtime") or 0) -
                    float(e.get("mtime") or 0)) > 2:
            diff.revised.append((o, e))
        elif e["number"] not in in_order:
            diff.moved.append(e)
        else:
            diff.unchanged += 1
    for e in old:
        if e["number"] not in after:
            diff.removed.append((e, why_removed.get(e["number"], u"")))
    return diff


def _longest_run(numbers, old_pos):
    """Sheets that kept their relative order: the longest subsequence of
    `numbers` whose old positions increase. The rest have moved."""
    pos = [old_pos[n] for n in numbers]
    best, prev = [1] * len(pos), [-1] * len(pos)
    for i in range(len(pos)):
        for j in range(i):
            if pos[j] < pos[i] and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    keep = set()
    i = max(range(len(pos)), key=lambda k: best[k]) if pos else -1
    while i >= 0:
        keep.add(numbers[i])
        i = prev[i]
    return keep


def _label(e):
    return u"{0} - {1}".format(e["number"], e["name"]) if e.get("name") \
        else e["number"]


def lines(diff):
    """Plain-text lines describing a Diff (no header)."""
    out = [diff.counts().capitalize() + u"."]
    if diff.first:
        out.append(u"No earlier record to compare with, so this run is the "
                   u"starting point.")
        return out
    for e in diff.added:
        out.append(u"  Added    {0}  (from {1})".format(_label(e),
                                                       e["issuance"]))
    for o, e in diff.revised:
        if o.get("issuance") != e.get("issuance"):
            how = u"{0} -> {1}".format(o.get("issuance"), e.get("issuance"))
        else:
            how = u"re-exported in {0}".format(e.get("issuance"))
        out.append(u"  Revised  {0}  ({1})".format(_label(e), how))
    for o, why in diff.removed:
        out.append(u"  Removed  {0}{1}".format(
            _label(o), u"  ({0})".format(why) if why else u""))
    for e in diff.moved:
        out.append(u"  Moved    {0}  (new place in the schedule)".format(
            _label(e)))
    return out


def write_log(master, header, body_lines):
    """Add an entry to the top of the master's Changes.txt. Returns path."""
    path = changes_path(master)
    old = u""
    try:
        with io.open(path, encoding="utf-8-sig") as handle:
            old = handle.read()
    except (IOError, OSError):
        pass
    entry = u"\n".join([header, u"-" * len(header)] + body_lines) + u"\n"
    with io.open(path, "w", encoding="utf-8-sig") as handle:
        handle.write(entry + (u"\n" + old if old else u""))
    return path


def _u(text):
    try:
        return unicode(text)        # noqa: F821
    except NameError:
        return text
