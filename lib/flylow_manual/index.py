# -*- coding: utf-8 -*-
"""The whole manual as one JSON index. Pure Python 2.7 / 3.x.

    {"version": 3,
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
import re

VERSION = 3                  # 3: layout lines + info card (v0.4)
EXTENSIONS = (".docx", ".pdf")


class Skip(object):
    """Which sub-folders the scan leaves out (Valet Lite's rules):
    named      a folder whose whole name matches, any depth ("Archive")
    containing a folder whose name contains the text ("old" skips
               "_old" and "Old Versions")
    Matching ignores case. The tool's own image folders and hidden
    folders (".git") are always skipped."""

    def __init__(self, named=(), containing=()):
        self.named = set(n.strip().lower() for n in named if n.strip())
        self.containing = [c.strip().lower() for c in containing
                           if c.strip()]

    @classmethod
    def from_text(cls, named_text, containing_text):
        return cls(split_rules(named_text), split_rules(containing_text))

    def skips(self, name):
        low = (name or u"").lower()
        if low.startswith(u".") or low.startswith(u"_manual_index") or \
                low.startswith(u"manual_index_"):
            return True
        if low in self.named:
            return True
        return any(c in low for c in self.containing)


def split_rules(text):
    """'Archive, _old; Superseded' -> ['archive', '_old', 'superseded']."""
    out = []
    for part in re.split(u"[,;\n]", text or u""):
        part = part.strip().lower()
        if part and part not in out:
            out.append(part)
    return out


def list_sources(folder, skip=None, limit=None, should_stop=None):
    """Manual files in folder and its sub-folders (minus skipped ones),
    sorted by relative path so "01 General.docx" comes before
    "02 Walls.docx". Word lock files (~$...) are skipped. With limit,
    stops after limit + 1 files (so the caller can say "more than N")."""
    skip = skip or Skip()
    found = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not skip.skips(d))
        if should_stop and should_stop():
            break
        for name in filenames:
            if name.startswith(u"~$"):
                continue
            if os.path.splitext(name)[1].lower() in EXTENSIONS:
                full = os.path.join(dirpath, name)
                found.append(os.path.relpath(full, folder))
        if limit is not None and len(found) > limit:
            break
    return sorted(found, key=lambda r: r.lower())


def stamp(path):
    st = os.stat(path)
    return round(st.st_mtime, 3), st.st_size


def _index(folder, docs, partial=False):
    return {"version": VERSION, "folder": folder,
            "built": datetime.datetime.now().isoformat()[:19],
            "partial": partial, "docs": docs}


def build(folder, old=None, can_read_pdf=True, progress=None,
          images_root=None, skip=None, should_stop=None, on_doc=None,
          sources=None):
    """A fresh index for folder, reusing docs from old whose size and
    mtime are unchanged. Pictures are saved under images_root (None: no
    pictures).

    progress(n, total, relpath) is called before each file;
    on_doc(index_so_far) after each file that was actually read, so the
    caller can save as it goes; should_stop() is checked between files.
    index_so_far, and the result when stopped, keep the old entries of
    files not reached yet and have "partial": True.

    Returns (index, problems): problems is [(relpath, message)] for
    files that couldn't be read (they keep their old entry if any)."""
    from flylow_manual import images as IMG
    reused = {}
    for d in (old or {}).get("docs", []):
        reused[d["file"]] = d
    docs, problems = [], []
    if sources is None:
        sources = list_sources(folder, skip, should_stop=should_stop)
        if should_stop and should_stop():      # stopped mid-scan: the
            return _index(folder, list((old or {}).get("docs", [])),
                          True), problems      # list is incomplete

    def so_far(n):
        rest = [reused[r] for r in sources[n:] if r in reused]
        return sorted(docs + rest, key=lambda d: d["file"].lower())

    for n, rel in enumerate(sources):
        if should_stop and should_stop():
            return _index(folder, so_far(n), True), problems
        full = os.path.join(folder, rel)
        if progress:
            progress(n, len(sources), rel)
        try:
            mtime, size = stamp(full)
        except OSError as exc:
            problems.append((rel, u"{0}".format(exc)))
            continue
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
        if on_doc:
            on_doc(_index(folder, so_far(n + 1), n + 1 < len(sources)))
    return _index(folder, docs), problems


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


def stale(index, folder, skip=None, sources=None):
    """Relative paths that are new, changed or gone since index was
    built (gone includes files now in skipped folders)."""
    have = dict((d["file"], (d.get("mtime"), d.get("size")))
                for d in (index or {}).get("docs", []))
    now = list_sources(folder, skip) if sources is None else sources
    changed = []
    for r in now:
        try:
            if have.get(r) != stamp(os.path.join(folder, r)):
                changed.append(r)
        except OSError:
            changed.append(r)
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
