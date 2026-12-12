# -*- coding: utf-8 -*-
"""Join sheet PDFs into one, with a bookmark per sheet.

In Revit (IronPython) this uses PDFsharp 6.2.4 (MIT licence; .NET 8
build for Revit 2025), shipped in bin\\ beside this file with the two
small Microsoft.Extensions DLLs it needs. Version 6.5 and later moved
to AGPL, so don't upgrade past 6.2.x without checking the licence.
In CPython (tests, dev scripts) it uses pypdf.

    merge([(path, bookmark), ...], out_path)           -> MergeResult
    merge([(path, bookmark, group), ...], out_path)    nested bookmarks
    merge([(path, bookmark, group, dest), ...], ...)   + named destination
    split(combined_path, [(page_index, out_path), ...]) one page per file

Sheet-to-sheet links (callout and section heads): Revit's PDF export
writes them as /Link annotations with a GoTo action to a *named*
destination "ViewDestination<sheet element id>", and gives every sheet
page one such destination (/Fit, whole sheet). Revit only writes a
link when its target sheet is in the same export (seen in Jim's
samples, 2026-12-12), so job.py exports ticked sheets together with the
sheets they point to, then split() keeps the ticked pages. merge()
keeps each page's links and writes a fresh destination for every
sheet in the master (`dest`), so the links resolve there.

Each sheet gets a bookmark (under its group's bookmark when a group is
given; consecutive sheets with the same group share one) and a page
label: the page "number" a viewer shows (Bluebeam's and Acrobat's page
box, thumbnails) becomes the bookmark text. A sheet with more than one
page labels the rest "A2.01 - Plan (2)", "(3)"...

Writes to out_path only; files.replace() swaps it in afterwards.
"""
import os

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), u"bin")
_loaded = []


class MergeResult(object):

    def __init__(self):
        self.pages = 0
        self.failed = []          # (path, message) for files that couldn't be read
        self.links = 0            # sheet-to-sheet links kept
        self.dests = 0            # named destinations written


class PdfLibraryError(Exception):
    pass


def layout(entries):
    """Normalise entries to (path, title, group, new_group, dest).
    new_group: this entry opens a new group bookmark. Pure: shared by
    both backends."""
    out, last = [], object()
    for e in entries:
        path, title = e[0], e[1]
        group = e[2] if len(e) > 2 else None
        dest = e[3] if len(e) > 3 else None
        out.append((path, title, group, group is not None and group != last,
                    dest))
        last = group
    return out


def sheet_page_labels(title, count):
    return [title if i == 0 else u"{0} ({1})".format(title, i + 1)
            for i in range(count)]


def _ironpython():
    try:
        import clr  # noqa: F401
        return True
    except ImportError:
        return False


# ----- PDFsharp (Revit) -----------------------------------------------------

def _load_pdfsharp():
    """Load PDFsharp from bin\\ (once). Raises PdfLibraryError."""
    if _loaded:
        return
    import clr
    import System
    from System import AppDomain, ResolveEventHandler
    from System.Reflection import Assembly

    def resolve(sender, args):
        # Its dependencies (Microsoft.Extensions.*) are found in bin\ too.
        # GUESS: Revit 2025 may already have these loaded, in which case
        # .NET never asks and theirs are used.
        name = args.Name.split(u",")[0]
        path = os.path.join(BIN, name + u".dll")
        if os.path.isfile(path):
            return Assembly.LoadFrom(path)
        return None

    try:
        AppDomain.CurrentDomain.AssemblyResolve += ResolveEventHandler(resolve)
        clr.AddReferenceToFileAndPath(os.path.join(BIN, u"PdfSharp.dll"))
    except Exception as exc:
        raise PdfLibraryError(
            u"PDFsharp couldn't be loaded from {0}: {1}".format(BIN, exc))
    _loaded.append(System)


