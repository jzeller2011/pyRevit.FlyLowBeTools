# -*- coding: utf-8 -*-
"""Project settings for Print Set. Pure Python (2/3).

One JSON document per project (stored in the model by storage.py):

    {"version": 1,
     "issuance_folder": "{date} {description}",
     "sheet_file": "{number} - {name}",
     "issue_pdf": "{project} {description} {date}",
     "exclude": "*Combined*",
     "history_keep": 10,
     "group_bookmarks": true,
     "disciplines": "A=Architectural; S=Structural; ...",
     "links": "text",
     "sets": [{"name": "Contract Documents",
               "folder": "\\\\server\\2417\\Assembled Packages\\CDs",
               "print_folder": "Architectural",
               "master": "\\\\server\\2417\\Issued\\2417 CDs - Current.pdf",
               "schedule": "Sheet Index - CDs",
               "pdf_setup": "Half Size B&W",
               "bookmarks": true}]}

A master set's `folder` holds one sub-folder per issuance; every sheet
PDF found under those (by file name) can go into the master. Sets may
share a folder. `schedule` is a Sheet List schedule's name: it decides
which sheets are in the master and their order. `pdf_setup` is one of
the model's saved PDF export setups ("" = Revit's defaults).
"""
import copy
import json

from flylow_printset import disciplines, naming

VERSION = 1

DEFAULTS = {
    "version": VERSION,
    "issuance_folder": u"{date} {description}",
    "sheet_file": u"{number} - {name}",
    "issue_pdf": u"{project} {description} {date}",
    "exclude": u"",
    "history_keep": 10,
    "group_bookmarks": True,
    "disciplines": u"",           # "" = disciplines.DEFAULT
    "links": u"text",             # text | referenced | set | off  (see job.py)
    "date_format": u"%Y%m%d",     # {date} without its own format (office: YYYYMMDD)
    "sets": [],
}

LINK_MODES = (u"text", u"referenced", u"set", u"off")

SET_DEFAULTS = {
    "name": u"",
    "folder": u"",
    "print_folder": u"",          # "" = issuances directly in folder
    "master": u"",
    "schedule": u"",
    "pdf_setup": u"",
    "bookmarks": True,
}


def new_set(name=u"Contract Documents"):
    s = copy.deepcopy(SET_DEFAULTS)
    s["name"] = name
    return s


def normalise(data):
    """Fill gaps with defaults; drop anything unknown. Never raises."""
    out = copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict):
        return out
    for key in DEFAULTS:
        if key in data and key != "sets":
            out[key] = data[key]
    try:
        out["history_keep"] = max(0, int(out["history_keep"]))
    except (TypeError, ValueError):
        out["history_keep"] = DEFAULTS["history_keep"]
    for raw in data.get("sets") or []:
        if not isinstance(raw, dict):
            continue
        s = copy.deepcopy(SET_DEFAULTS)
        for key in SET_DEFAULTS:
            if key in raw:
                s[key] = raw[key]
        s["bookmarks"] = bool(s["bookmarks"])
        out["sets"].append(s)
    out["group_bookmarks"] = bool(out["group_bookmarks"])
    if out["links"] not in LINK_MODES:
        out["links"] = DEFAULTS["links"]
    out["version"] = VERSION
    return out


def discipline_table(data):
    return disciplines.parse(data.get("disciplines") or disciplines.DEFAULT)


def loads(text):
    try:
        return normalise(json.loads(text)) if text else normalise(None)
    except ValueError:
        return normalise(None)


def dumps(data):
    return json.dumps(normalise(data), indent=1, sort_keys=True)


def find_set(data, name):
    for s in data.get("sets", []):
        if s.get("name") == name:
            return s
    return None


def problems(data):
    """Messages for settings that can't work, for the settings window."""
    found = []
    found += [u"Sheet file name: " + p for p in
              naming.pattern_problems(data.get("sheet_file"), True)]
    found += [u"Issuance folder name: " + p for p in
              naming.pattern_problems(data.get("issuance_folder"))]
    if (data.get("issue_pdf") or u"").strip():
        found += [u"Issuance PDF name: " + p for p in
                  naming.pattern_problems(data.get("issue_pdf"))]
    found += disciplines.problems(data.get("disciplines"))
    names = [s.get("name", u"").strip() for s in data.get("sets", [])]
    for i, s in enumerate(data.get("sets", [])):
        label = names[i] or u"(set {0})".format(i + 1)
        if not names[i]:
            found.append(u"{0}: give the master set a name.".format(label))
        elif names.count(names[i]) > 1:
            found.append(u"{0}: two master sets have this name.".format(
                label))
        if not (s.get("folder") or u"").strip():
            found.append(u"{0}: pick the folder for sheet PDFs.".format(
                label))
        if not (s.get("master") or u"").strip():
            found.append(u"{0}: pick the master PDF file.".format(label))
        elif not s["master"].lower().endswith(u".pdf"):
            found.append(u"{0}: the master file must end in .pdf.".format(
                label))
        if not (s.get("schedule") or u"").strip():
            found.append(u"{0}: pick the Sheet List schedule that sets the "
                         u"master's sheets and order.".format(label))
    return found
