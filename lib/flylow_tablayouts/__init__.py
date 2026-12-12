"""Tab Layouts: save the view tabs open in a project (with their tiling and
floating windows) under a name, and open them again later.

Pure-Python modules (layout, store, hints) run under CPython for the
tests. dock.py, revit.py, app.py and the windows talk to Revit and WPF and
run only inside Revit under IronPython 2.7.

Revit's API can open, close and zoom views but has no call for tab groups,
tiling or floating windows. dock.py reads and rearranges those through the
AvalonDock docking library that Revit's own window is built on. That is
unsupported by Autodesk, so every step of it falls back to Revit's own
Tile Views command when it fails (see docs/tab-layouts.md).
"""
__version__ = "0.1.1"
APP_NAME = u"Tab Layouts"
CONFIG_SECTION = "TabLayouts"
