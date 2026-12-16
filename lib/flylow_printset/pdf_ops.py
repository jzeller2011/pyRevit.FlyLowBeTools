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

Consultant sheets (v0.6): a consultant's Revit export names its
destinations after sheet ids in *their* model, which mean nothing in
ours. When a consultant PDF is split, split(retarget=) re-points each
link to a sheet-number destination "Sheet S300" (sheet_dest()), worked
out from the page its old destination lands on. The master gives every
sheet that name too, beside Revit's "ViewDestination<id>".

Links from sheet-number text (v0.8, Links setting "text"): merge(...,
find_links=True) looks for sheet numbers in each page's text (PdfPig in
Revit, pypdf in tests) and adds a link box over each one to that
sheet's "Sheet <number>" destination; see textlinks.py. Words are
cached per file (WordCache) so a rebuild only reads new sheet PDFs.

Writes to out_path only; files.replace() swaps it in afterwards.
"""
import io
import json
import math
import os

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), u"bin")
_loaded = []


SHEET_DEST = u"Sheet {0}"


def sheet_dest(number):
    """The sheet-number destination every master page gets."""
    return SHEET_DEST.format(number) if number else None


def dest_names(dest):
    """A dest entry as a list of names: None, one name, or several."""
    if not dest:
        return []
    if isinstance(dest, (list, tuple)):
        return [d for d in dest if d]
    return [dest]


def renames(named, retarget):
    """Old destination name -> new name, from the source's named
    destinations {name: page index} and retarget {page index: name}."""
    out = {}
    for name, page in (named or {}).items():
        new = (retarget or {}).get(page)
        if new and new != name:
            out[name] = new
    return out


class SplitStats(object):

    def __init__(self):
        self.links = 0            # GoTo links on the pages written
        self.relinked = 0         # re-pointed to sheet-number destinations


class MergeResult(object):

    def __init__(self):
        self.pages = 0
        self.failed = []          # (path, message) for files that couldn't be read
        self.links = 0            # sheet-to-sheet links kept
        self.dests = 0            # named destinations written
        self.text_links = 0       # links added from sheet-number text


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


# ----- words on a page (for links from sheet-number text) -----------------------

class WordCache(object):
    """Sheet-number-like words per PDF file, keyed by path, size and
    modified time, kept as JSON beside the master (_history folder)."""

    def __init__(self, path=None):
        self.path = path
        self.data = {}
        self.used = set()
        if path and os.path.isfile(path):
            try:
                with io.open(path, encoding="utf-8") as handle:
                    self.data = json.load(handle) or {}
            except (IOError, OSError, ValueError):
                self.data = {}

    @staticmethod
    def key(path):
        try:
            st = os.stat(path)
            return u"{0}|{1}|{2}".format(os.path.normcase(
                os.path.abspath(path)), st.st_size, int(st.st_mtime))
        except OSError:
            return None

    def get(self, path, read):
        """Per page [(token, rect)], from the cache or read(path)."""
        from flylow_printset import textlinks
        k = self.key(path)
        if k is not None and k in self.data:
            self.used.add(k)
            return [[(t, tuple(r)) for t, r in page] for page in self.data[k]]
        pages = [textlinks.candidates(words) for words in read(path)]
        if k is not None:
            self.data[k] = [[[t, list(r)] for t, r in page] for page in pages]
            self.used.add(k)
        return pages

    def save(self):
        if not self.path:
            return
        keep = dict((k, v) for k, v in self.data.items() if k in self.used)
        try:
            folder = os.path.dirname(self.path)
            if folder and not os.path.isdir(folder):
                os.makedirs(folder)
            text = json.dumps(keep)
            with io.open(self.path, "w", encoding="utf-8") as handle:
                handle.write(text if not isinstance(text, bytes)
                             else text.decode("utf-8"))
        except (IOError, OSError):
            pass


def _mul(a, b):
    """PDF matrix product a x b, matrices as (a, b, c, d, e, f)."""
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3],
            a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4],
            a[4] * b[1] + a[5] * b[3] + b[5])


def _words_pypdf(path):
    """Per page [(text, x0, y0, x1, y1)] in user space. Box widths are
    estimated (0.6 em a character): pypdf gives where text starts, not
    glyph widths. Tests and dev scripts only."""
    from pypdf import PdfReader
    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        words = []

        def visit(text, cm, tm, font, size, words=words):
            m = _mul(tuple(float(v) for v in tm), tuple(float(v) for v in cm))
            em = math.hypot(m[0], m[1]) * float(size or 1)
            if not em:
                return
            ux, uy = m[0] / math.hypot(m[0], m[1]), m[1] / math.hypot(m[0], m[1])
            pos = 0
            for line in (text or u"").split(u"\n")[:1]:
                for part in line.split(u" "):
                    if part:
                        a = pos * 0.6 * em
                        b = (pos + len(part)) * 0.6 * em
                        xs = [m[4] + ux * a, m[4] + ux * b]
                        ys = [m[5] + uy * a, m[5] + uy * b]
                        # the glyphs rise 0.8 em off the baseline
                        xs += [x - uy * 0.8 * em for x in xs]
                        ys += [y + ux * 0.8 * em for y in ys]
                        words.append((part, min(xs), min(ys), max(xs),
                                      max(ys)))
                    pos += len(part) + 1
        page.extract_text(visitor_text=visit)
        pages.append(words)
    return pages


def _load_pdfpig():
    if "pdfpig" in _loaded:
        return
    import clr
    folder = os.path.join(BIN, u"pdfpig")
    for name in (u"UglyToad.PdfPig.Core", u"UglyToad.PdfPig.Tokens",
                 u"UglyToad.PdfPig.Tokenization", u"UglyToad.PdfPig.Fonts",
                 u"UglyToad.PdfPig"):
        path = os.path.join(folder, name + u".dll")
        if not os.path.isfile(path):
            raise PdfLibraryError(u"{0} is missing.".format(path))
        clr.AddReferenceToFileAndPath(path)
    _loaded.append("pdfpig")


def _words_pdfpig(path):
    """Per page [(text, x0, y0, x1, y1)] in user space, from PdfPig 0.1.16
    (Apache 2.0). PdfPig gives positions with the crop box's lower-left
    corner at 0,0; Revit sheets have negative user-space corners, so the
    corner is added back. GUESS (untested in Revit): if a page's words
    already reach below 0 they're taken as user space as they stand.
    Rotated pages (/Rotate) are skipped."""
    _load_pdfpig()
    from UglyToad.PdfPig import PdfDocument as PigDocument
    doc = PigDocument.Open(path)
    pages = []
    try:
        for page in doc.GetPages():
            words = []
            try:
                rotation = int(page.Rotation.Value)
            except Exception:
                rotation = 0
            if rotation % 360:
                pages.append(words)
                continue
            raw = []
            for w in page.GetWords():
                b = w.BoundingBox
                raw.append((w.Text, b.Left, b.Bottom, b.Right, b.Top))
            dx = dy = 0.0
            try:
                crop = page.CropBox.Bounds
                if raw and min(r[1] for r in raw) >= -1 and \
                        min(r[2] for r in raw) >= -1:
                    dx, dy = crop.Left, crop.Bottom
            except Exception:
                pass
            for t, x0, y0, x1, y1 in raw:
                words.append((t, x0 + dx, y0 + dy, x1 + dx, y1 + dy))
            pages.append(words)
    finally:
        doc.Dispose()
    return pages


def page_words(path):
    """Per page [(text, x0, y0, x1, y1)] in PDF user space."""
    if _ironpython():
        return _words_pdfpig(path)
    return _words_pypdf(path)


def _text_plan(entries):
    """known sheet numbers, and each entry's own number."""
    from flylow_printset import textlinks
    owns = [textlinks.own_number(dest_names(e[4])) for e in entries]
    return set(n for n in owns if n), owns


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


