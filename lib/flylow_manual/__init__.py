# -*- coding: utf-8 -*-
"""Standards Manual viewer: browse and search a firm manual (Word or PDF)
from inside Revit.

Pure-Python modules (no Revit, no WPF) so they can be tested in CPython:
    model.py        section tree + flatten
    docx_reader.py  .docx -> section tree (stdlib zipfile + ElementTree)
    pdf_reader.py   .pdf  -> section tree (pypdf, CPython only)
    index.py        builds / caches the whole manual as one JSON index
    search.py       ranked search with snippets

Revit / WPF side (IronPython):
    app.py              entry point for the button
    viewer_window.py    the window (+ viewer_window.xaml)
"""
APP_NAME = u"FlyLowBeTools"
TOOL_NAME = u"Standards Manual"
__version__ = u"0.4.1"
CONFIG_SECTION = "flylow_standards_manual"
INDEX_FILENAME = u"_manual_index.json"
