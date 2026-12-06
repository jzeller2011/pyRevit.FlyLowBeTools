# -*- coding: utf-8 -*-
"""Read a .docx into a section tree. Pure Python 2.7 / 3.x, stdlib only
(zipfile + ElementTree), so it runs in pyRevit's IronPython engine and in
CPython tests.

A .docx is a zip; the text is in word/document.xml and the style
definitions in word/styles.xml. A paragraph is a heading when:
  1. it has its own outline level (w:pPr/w:outlineLvl), or
  2. its style -- or a style that style is based on -- is named
     "heading N" or has an outline level.
That covers Word's built-in Heading 1-9 and most firm templates that
derive their own "Spec Heading" styles from them.

Numbered lists ("1.2.3", "PART 1", "A.") are rebuilt from numbering.xml
(docx_numbering.py) and put in front of the paragraph's text, as Word
shows them. Typed-in numbers are already in the text.

Pictures (w:drawing, and old-style VML w:pict) are saved through an
images.Sink and leave a marker line in the text (see images.py).

GUESS / not handled yet:
  * Old binary .doc files aren't readable this way: save them as .docx.
  * Text boxes, headers/footers, footnotes and comments are skipped.
  * IronPython's ElementTree (pyexpat) is assumed to work; untested there.
"""
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET

from flylow_manual import images as IMG, model, textfmt
from flylow_manual.docx_numbering import Numbering, style_numpr

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
V = "{urn:schemas-microsoft-com:vml}"
PR = "{http://schemas.openxmlformats.org/package/2006/relationships}"
MC_FALLBACK = \
    "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_HEADING_NAME = re.compile(r"^heading\s*([1-9])$", re.I)


