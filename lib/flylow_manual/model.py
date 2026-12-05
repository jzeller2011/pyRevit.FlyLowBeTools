# -*- coding: utf-8 -*-
"""The section tree every reader produces. Pure Python (2.7 / 3.x).

A section is a plain dict so it goes straight to and from JSON:

    {"t": "2.3 Wall Types",   # title (heading text)
     "l": 2,                  # heading level, 1 = top; 0 = document root
     "p": 14,                 # 1-based page in the source (PDF), or None
     "x": "body text ...",    # text under this heading, up to the next heading
     "c": [ ...children ]}

One tree per source file; its root is level 0 and titled with the
document's title (or file name).
"""


def section(title, level, page=None, text=u""):
    return {"t": title, "l": level, "p": page, "x": text, "c": []}


def tree_from_flat(doc_title, flat):
    """flat: [(level, title, page, text), ...] in reading order.
    Text that comes before the first heading becomes the root's text.
    A heading that skips levels (H1 -> H3) just nests under the nearest
    shallower heading."""
    root = section(doc_title, 0)
    stack = [root]
    for level, title, page, text in flat:
        if level <= 0:                 # text before any heading
            root["x"] = _join(root["x"], text)
            continue
        while len(stack) > 1 and stack[-1]["l"] >= level:
            stack.pop()
        node = section(title, level, page, text)
        stack[-1]["c"].append(node)
        stack.append(node)
    return root


def walk(node, path=()):
    """Yield (path, node) depth-first; path is the tuple of ancestor
    titles, root included, for breadcrumbs."""
    here = path + (node["t"],)
    yield here, node
    for child in node.get("c", []):
        for item in walk(child, here):
            yield item


def count(node):
    return sum(1 for _ in walk(node))


def _join(a, b):
    if not a:
        return b or u""
    if not b:
        return a
    return a + u"\n" + b
