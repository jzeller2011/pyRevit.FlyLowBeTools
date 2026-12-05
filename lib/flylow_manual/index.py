# -*- coding: utf-8 -*-
"""The whole manual as one JSON index. Pure Python 2.7 / 3.x.

    {"version": 2,
     "built": "2026-12-04T21:40:00",
     "folder": "\\\\server\\Standards\\Manual",
     "docs": [{"file": "02 - Walls.docx",     # relative to folder
               "kind": "docx" | "pdf",
               "mtime": 1733350000.0, "size": 123456,
               "images": "<folder its pictures were saved in>" or null,
               "tree": {section tree, see model.py}}]}

Pictures are files in an images folder (see images.py); "images" is
stored per doc because a per-user index can mix docs from the shared
index (pictures beside the shared index) with docs re-read on this
computer (pictures in the user's folder).

Where it lives (GUESS, to confirm with Jim):
  1. Next to the manual, <folder>/_manual_index.json, built once by
     whoever publishes the manual, so every user loads it instantly.
  2. Otherwise a per-user copy in %APPDATA%\\pyRevit\\FlyLowBeTools\\.
A doc is re-read only when its size or modified time changed.

Readers are chosen per extension. .pdf needs pypdf (CPython). In
IronPython a changed PDF is reported as stale instead of re-read.
"""
import datetime
import io
import json
import os

VERSION = 2
EXTENSIONS = (".docx", ".pdf")


def list_sources(folder):
    """Manual files in folder (and its sub-folders), sorted by relative
    path so "01 General.docx" comes before "02 Walls.docx". Word lock
    files (~$...) are skipped."""
    found = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames.sort()
        for name in filenames:
            if name.startswith(u"~$"):
                continue
            if os.path.splitext(name)[1].lower() in EXTENSIONS:
                full = os.path.join(dirpath, name)
                found.append(os.path.relpath(full, folder))
    return sorted(found, key=lambda r: r.lower())


def stamp(path):
    st = os.stat(path)
    return round(st.st_mtime, 3), st.st_size


def build(folder, old=None, can_read_pdf=True, progress=None,
          images_root=None):
    """A fresh index for folder, reusing docs from old whose size and
    mtime are unchanged. Pictures are saved under images_root (None: no
    pictures). Returns (index, problems) where problems is
    [(relpath, message)] for files that couldn't be read (they keep
    their old entry if there was one)."""
    from flylow_manual import images as IMG
    reused = {}
    for d in (old or {}).get("docs", []):
        reused[d["file"]] = d
    docs, problems = [], []
    sources = list_sources(folder)
    for n, rel in enumerate(sources):
        full = os.path.join(folder, rel)
        if progress:
            progress(n, len(sources), rel)
        mtime, size = stamp(full)
        prev = reused.get(rel)
        if prev and prev.get("mtime") == mtime and prev.get("size") == size:
            docs.append(prev)
            continue
        kind = os.path.splitext(rel)[1].lower().lstrip(".")
        sink = IMG.Sink(images_root, rel) if images_root else None
        try:
            tree = read_source(full, kind, can_read_pdf, sink)
        except Exception as exc:  # noqa - report and keep going
            problems.append((rel, u"{0}".format(exc)))
            if prev:
                docs.append(prev)
            continue
        docs.append({"file": rel, "kind": kind, "mtime": mtime,
                     "size": size, "images": images_root, "tree": tree})
    index = {"version": VERSION, "folder": folder,
             "built": datetime.datetime.now().isoformat()[:19],
             "docs": docs}
    return index, problems


def read_source(path, kind, can_read_pdf=True, sink=None):
    if kind == "docx":
        from flylow_manual import docx_reader
        return docx_reader.read(path, sink=sink)
    if kind == "pdf":
        if not can_read_pdf:
            raise RuntimeError(u"PDFs can only be read when the index is "
                               u"built (needs CPython + pypdf).")
        from flylow_manual import pdf_reader
        return pdf_reader.read(path, sink=sink)
    raise ValueError(u"Unsupported file type: " + kind)


def stale(index, folder):
    """Relative paths that are new, changed or gone since index was
    built."""
    have = dict((d["file"], (d.get("mtime"), d.get("size")))
                for d in (index or {}).get("docs", []))
    now = list_sources(folder)
    changed = [r for r in now
               if have.get(r) != stamp(os.path.join(folder, r))]
    gone = [r for r in have if r not in now]
    return changed + gone


def load(path):
    if not os.path.isfile(path):
        return None
    with io.open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if data.get("version") != VERSION:
        return None               # old format: rebuild
    return data


def save(index, path):
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    tmp = path + u".tmp"
    text = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    if not isinstance(text, type(u"")):
        text = text.decode("utf-8")
    with io.open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    if os.path.exists(path):
        os.remove(path)
    os.rename(tmp, path)
