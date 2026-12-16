# -*- coding: utf-8 -*-
"""Sheet links from sheet-number text (Links setting "text", v0.8).
Pure Python: the words and their boxes come from pdf_ops.page_words().

Revit only writes a callout link when its target sheet is in the same
export, but it always writes the callout's *text*: Jim's single-sheet
A101 sample carries A201..A204 as searchable words, with no links. So
instead of exporting extra sheets, every word on a page that is exactly
a sheet number in the master gets a link box to that sheet's page
("Sheet <number>" destination, which the master writes for every page).

    cands = candidates(words)                 # [(token, (x0, y0, x1, y1))]
    hits = matches(cands, known, own, taken)  # [(number, padded rect)]

Rules:
- A whole word, after trimming punctuation (".", ",", ":", ";", ")",
  "(", quotes), equals a sheet number in the master. "A201/A202" and
  "A201,A202" split into two hits, each with its share of the box.
- Not the page's own number (its title block), and not where a link
  already is (Revit's own, from a combined export).
- Case and spacing must match the sheet number; "a201" is not A201.
"""
import re

TRIM = u".,:;()[]{}\"'‘’“”"
SPLIT = re.compile(u"[/,;&+]")
LOOKS = re.compile(u"^[A-Za-z]{1,4}[-. ]?[0-9][A-Za-z0-9.\\-]*$")
PAD = 0.35          # of the text height, added round the box


def _parts(text):
    """(token, start, end) character spans of a word, split at / , ; & +"""
    out, start = [], 0
    for m in list(SPLIT.finditer(text)) + [None]:
        end = m.start() if m else len(text)
        raw = text[start:end]
        lead = len(raw) - len(raw.lstrip(TRIM))
        tok = raw.strip(TRIM)
        if tok:
            s = start + lead
            out.append((tok, s, s + len(tok)))
        start = m.end() if m else end
    return out


def candidates(words):
    """Words that could be sheet numbers, with their own boxes:
    [(token, (x0, y0, x1, y1))]. words: [(text, x0, y0, x1, y1)]."""
    out = []
    for w in words:
        text, box = w[0] or u"", [float(v) for v in w[1:5]]
        x0, y0, x1, y1 = min(box[0], box[2]), min(box[1], box[3]), \
            max(box[0], box[2]), max(box[1], box[3])
        n = float(len(text)) or 1.0
        upright = (y1 - y0) > (x1 - x0) * 1.2 and len(text) > 2
        for tok, s, e in _parts(text):
            if not LOOKS.match(tok):
                continue
            if upright:          # text running up the page
                rect = (x0, y0 + (y1 - y0) * s / n, x1,
                        y0 + (y1 - y0) * e / n)
            else:
                rect = (x0 + (x1 - x0) * s / n, y0,
                        x0 + (x1 - x0) * e / n, y1)
            out.append((tok, rect))
    return out


def pad(rect):
    x0, y0, x1, y1 = rect
    size = min(x1 - x0, y1 - y0) * PAD
    return (x0 - size, y0 - size, x1 + size, y1 + size)


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def matches(cands, known, own=None, taken=()):
    """[(number, rect)] to link: tokens that are sheet numbers in
    `known`, not `own`, not overlapping a rect in `taken`."""
    out = []
    taken = list(taken)
    for tok, rect in cands:
        if tok not in known or tok == own:
            continue
        box = pad(rect)
        if any(overlaps(box, t) for t in taken):
            continue
        out.append((tok, box))
        taken.append(box)
    return out


def own_number(dests):
    """The page's sheet number from its destination names."""
    from flylow_printset.pdf_ops import SHEET_DEST
    head = SHEET_DEST.split(u"{0}")[0]
    for d in dests or ():
        if d and d.startswith(head):
            return d[len(head):]
    return None