def read(path, title=None, sink=None):
    """The .docx at path as a section tree (see model.py). sink: an
    images.Sink to save pictures through, or None to skip them."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())

        def part(name):
            return z.read(name) if name in names else None

        doc_xml = z.read("word/document.xml")
        styles_xml = part("word/styles.xml")
        core_xml = part("docProps/core.xml")
        numbering = Numbering(part("word/numbering.xml"))
        rels = relationships(part("word/_rels/document.xml.rels"))

        def picture(rid, width):
            target = rels.get(rid)
            if not sink or not target:
                return None
            name = posixpath.normpath(posixpath.join("word", target))
            if name not in names:
                return None
            return sink.save(name, z.read(name), width)

        styles = style_levels(styles_xml) if styles_xml else {}
        title = title or _core_title(core_xml) or _file_title(path)
        flat, meta = flat_and_meta(doc_xml, styles, numbering,
                                   style_numpr(styles_xml), picture,
                                   style_indents(styles_xml))
    tree = model.tree_from_flat(title, flat)
    if meta:
        tree["m"] = meta
    return tree


def relationships(rels_xml):
    """{rId: target} for internal parts (pictures are "media/image1.png");
    linked (external) pictures are skipped."""
    if not rels_xml:
        return {}
    out = {}
    for rel in ET.fromstring(rels_xml).iter(PR + "Relationship"):
        if rel.get("TargetMode") == "External":
            continue
        out[rel.get("Id")] = rel.get("Target")
    return out


# ----- styles ----------------------------------------------------------------

def style_levels(styles_xml):
    """{styleId: heading level 1-9} for every paragraph style that is a
    heading, directly or through w:basedOn."""
    root = ET.fromstring(styles_xml)
    own, based_on = {}, {}
    for st in root.iter(W + "style"):
        if st.get(W + "type") not in (None, "paragraph"):
            continue
        sid = st.get(W + "styleId")
        if not sid:
            continue
        name_el = st.find(W + "name")
        name = name_el.get(W + "val") if name_el is not None else u""
        lvl = None
        m = _HEADING_NAME.match((name or u"").strip())
        if m:
            lvl = int(m.group(1))
        else:
            ol = st.find(W + "pPr/" + W + "outlineLvl")
            if ol is not None:
                lvl = _outline(ol)
        own[sid] = lvl
        b = st.find(W + "basedOn")
        if b is not None:
            based_on[sid] = b.get(W + "val")
    levels = {}
    for sid in own:
        seen, cur = set(), sid
        while cur and cur not in seen:
            seen.add(cur)
            if own.get(cur):
                levels[sid] = own[cur]
                break
            cur = based_on.get(cur)
    return levels


def _outline(el):
    """w:outlineLvl is 0-based; 9 means body text."""
    try:
        v = int(el.get(W + "val"))
    except (TypeError, ValueError):
        return None
    return v + 1 if 0 <= v < 9 else None


# ----- body ------------------------------------------------------------------

# ----- body ------------------------------------------------------------------
#
# Firm manuals are often laid out in tables: a header block of
# "label: | value" rows at the top (procedure for, approved by, date...)
# and sometimes the whole body in one big table cell. So tables are read
# three ways:
#   * header table: the first thing in the document, with label rows
#     ("date:" | "08.17.2026"); those rows become the document's info card
#     (tree["m"]), any other rows are read as body text;
#   * layout rows: a cell holding several paragraphs or a heading is read
#     paragraph by paragraph, like body text;
#   * data rows: everything else becomes one "a | b | c" line.
#
# Headings: Word heading styles when the document uses them. When it uses
# none, typed headings are recognised instead: a short, all-bold paragraph
# that starts with a number (".01  GENERAL", "1.2 Submittals", "PART 1")
# or is in capitals ("GENERAL REQUIREMENTS"). GUESS: tune with Jim.
#
# Layout inside text (textfmt.py): one line per paragraph, an indent step
# per ~0.25" of Word indent (measured from the least-indented paragraph in
# the same cell or body), tabs kept, empty paragraphs kept as one gap.

_WRAPPERS = (W + "sdt", W + "customXml")
_SKIP = (W + "pPr", W + "rPr", MC_FALLBACK, W + "sdtPr", W + "rubyPr")
_NUMBERED = re.compile(r"^(?:(PART|SECTION|ARTICLE)\s+(\d+)|(\.?\d+(?:\.\d+)*)\.?)"
                       r"\s+\S", re.I)
_LETTERS = re.compile(u"[^\\W\\d_]", re.U)
_SPACES = re.compile(u" {3,}")
_SYMBOLS = {u"F0FE": u"☒", u"F078": u"☒", u"F0A8": u"☐",
            u"F06F": u"☐", u"F0FC": u"✓", u"F0B7": u"•",
            u"F0A7": u"▪"}
HEADING_MAX = 90              # longest typed heading, characters
LABEL_MAX = 40                # longest header-block label


def flat_sections(doc_xml, styles, numbering=None, style_nums=None,
                  picture=None, style_ind=None):
    """[(level, title, None, text)] in reading order. Level 0 holds text
    before the first heading. See flat_and_meta for the info card."""
    return flat_and_meta(doc_xml, styles, numbering, style_nums,
                         picture, style_ind)[0]


def flat_and_meta(doc_xml, styles, numbering=None, style_nums=None,
                  picture=None, style_ind=None):
    """(flat sections as in flat_sections, [[label, value], ...] from the
    header block). numbering: a Numbering (or None); style_nums:
    {styleId: (numId, ilvl)}; picture(rid, width_px) returns a marker
    line or None."""
    root = ET.fromstring(doc_xml)
    body = root.find(W + "body")
    reader = _Body(styles, numbering or Numbering(), style_nums or {},
                   picture or (lambda rid, width: None), style_ind)
    reader.typed = not any(paragraph_level(p, styles)
                           for p in root.iter(W + "p"))
    return reader.read(body if body is not None else root)


class _Para(object):
    __slots__ = ("text", "level", "label", "bold", "pos", "pics")


class _Body(object):

    def __init__(self, styles, numbering, style_nums, picture,
                 style_ind=None):
        self.styles = styles
        self.style_ind = style_ind or {}
        self.numbering = numbering
        self.style_nums = style_nums
        self.picture = picture
        self.typed = False
        self.out = []
        self.meta = []
        self.cur = [0, u"", []]          # level, title, lines

    # -- output --

    def read(self, body):
        items = list(blocks(body))
        first = next((i for i, b in enumerate(items)
                      if not (b.tag == W + "p" and
                              not paragraph_text(b).strip())), None)
        if first is not None and items[first].tag == W + "tbl":
            rest = self._header_table(items[first])
            if rest is not None:
                items = items[:first] + rest + items[first + 1:]
        self._container(items)
        self._flush()
        return self.out, self.meta

    def _flush(self):
        level, title, lines = self.cur
        text = u"\n".join(textfmt.tidy(lines))
        if level or text:
            self.out.append((level, title, None, text))

    def _heading(self, level, title):
        self._flush()
        self.cur = [level, title, []]

    # -- containers (the body, or one table cell) --

    def _container(self, items):
        """Read paragraphs and tables in order. Indents are measured from
        the least-indented paragraph of this container."""
        paras = [(b, self._para(b)) if b.tag == W + "p" else (b, None)
                 for b in items]
        found = [p.pos for _, p in paras
                 if p is not None and p.pos is not None and p.text.strip()]
        base = min(found) if found else 0
        for block, para in paras:
            if para is None:
                self._table(block)
            else:
                self._emit(para, base)

    def _emit(self, para, base):
        text = para.text
        heading = para.level or self._typed_level(para)
        if heading and text.strip():
            title = u" ".join((para.label + u" " + text).split()) \
                if para.label else u" ".join(text.split())
            self._heading(heading, title)
            self.cur[2].extend(para.pics)
            return
        indent = 0
        if para.pos is not None:
            indent = int(max(0, para.pos - base) / float(
                textfmt.INDENT_TWIPS) + 0.5)
        if not text.strip():
            self.cur[2].append(u"")
        else:
            parts = text.split(u"\n")
            if para.label:
                parts[0] = para.label + u"\t" + parts[0].lstrip(u"\t ")
            for part in parts:
                if part.strip():
                    self.cur[2].append(textfmt.line(part.rstrip(), indent))
        self.cur[2].extend(para.pics)

    def _typed_level(self, para):
        if not self.typed or not para.bold:
            return None
        text = u" ".join(((para.label + u" ") if para.label else u"")
                         .split() + para.text.split())
        if not text or len(text) > HEADING_MAX or u"\n" in para.text:
            return None
        m = _NUMBERED.match(text)
        if m:
            if m.group(1):
                return 1
            return len([x for x in m.group(3).split(u".") if x])
        letters = _LETTERS.findall(text)
        if len(letters) >= 3 and text.upper() == text and \
                not text.endswith(u":"):
            return 1
        return None

    # -- paragraphs --

    def _para(self, p):
        para = _Para()
        para.text, para.bold = run_text(p)
        para.level = paragraph_level(p, self.styles)
        num_id, ilvl, sid = paragraph_numpr(p, self.numbering,
                                            self.style_nums)
        para.label = self.numbering.label(num_id, ilvl) \
            if num_id is not None else u""
        inherited = dict(self.style_ind.get(sid, {}))
        if num_id is not None:
            inherited.update(self.numbering.indent(num_id, ilvl))
        para.pos = first_line_pos(p, inherited)
        para.pics = picture_lines(p, self.picture)
        return para

    # -- tables --

    def _table(self, tbl):
        for tr in tbl.findall(W + "tr"):
            cells = [list(blocks(tc)) for tc in tr.findall(W + "tc")]
            if any(self._is_layout(c) for c in cells):
                for c in cells:
                    self._container(c)
                continue
            texts, pics = [], []
            for c in cells:
                parts = []
                for b in _all_paragraphs(c):
                    para = self._para(b)
                    t = u" ".join(para.text.split())
                    if t:
                        parts.append((para.label + u" " + t)
                                     if para.label else t)
                    pics.extend(para.pics)
                texts.append(u" ".join(parts))
            if any(texts):
                self.cur[2].append(u" | ".join(texts))
            self.cur[2].extend(pics)

    def _is_layout(self, cell):
        """A cell that holds a document rather than a value."""
        full = [b for b in cell if b.tag == W + "p"
                and paragraph_text(b).strip()]
        if len(full) > 2 or any(b.tag == W + "tbl" for b in cell):
            return True
        return any(paragraph_level(b, self.styles) for b in full)

    def _header_table(self, tbl):
        """Fill self.meta from the label rows of a header table and return
        the blocks of its other rows (to read as body), or None when this
        isn't a header table."""
        rows = tbl.findall(W + "tr")
        labelled, other = [], []
        for tr in rows:
            cells = tr.findall(W + "tc")
            pair = _label_row(cells) if len(cells) >= 2 else None
            if pair:
                labelled.extend(pair)
            else:
                other.extend(cells)
        if len(labelled) < 2:
            return None
        self.meta = [[k, v] for k, v in labelled]
        rest = []
        for tc in other:
            rest.extend(blocks(tc))
        return rest


