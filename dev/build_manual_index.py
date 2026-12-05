# -*- coding: utf-8 -*-
"""Build the Standards Manual index outside Revit (CPython 3).

    pip install pypdf
    python dev/build_manual_index.py "\\\\server\\Standards\\Manual"

Writes <folder>\\_manual_index.json (and the manual's pictures in
<folder>\\_manual_index_images\\), which the Revit button loads. Run it
again whenever the manual is republished; unchanged files are reused.
Word-only manuals don't need this (Revit can read .docx itself), but a
shared index still makes the first open instant for everyone.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))

from flylow_manual import INDEX_FILENAME, images, index, model  # noqa: E402,E501


def main(folder):
    out = os.path.join(folder, INDEX_FILENAME)
    old = index.load(out)

    def progress(n, total, rel):
        print(u"[{0}/{1}] {2}".format(n + 1, total, rel))

    idx, problems = index.build(folder, old, progress=progress,
                                images_root=images.images_dir(out))
    index.save(idx, out)
    sections = sum(model.count(d["tree"]) - 1 for d in idx["docs"])
    print(u"\n{0} files, {1} headings -> {2}".format(
        len(idx["docs"]), sections, out))
    for rel, msg in problems:
        print(u"  couldn't read {0}: {1}".format(rel, msg))
    return 1 if problems else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
