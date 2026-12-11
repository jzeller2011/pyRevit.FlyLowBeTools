# -*- coding: utf-8 -*-
"""Issuance log, one JSON file in each master set's folder. Pure Python.

    {"issuances": [{"folder": "2026-12-11 Bulletin 2",
                    "date": "2026-12-11", "time": "14:02", "by": "jim",
                    "description": "Bulletin 2", "sets": ["Contract Documents"],
                    "issue_pdf": "2417 Bulletin 2 2026-12-11.pdf",
                    "sheets": {"A2.01": "4", "A2.02": "-"}}]}

Used for: the date of each issuance folder (so the newest print wins),
the revision each sheet was printed at (for "Revised since"), and the
issuance PDFs this tool made, which are never mistaken for sheets.
A missing or damaged log is not an error: folder names and file dates
stand in for it.
"""
import io
import json
import os

from flylow_printset import LOG_FILENAME


def path_for(folder):
    return os.path.join(folder, LOG_FILENAME)


def load(folder):
    try:
        with io.open(path_for(folder), encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict) and isinstance(data.get("issuances"),
                                                 list):
            return data
    except (IOError, OSError, ValueError):
        pass
    return {"issuances": []}


def save(folder, data):
    text = json.dumps(data, indent=1, sort_keys=True)
    tmp = path_for(folder) + u".tmp"
    with io.open(tmp, "w", encoding="utf-8") as handle:
        handle.write(_u(text))
    from flylow_printset import files
    files.replace(tmp, path_for(folder))


def add(data, entry):
    """Add or merge an issuance (same folder = a late addition)."""
    for old in data["issuances"]:
        if old.get("folder", u"").lower() == entry["folder"].lower():
            sheets = dict(old.get("sheets") or {})
            sheets.update(entry.get("sheets") or {})
            old.update(entry)
            old["sheets"] = sheets
            return data
    data["issuances"].append(entry)
    return data


def by_folder(data):
    return dict((e.get("folder", u"").lower(), e)
                for e in data.get("issuances", []))


def issue_pdfs(data):
    """Lower-case names of issuance PDFs this tool wrote."""
    return set((e.get("issue_pdf") or u"").lower()
               for e in data.get("issuances", []) if e.get("issue_pdf"))


def _u(text):
    try:
        return unicode(text)        # noqa: F821
    except NameError:
        return text
