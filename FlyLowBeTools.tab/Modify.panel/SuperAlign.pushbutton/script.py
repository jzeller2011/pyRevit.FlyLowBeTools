# -*- coding: utf-8 -*-
"""Super Align: line up and space the selection, in a palette that stays open."""
__persistentengine__ = True   # the palette stays open, so the engine must stay alive

from flylow_superalign.app import launch

launch(__revit__)  # noqa: F821 - provided by pyRevit
