# -*- coding: utf-8 -*-
"""Word list numbering ("1.2.3", "PART 1", "A.") rebuilt from
word/numbering.xml. Pure Python 2.7 / 3.x.

Word doesn't store a numbered paragraph's number in its text; it stores
which list and level the paragraph is in (w:numPr, on the paragraph or on
its style) and works the number out when it draws the page. A multilevel
list set up through Word's "Define New Multilevel List" works this way,
so this module counts paragraphs the same way to get the label back.

Handled: decimal, decimalZero, upper/lowerLetter, upper/lowerRoman,
ordinal-ish fallbacks, bullets (dropped), "none", level text like
"%1.%2" or "PART %1", start values, restarting deeper levels, startOverride
on a w:num, w:isLgl.
GUESS / not handled: w:lvlRestart, numbering linked through
w:numStyleLink / w:styleLink, list counters shared
across w:num ids that point to one abstractNum (each num counts on its
own here), legal-style numbering inside tables.
"""
import re
import xml.etree.ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_PCT = re.compile(r"%([1-9])")


def _val(el, name="val"):
    return el.get(W + name) if el is not None else None


def _int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


class Numbering(object):
    """Load once per document, then call label(num_id, ilvl) for every
    numbered paragraph in reading order."""

    def __init__(self, numbering_xml=None):
        self.abstract = {}      # abstractNumId -> {ilvl: level dict}
        self.nums = {}          # numId -> (abstractNumId, {ilvl: start})
        self.pstyle_lvl = {}    # styleId -> ilvl, from a level's w:pStyle
        self.counters = {}      # numId -> [count per level]
        if numbering_xml:
            self._load(ET.fromstring(numbering_xml))

    def _load(self, root):
        for an in root.findall(W + "abstractNum"):
            aid = _val(an, "abstractNumId")
            levels = {}
            for lvl in an.findall(W + "lvl"):
                il = _int(_val(lvl, "ilvl"), 0)
                levels[il] = {
                    "start": _int(_val(lvl.find(W + "start")), 1),
                    "fmt": _val(lvl.find(W + "numFmt")) or "decimal",
                    "text": _val(lvl.find(W + "lvlText")),
                    "legal": lvl.find(W + "isLgl") is not None,
                }
                levels[il]["ind"] = _ind(lvl.find(W + "pPr/" + W + "ind"))
                ps = lvl.find(W + "pStyle")
                if ps is not None:
                    self.pstyle_lvl[_val(ps)] = il
            self.abstract[aid] = levels
        for num in root.findall(W + "num"):
            nid = _val(num, "numId")
            aid = _val(num.find(W + "abstractNumId"))
            overrides = {}
            for ov in num.findall(W + "lvlOverride"):
                so = ov.find(W + "startOverride")
                if so is not None:
                    overrides[_int(_val(ov, "ilvl"), 0)] = _int(_val(so), 1)
            self.nums[nid] = (aid, overrides)

    def _levels(self, num_id):
        aid, _ = self.nums.get(num_id, (None, {}))
        return self.abstract.get(aid, {})

    def indent(self, num_id, ilvl):
        """The list level's own indent ({"left": twips, ...}) or {}."""
        return dict(self._levels(num_id).get(ilvl, {}).get("ind") or {})

    def label(self, num_id, ilvl):
        """The number Word would draw for the next paragraph in this list
        at this level, e.g. u"1.2.3" or u"PART 2". u"" for bullets, "none"
        and unknown lists."""
        if num_id in (None, "0"):
            return u""
        levels = self._levels(num_id)
        if ilvl not in levels:
            return u""
        _, overrides = self.nums.get(num_id, (None, {}))
        counts = self.counters.setdefault(num_id, [None] * 9)
        for i in range(ilvl):                 # untouched parents start at start
            if counts[i] is None and i in levels:
                counts[i] = overrides.get(i, levels[i]["start"])
        if counts[ilvl] is None:
            counts[ilvl] = overrides.get(ilvl, levels[ilvl]["start"])
        else:
            counts[ilvl] += 1
        for i in range(ilvl + 1, 9):          # deeper levels restart
            counts[i] = None
        lvl = levels[ilvl]
        if lvl["fmt"] in ("bullet", "none") or lvl["text"] is None:
            return u""

        def sub(m):
            i = int(m.group(1)) - 1
            if i not in levels:
                return u""
            fmt = "decimal" if lvl["legal"] else levels[i]["fmt"]
            return fmt_number(counts[i] if counts[i] is not None
                              else levels[i]["start"], fmt)
        return _PCT.sub(sub, lvl["text"]).strip()


def _ind(el):
    out = {}
    if el is None:
        return out
    for name, key in (("left", "left"), ("start", "left"),
                      ("hanging", "hanging"), ("firstLine", "firstLine")):
        v = _int(el.get(W + name))
        if v is not None:
            out[key] = v
    return out


def fmt_number(n, fmt):
    if fmt == "decimalZero":
        return u"{0:02d}".format(n)
    if fmt == "upperLetter":
        return _letters(n).upper()
    if fmt == "lowerLetter":
        return _letters(n)
    if fmt == "upperRoman":
        return _roman(n).upper()
    if fmt == "lowerRoman":
        return _roman(n)
    if fmt in ("none", "bullet"):
        return u""
    return u"{0}".format(n)         # decimal and anything unknown


def _letters(n):
    # Word repeats the letter: 27 -> aa, 28 -> bb
    if n < 1:
        return u""
    return u"abcdefghijklmnopqrstuvwxyz"[(n - 1) % 26] * ((n - 1) // 26 + 1)


def _roman(n):
    out = u""
    for v, s in ((1000, u"m"), (900, u"cm"), (500, u"d"), (400, u"cd"),
                 (100, u"c"), (90, u"xc"), (50, u"l"), (40, u"xl"),
                 (10, u"x"), (9, u"ix"), (5, u"v"), (4, u"iv"), (1, u"i")):
        while n >= v:
            out += s
            n -= v
    return out


def style_numpr(styles_xml):
    """{styleId: (numId, ilvl)} for paragraph styles carrying numbering
    (heading styles linked to a multilevel list do), following basedOn."""
    if not styles_xml:
        return {}
    root = ET.fromstring(styles_xml)
    own, based = {}, {}
    for st in root.iter(W + "style"):
        sid = st.get(W + "styleId")
        if not sid:
            continue
        np_ = st.find(W + "pPr/" + W + "numPr")
        if np_ is not None:
            nid = _val(np_.find(W + "numId"))
            il = _int(_val(np_.find(W + "ilvl")), None)
            own[sid] = (nid, il)
        b = st.find(W + "basedOn")
        if b is not None:
            based[sid] = _val(b)
    out = {}
    for sid in set(own) | set(based):
        seen, cur, nid, il = set(), sid, None, None
        while cur and cur not in seen:
            seen.add(cur)
            if cur in own:
                n2, i2 = own[cur]
                nid = nid if nid is not None else n2
                il = il if il is not None else i2
                if nid is not None and il is not None:
                    break
            cur = based.get(cur)
        if nid is not None:
            out[sid] = (nid, il)
    return out
