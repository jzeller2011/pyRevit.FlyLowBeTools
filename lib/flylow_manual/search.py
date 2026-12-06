# -*- coding: utf-8 -*-
"""Search the manual. Pure Python 2.7 / 3.x.

Plain scan over every section, no search engine: a manual of a few
thousand pages is a few MB of text, which a scan handles in well under a
second (GUESS for IronPython speed; an inverted index is the next step
if it feels slow).

Query rules (to try with Jim):
  * words are ANDed, case-insensitive:  fire rated wall
  * "quoted phrases" must appear as typed
  * a section matches when every term is in its title or its own text
Ranking: hits in the title count far more than hits in the body, and
shallower headings win ties.
"""
import re

from flylow_manual import model, textfmt

_TERMS = re.compile(r'"([^"]+)"|(\S+)')
TITLE_WEIGHT = 20
SNIPPET = 80          # characters either side of the first hit


def terms(query):
    out = []
    for phrase, word in _TERMS.findall(query or u""):
        t = (phrase or word).strip().lower()
        if t:
            out.append(t)
    return out


def entries(index):
    """Flatten the index once into rows to scan:
    (doc_no, path_titles, node, lower_title, lower_text)."""
    rows = []
    for n, doc in enumerate(index.get("docs", [])):
        for path, node in model.walk(doc["tree"]):
            text = textfmt.plain(node.get("x"))
            if node.get("m"):            # the document's info card
                text = u"\n".join(u"{0}: {1}".format(k, v)
                                   for k, v in node["m"]) + u"\n" + text
            rows.append((n, path, node, node["t"].lower(), text.lower()))
    return rows


def search(rows, query, limit=200):
    """[(score, doc_no, path, node, snippet)] best first."""
    ts = terms(query)
    if not ts:
        return []
    hits = []
    for doc_no, path, node, title, text in rows:
        score = 0
        for t in ts:
            in_title = title.count(t)
            in_text = text.count(t)
            if not in_title and not in_text:
                score = 0
                break
            score += in_title * TITLE_WEIGHT + min(in_text, 10)
        if score:
            score -= node["l"] * 0.1
            hits.append((score, doc_no, path, node, snippet(text_of(node),
                                                            ts)))
    hits.sort(key=lambda h: (-h[0], h[1]))
    return hits[:limit]


def text_of(node):
    text = textfmt.plain(node.get("x"))
    if node.get("m"):
        text = u"  \u00b7  ".join(u"{0}: {1}".format(k, v)
                                   for k, v in node["m"]) + u"\n" + text
    return text


def snippet(text, ts):
    low = text.lower()
    first = min([i for i in (low.find(t) for t in ts) if i >= 0] or [0])
    a = max(0, first - SNIPPET)
    b = min(len(text), first + SNIPPET)
    s = u" ".join(text[a:b].split())
    return (u"…" if a > 0 else u"") + s + \
        (u"…" if b < len(text) else u"")


def spans(text, ts):
    """[(start, end)] of every term in text, merged, for highlighting."""
    low = text.lower()
    found = []
    for t in ts:
        i = low.find(t)
        while i >= 0:
            found.append((i, i + len(t)))
            i = low.find(t, i + len(t))
    found.sort()
    merged = []
    for a, b in found:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return merged
