# -*- coding: utf-8 -*-
"""How a section's text keeps its layout. Pure Python 2.7 / 3.x.

A section's text ("x" in model.py) stays one plain string, one line per
Word paragraph, so it's simple to store and search. Three things ride
along in it:

* Indent: a line starts with INDENT characters, one per step
  (~0.25" in Word), e.g. a sub-item under "A100  Building Plans".
* Columns: a tab after a short lead ("A100\\tBuilding Plans",
  "A.\\tAll sheets...") is kept; the reader lines the text up after it.
* Gaps: an empty line where the document had an empty paragraph
  (several in a row become one).
Picture markers (images.py) are lines too.

plain() strips all of it for search, snippets and Copy.
"""
import re

from flylow_manual import images as IMG

INDENT = u" "            # em quad: invisible, never typed in Word
INDENT_TWIPS = 360            # one step = 0.25"
MAX_INDENT = 6
LEAD_MAX = 14                 # longest text before a tab that's a "lead"


def line(text, indent=0):
    return INDENT * max(0, min(int(indent), MAX_INDENT)) + text


def split(line_text):
    """(indent, lead or None, rest) of one stored line. lead is the text
    before the first tab when it's short ("A100", "A.", "1."), or u""
    when the line starts with a tab (text that continues the column of
    the line above: "\tThe beginning of these sheets...")."""
    n = len(line_text) - len(line_text.lstrip(INDENT))
    body = line_text[n:]
    if u"\t" in body:
        head, _, rest = body.partition(u"\t")
        if len(head.strip()) <= LEAD_MAX and (head.strip() or
                                              not head):
            return n, head.strip(), rest.lstrip(u"\t ")
    return n, None, body


def plain(text):
    """Text for search, snippets and Copy: no markers, indents as
    nothing, tabs as spaces."""
    text = IMG.strip(text or u"")
    text = text.replace(INDENT, u"").replace(u"\t", u" ")
    return re.sub(u"\n{2,}", u"\n", text).strip()


def for_copy(text):
    """Text for the clipboard: indents as 4 spaces, tabs kept."""
    out = []
    for ln in IMG.strip(text or u"").split(u"\n"):
        n = len(ln) - len(ln.lstrip(INDENT))
        out.append(u"    " * n + ln[n:])
    return u"\n".join(out).strip()


def tidy(lines):
    """Drop leading/trailing gaps and merge runs of gaps."""
    out = []
    for ln in lines:
        if not ln.strip(INDENT + u" \t"):
            if out and out[-1] != u"":
                out.append(u"")
            continue
        out.append(ln)
    while out and out[-1] == u"":
        out.pop()
    return out