def _label_row(cells):
    """[(label, value)] for a "label: | value" row, else None. A label
    cell with two labels ("description:", "goals:") pairs them with the
    value cell's paragraphs in order."""
    labels = [u" ".join(paragraph_text(p).split())
              for p in _all_paragraphs(list(blocks(cells[0])))]
    labels = [t for t in labels if t]
    if not labels or not all(t.endswith(u":") and len(t) <= LABEL_MAX
                             for t in labels):
        return None
    values = []
    for tc in cells[1:]:
        for p in _all_paragraphs(list(blocks(tc))):
            t = _SPACES.sub(u"   ", u" ".join(
                run_text(p)[0].replace(u"\t", u" ").split(u" ")).strip())
            if t.strip():
                values.append(t.strip())
    labels = [t.rstrip(u":").strip() for t in labels]
    if len(labels) == len(values):
        return list(zip(labels, values))
    if len(labels) == 1:
        return [(labels[0], u"\n".join(values))]
    out = [(lab, values[i] if i < len(values) else u"")
           for i, lab in enumerate(labels)]
    if len(values) > len(labels):
        out[-1] = (out[-1][0], u"\n".join(values[len(labels) - 1:]))
    return out


def blocks(container):
    """Paragraphs and tables directly in container, looking through
    content controls (w:sdt) and custom XML wrappers."""
    for el in container:
        if el.tag in (W + "p", W + "tbl"):
            yield el
        elif el.tag == W + "sdt":
            content = el.find(W + "sdtContent")
            if content is not None:
                for sub in blocks(content):
                    yield sub
        elif el.tag == W + "customXml":
            for sub in blocks(el):
                yield sub


