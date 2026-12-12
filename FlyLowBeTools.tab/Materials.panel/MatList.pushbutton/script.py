# -*- coding: utf-8 -*-
"""MatList: material names to copy and paste, in a panel that stays open."""
__persistentengine__ = True   # the panel stays open, so the engine must stay alive

from flylow_matlist.app import launch

launch(__revit__)  # noqa: F821 - provided by pyRevit