def _merge_pdfsharp(entries, out_path, bookmarks, labels=True,
                    find_links=False, word_cache=None):
    _load_pdfsharp()
    from PdfSharp.Pdf import (PdfArray, PdfDictionary, PdfDocument,
                              PdfInteger, PdfName, PdfString)
    from PdfSharp.Pdf.IO import PdfReader, PdfDocumentOpenMode
    result = MergeResult()
    out = PdfDocument()
    page_texts = []
    dests = []                   # (name, PdfPage)
    plan = layout(entries)
    known, owns = _text_plan(plan) if find_links else (set(), [])
    if known:
        try:
            _load_pdfpig()
        except Exception as exc:          # no links from text, still merge
            result.failed.append((u"PdfPig (finding sheet numbers)",
                                  _message(exc)))
            known = set()
    cache = word_cache or WordCache()
    try:
        parent = None
        for k, (path, title, group, new_group, dest) in enumerate(plan):
            try:
                src = PdfReader.Open(path, PdfDocumentOpenMode.Import)
            except Exception as exc:
                result.failed.append((path, _message(exc)))
                continue
            cands = []
            if find_links and known:
                try:
                    cands = cache.get(path, page_words)
                except Exception as exc:
                    result.failed.append((path, u"sheet numbers couldn't "
                                          u"be read: " + _message(exc)))
            try:
                first = None
                for i in range(src.PageCount):
                    page = out.AddPage(src.Pages[i])
                    result.links += _keep_links(src.Pages[i], page, out)
                    if i < len(cands) and cands[i]:
                        result.text_links += _text_links_pdfsharp(
                            page, out, cands[i], known, owns[k])
                    if first is None:
                        first = page
                if first is not None:
                    for name in dest_names(dest):
                        dests.append((name, first))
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