def _all_paragraphs(items):
    for b in items:
        if b.tag == W + "p":
            yield b
        else:
            for p in b.iter(W + "p"):
                yield p


def ind_attrs(ind):
    """{"left": twips, ...} from a w:ind element (None: {})."""
    out = {}
    if ind is None:
        return out
    for name, key in (("left", "left"), ("start", "left"),
                      ("hanging", "hanging"), ("firstLine", "firstLine")):
        v = ind.get(W + name)
        if v is not None:
            try:
                out[key] = int(v)
            except ValueError:
                pass
    return out


def first_line_pos(p, inherited=None):
    """Where the paragraph's first line starts, in twips from the cell or
    page margin (left - hanging + firstLine), or None when neither the
    paragraph nor its list or style sets an indent. inherited: the indent
    from the style and list ({"left": ..}), which the paragraph's own
    w:ind overrides attribute by attribute, as Word does."""
    own = ind_attrs(p.find(W + "pPr/" + W + "ind"))
    merged = dict(inherited or {})
    if "hanging" in own:
        merged.pop("firstLine", None)
    if "firstLine" in own:
        merged.pop("hanging", None)
    merged.update(own)
    if not merged:
        return None
    return merged.get("left", 0) - merged.get("hanging", 0) + \
        merged.get("firstLine", 0)


def style_indents(styles_xml):
    """{styleId: indent attrs} for paragraph styles, basedOn included."""
    if not styles_xml:
        return {}
    root = ET.fromstring(styles_xml)
    own, based = {}, {}
    for st in root.iter(W + "style"):
        sid = st.get(W + "styleId")
        if not sid:
            continue
        own[sid] = ind_attrs(st.find(W + "pPr/" + W + "ind"))
        b = st.find(W + "basedOn")
        if b is not None:
            based[sid] = b.get(W + "val")
    out = {}
    for sid in own:
        chain, cur, seen = [], sid, set()
        while cur and cur not in seen and cur in own:
            seen.add(cur)
            chain.append(own[cur])
            cur = based.get(cur)
        merged = {}
        for attrs in reversed(chain):
            merged.update(attrs)
        out[sid] = merged
    return out


def paragraph_level(p, styles):
    ppr = p.find(W + "pPr")
    if ppr is None:
        return None
    ol = ppr.find(W + "outlineLvl")
    if ol is not None:
        return _outline(ol)
    ps = ppr.find(W + "pStyle")
    if ps is not None:
        return styles.get(ps.get(W + "val"))
    return None


