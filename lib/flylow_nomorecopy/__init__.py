# -*- coding: utf-8 -*-
"""NoMoreCopy1: rename a one-off duplicate the moment Revit makes it.

Duplicate one view or sheet and a small rename box pops up, so "Level 1
Copy 1" never makes it into the model. A ribbon toggle turns it on or off.

Pure-Python modules (no Revit or .NET imports, tested under CPython 3):
- detect: is this model change a duplicate, and what should be renamed?
- names:  the rename form's logic: suggested names, checks, the values
          to write.
- placement: where the box opens (centred on the Project Browser).

IronPython-only modules (Revit):
- revit:    read elements and names, write the rename.
- listener: watches for duplicates (command binding + DocumentChanged)
            and defers the dialog to an ExternalEvent.
- dialog:   the rename window.
- screen:   window, panel and monitor facts from Win32.
- toggle:   on/off state shared by the ribbon button and the listener.

Pure Python too: log (NoMoreCopy1's own log file, %APPDATA%\\pyRevit\\NoMoreCopy1.log).
"""

APP_NAME = u"NoMoreCopy1"
__version__ = "1.2.1"

# pyRevit config section, read by both the ribbon button and startup.py.
CONFIG_SECTION = "NoMoreCopy1"
CONFIG_KEY = "enabled"
DEFAULT_ENABLED = True

# Our own transaction, so it reads clearly in the undo list.
TRANSACTION_NAME = u"NoMoreCopy1: rename"