def _merge_pdfsharp(entries, out_path, bookmarks, labels=True):
    _load_pdfsharp()
    from PdfSharp.Pdf import (PdfArray, PdfDictionary, PdfDocument,
                              PdfInteger, PdfName, PdfString)
    from PdfSharp.Pdf.IO import PdfReader, PdfDocumentOpenMode
    result = MergeResult()
    out = PdfDocument()
    page_texts = []
    dests = []                   # (name, PdfPage)
    try:
        parent = None
        for path, title, group, new_group, dest in layout(entries):
            try:
                src = PdfReader.Open(path, PdfDocumentOpenMode.Import)
            except Exception as exc:
                result.failed.append((path, _message(exc)))
                continue
            try:
                first = None
                for i in range(src.PageCount):
                    page = out.AddPage(src.Pages[i])
                    result.links += _keep_links(src.Pages[i], page, out)
                    if first is None:
                        first = page
                if first is not None and dest:
                    dests.append((dest, first))
                if first is not None and bookmarks and title:
                    if group is None:
                        parent = None
                        out.Outlines.Add(title, first, False)
                    else:
                        if new_group or parent is None:
                            parent = out.Outlines.Add(group, first, True)
                        parent.Outlines.Add(title, first, False)
                page_texts += sheet_page_labels(title or u"", src.PageCount)
                result.pages += src.PageCount
            finally:
                src.Dispose()
        if labels and result.pages and any(page_texts):
            # /PageLabels number tree: [0 <</P (label)>> 1 <</P ...>> ...]
            nums = PdfArray(out)
            for i, text in enumerate(page_texts):
                entry = PdfDictionary(out)
                entry.Elements.SetValue("/P", _pdf_text(text))
                nums.Elements.Add(PdfInteger(i))
                nums.Elements.Add(entry)
            tree = PdfDictionary(out)
            tree.Elements.SetValue("/Nums", nums)
            out.Internals.Catalog.Elements.SetValue("/PageLabels", tree)
        if dests:
            # /Names << /Dests << /Names [(name) [page /Fit] ...] >> >>,
            # names sorted as a name tree requires.
            pairs = PdfArray(out)
            for name, page in sorted(dests, key=lambda d: d[0]):
                target = PdfArray(out)
                target.Elements.Add(page)          # written as "n 0 R"
                target.Elements.Add(PdfName("/Fit"))
                pairs.Elements.Add(PdfString(name))
                pairs.Elements.Add(target)
            tree = PdfDictionary(out)
            tree.Elements.SetValue("/Names", pairs)
            names = PdfDictionary(out)
            names.Elements.SetValue("/Dests", tree)
            out.Internals.Catalog.Elements.SetValue("/Names", names)
            result.dests = len(dests)
        if result.pages:
            out.Save(out_path)
    finally:
        out.Dispose()
    return result


def _pdf_text(text):
    """PDF text string: plain for ASCII, UTF-16 otherwise."""
    from PdfSharp.Pdf import PdfString, PdfStringEncoding
    try:
        text.encode("ascii")
        return PdfString(text)
    except (UnicodeEncodeError, UnicodeDecodeError):
        return PdfString(text, PdfStringEncoding.Unicode)


def _keep_links(src_page, page, out):
    """Make sure an imported page keeps its GoTo links to named
    destinations. If PDFsharp's import already copied them, leave them;
    otherwise rebuild each from the source page. Returns the number of
    such links on the page. GUESS: whether PDFsharp keeps /Annots on
    import is untested, so both cases are handled."""
    from PdfSharp.Pdf import (PdfArray, PdfDictionary, PdfInteger, PdfReal,
                              PdfString)
    have = page.Elements.GetArray("/Annots")
    if have is not None and have.Elements.Count:
        return have.Elements.Count
    src = src_page.Elements.GetArray("/Annots")
    if src is None:
        return 0
    links = PdfArray(out)
    for i in range(src.Elements.Count):
        a = src.Elements.GetDictionary(i)
        if a is None or a.Elements.GetName("/Subtype") != "/Link":
            continue
        action = a.Elements.GetDictionary("/A")
        rect = a.Elements.GetArray("/Rect")
        if action is None or rect is None or \
                action.Elements.GetName("/S") != "/GoTo":
            continue
        name = action.Elements.GetString("/D")
        if not name:
            continue
        link = PdfDictionary(out)
        out.Internals.AddObject(link)
        link.Elements.SetName("/Type", "/Annot")
        link.Elements.SetName("/Subtype", "/Link")
        box = PdfArray(out)
        for k in range(4):
            box.Elements.Add(PdfReal(rect.Elements.GetReal(k)))
        link.Elements.SetValue("/Rect", box)
        border = PdfArray(out)
        for _ in range(3):
            border.Elements.Add(PdfInteger(0))
        link.Elements.SetValue("/Border", border)
        go = PdfDictionary(out)
        go.Elements.SetName("/S", "/GoTo")
        go.Elements.SetValue("/D", PdfString(name))
        link.Elements.SetValue("/A", go)
        links.Elements.Add(link)
    if links.Elements.Count:
        page.Elements.SetValue("/Annots", links)
    return links.Elements.Count