def paragraph_numpr(p, numbering, style_nums):
    """(numId, ilvl, styleId) of the list this paragraph is in (from the
    paragraph, else its style), numId None when it isn't in one."""
    ppr = p.find(W + "pPr")
    if ppr is None:
        return None, None, None
    ps = ppr.find(W + "pStyle")
    sid = ps.get(W + "val") if ps is not None else None
    num_id, ilvl = style_nums.get(sid, (None, None))
    np_ = ppr.find(W + "numPr")
    if np_ is not None:
        n = np_.find(W + "numId")
        i = np_.find(W + "ilvl")
        if n is not None:
            num_id = n.get(W + "val")
        if i is not None:
            try:
                ilvl = int(i.get(W + "val"))
            except (TypeError, ValueError):
                pass
    if num_id is not None and ilvl is None:
        ilvl = numbering.pstyle_lvl.get(sid, 0)
    return num_id, ilvl, sid


def paragraph_number(p, numbering, style_nums):
    """The list number Word draws in front of this paragraph, or u"".
    Must be called for every paragraph, in order, so counters advance."""
    num_id, ilvl, _ = paragraph_numpr(p, numbering, style_nums)
    if num_id is None:
        return u""
    return numbering.label(num_id, ilvl)


def picture_lines(p, picture):
    """Marker lines for the pictures in paragraph p, in order."""
    out = []
    for el in _iter(p):
        if el.tag == W + "drawing":
            blip = el.find(".//" + A + "blip")
            if blip is None:
                continue
            ext = el.find(".//" + WP + "extent")
            width = None
            if ext is not None:
                try:
                    width = int(ext.get("cx")) // IMG.EMU_PER_PX
                except (TypeError, ValueError):
                    pass
            m = picture(blip.get(R + "embed"), width)
        elif el.tag == V + "imagedata":
            m = picture(el.get(R + "id"), None)
        else:
            continue
        if m:
            out.append(m)
    return out


def _iter(el):
    """el.iter() that skips mc:Fallback copies: Word saves shapes and
    pictures twice (new and old format) and only one should count."""
    yield el
    for child in el:
        if child.tag == MC_FALLBACK:
            continue
        for sub in _iter(child):
            yield sub


def paragraph_text(p):
    return run_text(p)[0]


def run_text(p):
    """(text, all_bold) of a paragraph: the text of its runs, with tabs,
    line breaks and Word's symbol characters, and whether every run with
    text is bold. Paragraph and run properties are skipped (their w:tab
    elements are tab-stop settings, not tabs), and so are deleted text,
    text boxes and the mc:Fallback copies of shapes."""
    parts = []
    state = {"bold": True, "any": False}

    def run(r):
        rpr = r.find(W + "rPr")
        bold = _is_bold(rpr)
        for el in r:
            tag = el.tag
            if tag == W + "t":
                t = el.text or u""
                parts.append(t)
                if t.strip():
                    state["any"] = True
                    if not bold:
                        state["bold"] = False
            elif tag in (W + "tab", W + "ptab"):
                parts.append(u"\t")
            elif tag == W + "br":
                if el.get(W + "type") in (None, "textWrapping"):
                    parts.append(u"\n")
            elif tag == W + "cr":
                parts.append(u"\n")
            elif tag == W + "noBreakHyphen":
                parts.append(u"-")
            elif tag == W + "sym":
                parts.append(_SYMBOLS.get((el.get(W + "char") or u"")
                                          .upper(), u""))

    def walk(el):
        for child in el:
            tag = child.tag
            if tag in _SKIP or tag in (W + "del", W + "moveFrom"):
                continue
            if tag == W + "r":
                run(child)
            else:
                walk(child)

    walk(p)
    return u"".join(parts), state["any"] and state["bold"]


def _is_bold(rpr):
    if rpr is None:
        return False
    b = rpr.find(W + "b")
    return b is not None and b.get(W + "val") not in ("0", "false", "off")


# ----- titles ----------------------------------------------------------------

def _core_title(core_xml):
    if not core_xml:
        return None
    try:
        root = ET.fromstring(core_xml)
    except ET.ParseError:
        return None
    el = root.find("{http://purl.org/dc/elements/1.1/}title")
    t = (el.text or u"").strip() if el is not None else u""
    return t or None


def _file_title(path):
    import os
    return os.path.splitext(os.path.basename(path))[0]