def _text_links_pdfsharp(page, out, cands, known, own):
    from flylow_printset import textlinks
    from PdfSharp.Pdf import (PdfArray, PdfDictionary, PdfInteger, PdfReal,
                              PdfString)
    annots = page.Elements.GetArray("/Annots")
    taken = []
    if annots is not None:
        for i in range(annots.Elements.Count):
            a = annots.Elements.GetDictionary(i)
            r = a.Elements.GetArray("/Rect") if a is not None else None
            if r is not None and r.Elements.Count == 4:
                v = [r.Elements.GetReal(j) for j in range(4)]
                taken.append((min(v[0], v[2]), min(v[1], v[3]),
                              max(v[0], v[2]), max(v[1], v[3])))
    hits = textlinks.matches(cands, known, own, taken)
    if not hits:
        return 0
    if annots is None:
        annots = PdfArray(out)
        page.Elements.SetValue("/Annots", annots)
    for number, rect in hits:
        link = PdfDictionary(out)
        out.Internals.AddObject(link)
        link.Elements.SetName("/Type", "/Annot")
        link.Elements.SetName("/Subtype", "/Link")
        box = PdfArray(out)
        for v in rect:
            box.Elements.Add(PdfReal(v))
        link.Elements.SetValue("/Rect", box)
        border = PdfArray(out)
        for _ in range(3):
            border.Elements.Add(PdfInteger(0))
        link.Elements.SetValue("/Border", border)
        go = PdfDictionary(out)
        go.Elements.SetName("/S", "/GoTo")
        go.Elements.SetValue("/D", PdfString(sheet_dest(number)))
        link.Elements.SetValue("/A", go)
        annots.Elements.Add(link)
    return len(hits)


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


def _resolve(item):
    """A PDFsharp item, with an indirect reference followed."""
    from PdfSharp.Pdf.Advanced import PdfReference
    return item.Value if isinstance(item, PdfReference) else item


def _objnum(item):
    try:
        return item.ObjectNumber
    except Exception:
        try:
            return item.Reference.ObjectNumber
        except Exception:
            return None


def _page_numbers_pdfsharp(src):
    """Object number of each page -> page index."""
    out = {}
    for i in range(src.PageCount):
        n = _objnum(src.Pages[i])
        if n:
            out[n] = i
    return out


def _target_page_pdfsharp(target, pages):
    """Page index of a destination value: [page /Fit ...] or << /D [...] >>."""
    from PdfSharp.Pdf import PdfArray, PdfDictionary
    target = _resolve(target)
    if isinstance(target, PdfDictionary) and not isinstance(target, PdfArray):
        target = _resolve(target.Elements["/D"]) if \
            target.Elements.ContainsKey("/D") else None
    if isinstance(target, PdfArray) and target.Elements.Count:
        return pages.get(_objnum(target.Elements[0]))
    return None


