# -*- coding: utf-8 -*-
"""MatList entry point. IronPython (Revit) only.

    from flylow_matlist.app import launch
    launch(__revit__)

One panel per Revit session: clicking the button again brings it to the
front and scans the active model again. The panel is kept in the
AppDomain so it survives between button clicks (the bundle also runs a
persistent engine, which a modeless window needs).
"""
import traceback

from System import AppDomain

from Autodesk.Revit.UI import ExternalEvent, IExternalEventHandler

from pyrevit import forms, script

from flylow_matlist import APP_NAME, hints, revit as R

APPDOMAIN_KEY = "FlyLowBeTools.MatList.window"
CONFIG_SECTION = "FlyLowBeTools.MatList"


def _cfg():
    return script.get_config(CONFIG_SECTION)


def _save_cfg():
    try:
        script.save_config()
    except Exception:
        pass


class ScanHandler(IExternalEventHandler):
    """Scans the active model inside Revit's API context and hands the
    result to the panel."""

    def __init__(self):
        self.window = None
        self.pending = False
        self.check_only = False

    def request(self, check_only):
        """A full Refresh beats a "has the model changed?" check when both
        are waiting."""
        self.check_only = check_only if not self.pending else \
            (self.check_only and check_only)
        self.pending = True

    def Execute(self, uiapp):
        window = self.window
        check_only = self.check_only
        self.pending = self.check_only = False
        if window is None or window.closed:
            return
        try:
            scan_into(uiapp, window, check_only)
        except Exception:
            script.get_logger().error(traceback.format_exc())
            window.StatusText.Text = hints.SCAN_PROBLEM

    def GetName(self):
        return APP_NAME


def scan_into(uiapp, window, only_if_other_model=False):
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None:
        window.StatusText.Text = u"Open a model, then press Refresh."
        return
    doc = uidoc.Document
    if only_if_other_model and window.data is not None and \
            window.data.get("title") == doc.Title:
        return
    window.load(R.scan(doc), R.texture_roots(uiapp.Application))


def _existing():
    try:
        window = AppDomain.CurrentDomain.GetData(APPDOMAIN_KEY)
        if window is not None and not window.closed:
            return window
    except Exception:
        pass
    return None


def launch(uiapp):
    window = _existing()
    if window is not None:
        window.bring_up()
        scan_into(uiapp, window)
        return
    if uiapp.ActiveUIDocument is None:
        forms.alert(u"Open a model first.", title=APP_NAME)
        return

    from flylow_matlist.window import MatListWindow

    handler = ScanHandler()
    event = ExternalEvent.Create(handler)   # must be made in API context

    def rescan(only_if_other_model=False):
        handler.request(only_if_other_model)
        event.Raise()

    window = MatListWindow(_cfg(), _save_cfg, rescan)
    handler.window = window

    def on_closed(sender, args):
        try:
            AppDomain.CurrentDomain.SetData(APPDOMAIN_KEY, None)
        except Exception:
            pass
        try:
            event.Dispose()
        except Exception:
            pass
    window.Closed += on_closed

    scan_into(uiapp, window)
    AppDomain.CurrentDomain.SetData(APPDOMAIN_KEY, window)
    window.show()
