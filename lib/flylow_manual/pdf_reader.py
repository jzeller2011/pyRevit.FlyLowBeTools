# -*- coding: utf-8 -*-
"""Read a PDF into a section tree. CPython 3 only: uses pypdf
(pure Python, BSD licence, `pip install pypdf`), which won't run in
IronPython 2.7. So PDFs are read when the index is built
(dev/build_manual_index.py, or a CPython pyRevit button later), and the
viewer in Revit only reads the finished index.

Headings come from the PDF's bookmarks (its outline): most PDFs exported
from Word with "Create bookmarks using headings" have one per heading,
nested the same way. Each bookmark's text runs from its page to the next
bookmark's page.

GUESS / heuristic:
  * Two headings on one page: the page text is split where the next
    heading's title appears in it. When the title can't be found (the
    bookmark text differs from the printed text) the whole page goes to
    both sections.
  * No bookmarks at all: one section per page ("Page 12"). Finding
    headings from font size is possible with pypdf's visitor_text, but
    is a later step if Jim's PDFs need it.
  * Scanned PDFs (images, no text layer) give empty text: they need OCR
    first.

Images: embedded pictures (raster) are saved through an images.Sink and
their markers go at the end of their page's text, so they land in the
section that page's end belongs to. Where on the page they sat is lost.
Pictures repeated on many pages (logos in the page header) and tiny ones
are skipped. Exhibits drawn as vector graphics (most CAD/Visio exports)
are NOT pictures to a PDF and won't come through: showing those needs a
page snapshot (pypdfium2 can render pages), a possible later step.
"""
import hashlib
import os
import re

from flylow_manual import model


MIN_IMAGE_BYTES = 3000       # smaller = icons, rules, bullets (GUESS)
MAX_REPEATS = 2              # on more pages than this = header/footer art


def read(path, title=None, sink=None):
    from pypdf import PdfReader          # CPython only
    reader = PdfReader(path)
    pages = [_clean(p.extract_text() or u"") for p in reader.pages]
    if sink is not None:
        for i, lines in enumerate(page_images(reader, sink)):
            if lines:
                pages[i] = pages[i] + u"\n" + u"\n".join(lines)
    meta_title = None
    try:
        meta_title = (reader.metadata or {}).get("/Title")
    except Exception:
        pass
    title = title or (meta_title or u"").strip() or \
        os.path.splitext(os.path.basename(path))[0]
    marks = list(_bookmarks(reader, reader.outline, 1))
    if not marks:
        flat = [(1, u"Page {0}".format(i + 1), i + 1, t)
                for i, t in enumerate(pages)]
    else:
        flat = split_pages(pages, marks)
    return model.tree_from_flat(title, flat)


def page_images(reader, sink):
    """[[marker line, ...] per page]."""
    found = []                      # per page: [(digest, name, data)]
    seen = {}
    for i, page in enumerate(reader.pages):
        here = []
        try:
            imgs = list(page.images)
        except Exception:
            imgs = []
        for img in imgs:
            try:
                data = img.data
            except Exception:
                continue
            if len(data) < MIN_IMAGE_BYTES:
                continue
            d = hashlib.md5(data).hexdigest()
            seen[d] = seen.get(d, 0) + 1
            here.append((d, u"p{0}_{1}".format(i + 1, img.name), data))
        found.append(here)
    out = []
    for here in found:
        out.append([sink.save(name, data) for d, name, data in here
                    if seen[d] <= MAX_REPEATS])
    return out


def _bookmarks(reader, outline, level):
    """Yield (level, title, page) from pypdf's nested outline list. A
    nested list holds the children of the item just before it."""
    for item in outline or []:
        if isinstance(item, list):
            for sub in _bookmarks(reader, item, level + 1):
                yield sub
            continue
        try:
            page = reader.get_destination_page_number(item) + 1
        except Exception:
            page = None
        title = (getattr(item, "title", None) or u"").strip()
        if title and page:
            yield (level, title, page)


def split_pages(pages, marks):
    """pages: page texts (index 0 = page 1); marks: [(level, title, page)]
    in reading order. Returns [(level, title, page, text)], with text
    before the first bookmark as a level-0 entry. Pure; tested."""
    flat = []
    first = marks[0][2]
    if first > 1:
        flat.append((0, u"", 1, u"\n".join(pages[:first - 1]).strip()))
    for i, (level, title, page) in enumerate(marks):
        nxt = marks[i + 1] if i + 1 < len(marks) else None
        end_page = nxt[2] if nxt else len(pages)
        chunk = list(pages[page - 1:end_page])
        if not chunk:
            chunk = [u""]
        # start: cut the first page at this heading's title
        chunk[0] = _from_title(chunk[0], title)
        # end: next heading starts on the last page of the chunk -> cut there
        if nxt:
            last = len(chunk) - 1
            i = _find(chunk[last], nxt[1])
            if i >= 0:
                chunk[last] = chunk[last][:i]
            elif last > 0:
                # next heading's page, but its title isn't printed as
                # bookmarked: assume that page belongs to the next section
                chunk.pop()
        text = u"\n".join(chunk).strip()
        if text.lower().startswith(title.lower()):
            text = text[len(title):].strip()
        flat.append((level, title, page, text))
    return flat


def _find(text, title):
    pat = r"\s+".join(re.escape(w) for w in title.split())
    m = re.search(pat, text, re.I)
    return m.start() if m else -1


def _from_title(text, title):
    i = _find(text, title)
    return text[i:] if i >= 0 else text


def _clean(text):
    # pypdf joins hyphenated line breaks poorly; keep it simple for now.
    text = text.replace(u"\r", u"")
    return re.sub(u"[ \t]+\n", u"\n", text)
