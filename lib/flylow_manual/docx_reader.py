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

from flylow_manual import images as IMG, model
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
        flat = flat_sections(doc_xml, styles, numbering,
                             style_numpr(styles_xml), picture)
    return model.tree_from_flat(title, flat)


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

def flat_sections(doc_xml, styles, numbering=None, style_nums=None,
                  picture=None):
    """[(level, title, None, text)] in reading order. Level 0 holds text
    that comes before the first heading. numbering: a Numbering (or None);
    style_nums: {styleId: (numId, ilvl)}; picture(rid, width_px) returns
    a marker line or None."""
    numbering = numbering or Numbering()
    style_nums = style_nums or {}
    picture = picture or (lambda rid, width: None)
    root = ET.fromstring(doc_xml)
    body = root.find(W + "body")
    out = []
    cur = [0, u"", None, []]          # level, title, page, text lines

    def flush():
        if cur[0] or cur[3]:
            out.append((cur[0], cur[1], None, u"\n".join(cur[3]).strip()))

    for block in body if body is not None else []:
        if block.tag == W + "p":
            text = paragraph_text(block)
            label = paragraph_number(block, numbering, style_nums)
            if label and text.strip():
                text = label + u" " + text.lstrip()
            lvl = paragraph_level(block, styles)
            pics = picture_lines(block, picture)
            if lvl and text.strip():
                flush()
                cur[:] = [lvl, text.strip(), None, pics]
                continue
            if text.strip():
                cur[3].append(text)
            cur[3].extend(pics)
        elif block.tag == W + "tbl":
            cur[3].extend(table_lines(block, numbering, style_nums,
                                      picture))
    flush()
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


def paragraph_number(p, numbering, style_nums):
    """The list number Word draws in front of this paragraph, or u"".
    Must be called for every paragraph, in order, so counters advance."""
    ppr = p.find(W + "pPr")
    if ppr is None:
        return u""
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
    if num_id is None:
        return u""
    if ilvl is None:
        ilvl = numbering.pstyle_lvl.get(sid, 0)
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
    parts = []
    for el in _iter(p):
        tag = el.tag
        if tag == W + "t":
            parts.append(el.text or u"")
        elif tag == W + "tab":
            parts.append(u"\t")
        elif tag in (W + "br", W + "cr"):
            parts.append(u"\n")
        elif tag == W + "noBreakHyphen":
            parts.append(u"-")
    return u"".join(parts)


def table_lines(tbl, numbering=None, style_nums=None, picture=None):
    """One line per row, cells separated by ' | ', then any pictures in
    the row. Nested tables are flattened into their cell."""
    numbering = numbering or Numbering()
    style_nums = style_nums or {}
    picture = picture or (lambda rid, width: None)
    lines = []
    for tr in tbl.findall(W + "tr"):
        cells, pics = [], []
        for tc in tr.findall(W + "tc"):
            parts = []
            for p in tc.iter(W + "p"):
                label = paragraph_number(p, numbering, style_nums)
                t = paragraph_text(p).strip()
                if t:
                    parts.append((label + u" " + t) if label else t)
                pics.extend(picture_lines(p, picture))
            cells.append(u" ".join(parts).strip())
        if any(cells):
            lines.append(u" | ".join(cells))
        lines.extend(pics)
    return lines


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