def _split_pdfsharp(path, wanted):
    _load_pdfsharp()
    from PdfSharp.Pdf import PdfDocument
    from PdfSharp.Pdf.IO import PdfReader, PdfDocumentOpenMode
    src = PdfReader.Open(path, PdfDocumentOpenMode.Import)
    written = []
    try:
        for index, out_path in wanted:
            if index >= src.PageCount:
                continue
            doc = PdfDocument()
            try:
                page = doc.AddPage(src.Pages[index])
                _keep_links(src.Pages[index], page, doc)
                doc.Save(out_path)
                written.append(out_path)
            finally:
                doc.Dispose()
        return written, src.PageCount
    finally:
        src.Dispose()


def page_count_pdfsharp(path):
    _load_pdfsharp()
    from PdfSharp.Pdf.IO import PdfReader, PdfDocumentOpenMode
    doc = PdfReader.Open(path, PdfDocumentOpenMode.InformationOnly)
    try:
        return doc.PageCount
    finally:
        doc.Dispose()


# ----- pypdf (CPython) ---------------------------------------------------------

def _merge_pypdf(entries, out_path, bookmarks, labels=True):
    from pypdf import PdfReader, PdfWriter
    result = MergeResult()
    writer = PdfWriter()
    parent = None
    spans = []
    dests = []
    for path, title, group, new_group, dest in layout(entries):
        try:
            reader = PdfReader(path)
            pages = list(reader.pages)
        except Exception as exc:
            result.failed.append((path, _message(exc)))
            continue
        start = len(writer.pages)
        for page in pages:
            added = writer.add_page(page)
            result.links += sum(1 for a in (added.get("/Annots") or [])
                                if a.get_object().get("/Subtype") == "/Link")
        if pages and dest:
            dests.append((dest, start))
        if pages and bookmarks and title:
            if group is None:
                parent = None
                writer.add_outline_item(title, start, is_open=False)
            else:
                if new_group or parent is None:
                    parent = writer.add_outline_item(group, start)
                writer.add_outline_item(title, start, parent=parent,
                                        is_open=False)
        spans.append((start, title or u"", len(pages)))
        result.pages += len(pages)
    for name, index in sorted(dests):
        writer.add_named_destination(name, index)
    result.dests = len(dests)
    if labels:
        for start, title, count in spans:
            for i, text in enumerate(sheet_page_labels(title, count)):
                if text:
                    writer.set_page_label(start + i, start + i, prefix=text)
    if result.pages:
        with open(out_path, "wb") as handle:
            writer.write(handle)
    return result


def _split_pypdf(path, wanted):
    from pypdf import PdfReader, PdfWriter
    reader = PdfReader(path)
    written = []
    for index, out_path in wanted:
        if index >= len(reader.pages):
            continue
        writer = PdfWriter()
        writer.add_page(reader.pages[index])
        with open(out_path, "wb") as handle:
            writer.write(handle)
        written.append(out_path)
    return written, len(reader.pages)


# ----- public ------------------------------------------------------------------

