"""Rename&Dup: duplicate and rename Project Browser items in one window.

The naming logic lives in the shared, pure-Python `flylow_rename` package
(extension lib/), tested under CPython. Modules here talk to Revit and WPF
and run only inside Revit under IronPython 2.7.
"""
__version__ = "1.2.3"
APP_NAME = u"Rename&Dup"
