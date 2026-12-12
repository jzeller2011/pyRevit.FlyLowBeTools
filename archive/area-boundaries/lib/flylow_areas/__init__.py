"""Area Boundaries: place area boundary lines and areas from walls.

Pure-Python modules (geometry, rules, params, hints) run under CPython for
the tests. engine.py, app.py and the window talk to Revit and WPF and run
only inside Revit under IronPython 2.7.
"""
__version__ = "1.2.1"
APP_NAME = u"Area Boundaries"
CONFIG_SECTION = "AreaBoundaries"
CONFIG_KEY = "rules_json"