def _named_dests_pdfsharp(src):
    """{destination name: page index} from the /Names /Dests tree and
    the older catalog /Dests dictionary. GUESS: untested in Revit."""
    from PdfSharp.Pdf import PdfArray, PdfDictionary
    pages = _page_numbers_pdfsharp(src)
    out = {}
    catalog = src.Internals.Catalog

    def walk(node, depth=0):
        node = _resolve(node)
        if not isinstance(node, PdfDictionary) or depth > 32:
            return
        pairs = node.Elements.GetArray("/Names")
        if pairs is not None:
            for k in range(0, pairs.Elements.Count - 1, 2):
                name = _text(_resolve(pairs.Elements[k]))
                page = _target_page_pdfsharp(pairs.Elements[k + 1], pages)
                if name and page is not None:
                    out[name] = page
        kids = node.Elements.GetArray("/Kids")
        if kids is not None:
            for k in range(kids.Elements.Count):
                walk(kids.Elements[k], depth + 1)

    names = catalog.Elements.GetDictionary("/Names")
    if names is not None:
        walk(names.Elements.GetDictionary("/Dests"))
    old = catalog.Elements.GetDictionary("/Dests")
    if old is not None:
        for key in old.Elements.Keys:
            page = _target_page_pdfsharp(old.Elements[key], pages)
            if page is not None:
                out.setdefault(key.lstrip("/"), page)
    return out


def _text(item):
    """Text of a PdfString or PdfName (without its slash)."""
    from PdfSharp.Pdf import PdfName, PdfString
    if isinstance(item, PdfString):
        return item.Value
    if isinstance(item, PdfName):
        return item.Value.lstrip("/")
    return None


def _retarget_pdfsharp(page, rename, retarget, pages, stats):
    """Re-point GoTo links on a written page: named destinations through
    `rename`, explicit page destinations through `retarget`."""
    from PdfSharp.Pdf import PdfArray, PdfString
    annots = page.Elements.GetArray("/Annots")
    if annots is None:
        return
    for i in range(annots.Elements.Count):
        a = annots.Elements.GetDictionary(i)
        if a is None or a.Elements.GetName("/Subtype") != "/Link":
            continue
        action = a.Elements.GetDictionary("/A")
        if action is None or action.Elements.GetName("/S") != "/GoTo":
            continue
        stats.links += 1
        d = _resolve(action.Elements["/D"])
        new = None
        if isinstance(d, PdfArray):
            new = (retarget or {}).get(_target_page_pdfsharp(d, pages))
        else:
            new = rename.get(_text(d))
        if new:
            action.Elements.SetValue("/D", PdfString(new))
            stats.relinked += 1


def _split_pdfsharp(path, wanted, retarget=None, stats=None):
    _load_pdfsharp()
    from PdfSharp.Pdf import PdfDocument
    from PdfSharp.Pdf.IO import PdfReader, PdfDocumentOpenMode
    src = PdfReader.Open(path, PdfDocumentOpenMode.Import)
    written = []
    stats = stats if stats is not None else SplitStats()
    rename, pages = {}, {}
    if retarget:
        try:
            pages = _page_numbers_pdfsharp(src)
            rename = renames(_named_dests_pdfsharp(src), retarget)
        except Exception:
            rename, pages = {}, {}
    try:
        for index, out_path in wanted:
            if index >= src.PageCount:
                continue
            doc = PdfDocument()
            try:
                page = doc.AddPage(src.Pages[index])
                _keep_links(src.Pages[index], page, doc)
                if retarget:
                    _retarget_pdfsharp(page, rename, retarget, pages, stats)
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

def _merge_pypdf(entries, out_path, bookmarks, labels=True,
                 find_links=False, word_cache=None):
    from pypdf import PdfReader, PdfWriter
    result = MergeResult()
    writer = PdfWriter()
    parent = None
    spans = []
    dests = []
    plan = layout(entries)
    known, owns = _text_plan(plan) if find_links else (set(), [])
    cache = word_cache or WordCache()
    for k, (path, title, group, new_group, dest) in enumerate(plan):
        try:
            reader = PdfReader(path)
            pages = list(reader.pages)
        except Exception as exc:
            result.failed.append((path, _message(exc)))
            continue
        cands = cache.get(path, page_words) if find_links and known else []
        start = len(writer.pages)
        for i, page in enumerate(pages):
            added = writer.add_page(page)
            result.links += sum(1 for a in (added.get("/Annots") or [])
                                if a.get_object().get("/Subtype") == "/Link")
            if i < len(cands) and cands[i]:
                result.text_links += _text_links_pypdf(
                    writer, added, cands[i], known, owns[k])
        if pages:
            for name in dest_names(dest):
                dests.append((name, start))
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


