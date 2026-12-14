# -*- coding: utf-8 -*-
"""Print Set: print sheets for an issuance, one PDF per sheet, and keep
one or more master "current set" PDFs up to date.

Pure-Python modules (no Revit, no WPF), tested in CPython:
    naming.py     name patterns, file name cleaning, sheet-file matching
    config.py     project settings: master sets and patterns (JSON)
    scan.py       find the newest PDF of each sheet in a set's folder
    plan.py       master contents and order from a Sheet List schedule
    issuelog.py   per-folder log of issuances (who, when, which revs)
    files.py      locked-file check, master backups, safe replace

Revit / WPF side (IronPython):
    pdf_ops.py          merge PDFs (PDFsharp in Revit, pypdf in tests)
    revit_data.py       sheets, revisions, schedules, PDF setups, export
    storage.py          settings in the model (Extensible Storage)
    app.py              entry point for the button
    print_window.py     the main window (+ .xaml)
    settings_window.py  project settings and master sets (+ .xaml)
"""
APP_NAME = u"FlyLowBeTools"
TOOL_NAME = u"Print Set"
__version__ = u"0.7.1"
CONFIG_SECTION = "flylow_print_set"
LOG_FILENAME = u"_printset_log.json"
HISTORY_DIRNAME = u"_history"
