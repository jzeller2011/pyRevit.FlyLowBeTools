# -*- coding: utf-8 -*-
"""Images and exhibits. Pure Python 2.7 / 3.x.

The index keeps text only. Each picture is saved as a file in an image
folder beside the index, and its place in the text is a marker line:

    \\u2063img:<doc key>/<file name>|<display width in px>

so a section's text stays one string (easy to search and store) and the
reader draws a picture wherever a marker line is. Search and Copy strip
the markers.

Image folder: <index file name without .json>_images/ (next to the shared
index, or next to the per-user one).

Formats: PNG/JPEG/GIF/BMP/TIFF show as they are. EMF/WMF (common for
exhibits pasted from Visio, Excel or CAD) are kept as they are and
converted to PNG by the viewer in Revit with System.Drawing (UNTESTED).
"""
import hashlib
import os
import re

MARK = u"⁣img:"
SHOWABLE = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff")
METAFILE = (".emf", ".wmf")
EMU_PER_PX = 9525            # Word sizes are in EMU: 914400 per inch, 96 px
_MARK_LINE = re.compile(u"^" + re.escape(MARK) + u".*$", re.M)


def marker(rel, width=None):
    return u"{0}{1}|{2}".format(MARK, rel, int(width) if width else u"")


def parse(line):
    """(rel, width or None) for a marker line, else None."""
    if not line.startswith(MARK):
        return None
    rel, _, w = line[len(MARK):].partition(u"|")
    try:
        width = int(w)
    except ValueError:
        width = None
    return rel, width


def strip(text):
    """Text without marker lines (for search, snippets and Copy)."""
    if MARK not in (text or u""):
        return text or u""
    return re.sub(u"\n{2,}", u"\n", _MARK_LINE.sub(u"", text)).strip()


def count(text):
    return (text or u"").count(MARK)


def images_dir(index_path):
    return os.path.splitext(index_path)[0] + u"_images"


def doc_key(rel_path):
    """A folder name per source file: readable stem + short hash, so two
    files with the same name in different sub-folders don't collide."""
    stem = os.path.splitext(os.path.basename(rel_path))[0]
    stem = re.sub(r"[^A-Za-z0-9_-]+", u"_", stem)[:40].strip(u"_") or u"doc"
    h = hashlib.md5(rel_path.lower().encode("utf-8")).hexdigest()[:6]
    return u"{0}_{1}".format(stem, h)


class Sink(object):
    """Saves a document's images under root/<doc key>/ and returns the
    marker for each. Pass one to a reader; None means "skip images"."""

    def __init__(self, root, rel_path):
        self.root = root
        self.key = doc_key(rel_path)
        self.saved = []

    def save(self, name, data, width=None):
        name = os.path.basename(name)
        rel = u"{0}/{1}".format(self.key, name)
        full = os.path.join(self.root, self.key, name)
        if not (os.path.isfile(full) and os.path.getsize(full) == len(data)):
            folder = os.path.dirname(full)
            if not os.path.isdir(folder):
                os.makedirs(folder)
            with open(full, "wb") as f:
                f.write(data)
        self.saved.append(rel)
        return marker(rel, width)