def _text_links_pypdf(writer, page, cands, known, own):
    from pypdf.generic import (ArrayObject, DictionaryObject, FloatObject,
                               NameObject, NumberObject, TextStringObject)
    from flylow_printset import textlinks
    annots = page.get("/Annots")
    taken = []
    for a in (annots.get_object() if annots is not None else []):
        r = [float(v) for v in a.get_object().get("/Rect", [])]
        if len(r) == 4:
            taken.append((min(r[0], r[2]), min(r[1], r[3]),
                          max(r[0], r[2]), max(r[1], r[3])))
    hits = textlinks.matches(cands, known, own, taken)
    if not hits:
        return 0
    arr = annots.get_object() if annots is not None else ArrayObject()
    for number, rect in hits:
        link = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"),
            NameObject("/Subtype"): NameObject("/Link"),
            NameObject("/Rect"): ArrayObject([FloatObject(v) for v in rect]),
            NameObject("/Border"): ArrayObject([NumberObject(0)] * 3),
            NameObject("/A"): DictionaryObject({
                NameObject("/S"): NameObject("/GoTo"),
                NameObject("/D"): TextStringObject(sheet_dest(number))})})
        arr.append(writer._add_object(link))
    page[NameObject("/Annots")] = arr
    return len(hits)


def _split_pypdf(path, wanted, retarget=None, stats=None):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, NameObject, TextStringObject
    reader = PdfReader(path)
    written = []
    stats = stats if stats is not None else SplitStats()
    rename, pages = {}, {}
    if retarget:
        for i, p in enumerate(reader.pages):
            if p.indirect_reference is not None:
                pages[p.indirect_reference.idnum] = i
        named = {}
        for name, d in reader.named_destinations.items():
            try:
                named[name] = reader.get_destination_page_number(d)
            except Exception:
                pass
        rename = renames(named, retarget)
    for index, out_path in wanted:
        if index >= len(reader.pages):
            continue
        writer = PdfWriter()
        added = writer.add_page(reader.pages[index])
        if retarget:
            for a in added.get("/Annots") or []:
                obj = a.get_object()
                action = obj.get("/A")
                if obj.get("/Subtype") != "/Link" or action is None:
                    continue
                action = action.get_object()
                if action.get("/S") != "/GoTo":
                    continue
                stats.links += 1
                d = action.get("/D")
                if isinstance(d, ArrayObject):
                    ref = d[0] if len(d) else None
                    new = retarget.get(pages.get(getattr(ref, "idnum", None)))
                else:
                    new = rename.get(u"{0}".format(d).lstrip("/"))
                if new:
                    action[NameObject("/D")] = TextStringObject(new)
                    stats.relinked += 1
        with open(out_path, "wb") as handle:
            writer.write(handle)
        written.append(out_path)
    return written, len(reader.pages)


# ----- public ------------------------------------------------------------------

def merge(entries, out_path, bookmarks=True, labels=True, find_links=False,
          word_cache=None):
    """Join `entries` [(pdf path, title[, group[, dest]])] into out_path.
    find_links: add links from sheet-number text (textlinks.py);
    word_cache: a WordCache, so unchanged files aren't read again."""
    if _ironpython():
        return _merge_pdfsharp(entries, out_path, bookmarks, labels,
                               find_links, word_cache)
    return _merge_pypdf(entries, out_path, bookmarks, labels, find_links,
                        word_cache)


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


def split(path, wanted, retarget=None, stats=None):
    """Write single pages of `path` to files: wanted = [(page index,
    out path)]. Returns (paths written, page count of `path`).
    retarget {page index: destination name}: re-point links that land
    on those pages to that name (consultant sheets); `stats`, a
    SplitStats, counts links and re-pointed links."""
    if _ironpython():
        return _split_pdfsharp(path, wanted, retarget, stats)
    return _split_pypdf(path, wanted, retarget, stats)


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