def merge(entries, out_path, bookmarks=True, labels=True):
    """Join `entries` [(pdf path, title[, group])] into out_path."""
    if _ironpython():
        return _merge_pdfsharp(entries, out_path, bookmarks, labels)
    return _merge_pypdf(entries, out_path, bookmarks, labels)


def labels_from_ranges(count, ranges):
    """Page labels for `count` pages from /PageLabels ranges
    [(first page index, prefix, style, start)], style one of D R r A a
    or None (prefix only). Pages before the first range: '1', '2'..."""
    ranges = sorted(ranges, key=lambda r: r[0])
    out = []
    for i in range(count):
        current = None
        for r in ranges:
            if r[0] <= i:
                current = r
        if current is None:
            out.append(u"{0}".format(i + 1))
            continue
        first, prefix, style, start = current
        n = (start or 1) + i - first
        out.append((prefix or u"") + _styled(n, style))
    return out


def _styled(n, style):
    if not style:
        return u""
    if style == u"D":
        return u"{0}".format(n)
    if style in (u"R", u"r"):
        text = _roman(n)
        return text if style == u"R" else text.lower()
    if style in (u"A", u"a"):
        letter = chr(ord("A") + (n - 1) % 26) * ((n - 1) // 26 + 1)
        return letter if style == u"A" else letter.lower()
    return u""


def _roman(n):
    out = u""
    for value, numeral in ((1000, u"M"), (900, u"CM"), (500, u"D"),
                           (400, u"CD"), (100, u"C"), (90, u"XC"),
                           (50, u"L"), (40, u"XL"), (10, u"X"), (9, u"IX"),
                           (5, u"V"), (4, u"IV"), (1, u"I")):
        while n >= value:
            out += numeral
            n -= value
    return out


def _ranges_pdfsharp(doc):
    root = doc.Internals.Catalog.Elements.GetDictionary("/PageLabels")
    ranges = []

    def walk(node, depth=0):
        if node is None or depth > 20:
            return
        nums = node.Elements.GetArray("/Nums")
        if nums is not None:
            for i in range(0, nums.Elements.Count - 1, 2):
                first = nums.Elements.GetInteger(i)
                d = nums.Elements.GetDictionary(i + 1)
                if d is None:
                    continue
                style = d.Elements.GetName("/S") or u""
                ranges.append((first, d.Elements.GetString("/P") or u"",
                               style.lstrip(u"/") or None,
                               d.Elements.GetInteger("/St") or 1))
        kids = node.Elements.GetArray("/Kids")
        if kids is not None:
            for i in range(kids.Elements.Count):
                walk(kids.Elements.GetDictionary(i), depth + 1)
    walk(root)
    return ranges


def page_labels(path):
    """Each page's label (the page "number" a viewer shows), e.g.
    'S101 - Structural Plans', or '1', '2'... when the PDF has none."""
    if _ironpython():
        _load_pdfsharp()
        from PdfSharp.Pdf.IO import PdfReader, PdfDocumentOpenMode
        doc = PdfReader.Open(path, PdfDocumentOpenMode.Import)
        try:
            return labels_from_ranges(doc.PageCount, _ranges_pdfsharp(doc))
        finally:
            doc.Dispose()
    from pypdf import PdfReader
    reader = PdfReader(path)
    return list(reader.page_labels)


def split(path, wanted):
    """Write single pages of `path` to files: wanted = [(page index,
    out path)]. Returns (paths written, page count of `path`)."""
    if _ironpython():
        return _split_pdfsharp(path, wanted)
    return _split_pypdf(path, wanted)


def available():
    """'' when merging will work here, else the reason."""
    if not _ironpython():
        try:
            import pypdf  # noqa: F401
            return u""
        except ImportError:
            return u"pypdf isn't installed."
    try:
        _load_pdfsharp()
        return u""
    except PdfLibraryError as exc:
        return u"{0}".format(exc)


def _message(exc):
    try:
        return u"{0}".format(exc).strip() or exc.__class__.__name__
    except Exception:
        return exc.__class__.__name__
