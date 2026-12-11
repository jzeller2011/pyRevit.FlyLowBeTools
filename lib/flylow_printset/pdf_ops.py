# -*- coding: utf-8 -*-
"""Join sheet PDFs into one, with a bookmark per sheet.

In Revit (IronPython) this uses PDFsharp 6.2.4 (MIT licence; .NET 8
build for Revit 2025), shipped in bin\\ beside this file with the two
small Microsoft.Extensions DLLs it needs. Version 6.5 and later moved
to AGPL, so don't upgrade past 6.2.x without checking the licence.
In CPython (tests, dev scripts) it uses pypdf.

    merge([(path, bookmark), ...], out_path)  -> MergeResult

Writes to out_path only; files.replace() swaps it in afterwards.
"""
import os

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), u"bin")
_loaded = []


class MergeResult(object):

    def __init__(self):
        self.pages = 0
        self.failed = []          # (path, message) for files that couldn't be read


class PdfLibraryError(Exception):
    pass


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


def _merge_pdfsharp(entries, out_path, bookmarks):
    _load_pdfsharp()
    from PdfSharp.Pdf import PdfDocument
    from PdfSharp.Pdf.IO import PdfReader, PdfDocumentOpenMode
    result = MergeResult()
    out = PdfDocument()
    try:
        for path, title in entries:
            try:
                src = PdfReader.Open(path, PdfDocumentOpenMode.Import)
            except Exception as exc:
                result.failed.append((path, _message(exc)))
                continue
            try:
                first = None
                for i in range(src.PageCount):
                    page = out.AddPage(src.Pages[i])
                    if first is None:
                        first = page
                if first is not None and bookmarks and title:
                    out.Outlines.Add(title, first, False)
                result.pages += src.PageCount
            finally:
                src.Dispose()
        if result.pages:
            out.Save(out_path)
    finally:
        out.Dispose()
    return result


def page_count_pdfsharp(path):
    _load_pdfsharp()
    from PdfSharp.Pdf.IO import PdfReader, PdfDocumentOpenMode
    doc = PdfReader.Open(path, PdfDocumentOpenMode.InformationOnly)
    try:
        return doc.PageCount
    finally:
        doc.Dispose()


# ----- pypdf (CPython) ---------------------------------------------------------

def _merge_pypdf(entries, out_path, bookmarks):
    from pypdf import PdfReader, PdfWriter
    result = MergeResult()
    writer = PdfWriter()
    for path, title in entries:
        try:
            reader = PdfReader(path)
            pages = list(reader.pages)
        except Exception as exc:
            result.failed.append((path, _message(exc)))
            continue
        start = len(writer.pages)
        for page in pages:
            writer.add_page(page)
        if pages and bookmarks and title:
            writer.add_outline_item(title, start)
        result.pages += len(pages)
    if result.pages:
        with open(out_path, "wb") as handle:
            writer.write(handle)
    return result


# ----- public ------------------------------------------------------------------

def merge(entries, out_path, bookmarks=True):
    """Join `entries` [(pdf path, bookmark title)] into out_path."""
    if _ironpython():
        return _merge_pdfsharp(entries, out_path, bookmarks)
    return _merge_pypdf(entries, out_path, bookmarks)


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
