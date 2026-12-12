# -*- coding: utf-8 -*-
"""Super Align entry point. IronPython (Revit) only.

    from flylow_superalign.app import launch
    launch(__revit__)

One palette per Revit session: clicking the button again brings it to the
front. The palette is kept in the AppDomain so it survives between button
clicks (the bundle also runs a persistent engine, which a modeless window
needs). Each palette button queues a request; RunHandler runs it inside
Revit's API context and reports back to the palette.
"""
import traceback

from System import AppDomain

from Autodesk.Revit.UI import ExternalEvent, IExternalEventHandler

from pyrevit import forms, script

from flylow_superalign import APP_NAME, hints, layout, revit as R

APPDOMAIN_KEY = "FlyLowBeTools.SuperAlign.window"
CONFIG_SECTION = "FlyLowBeTools.SuperAlign"


def _cfg():
    return script.get_config(CONFIG_SECTION)


def _save_cfg():
    try:
        script.save_config()
    except Exception:
        pass


class Result(object):
    def __init__(self, status, skipped_ids=None, key=None):
        self.status = status
        self.skipped_ids = skipped_ids
        self.key = key


# ----- one request ------------------------------------------------------------


def _key_for(uidoc, doc, req, keys):
    """(id int, name) of the key object: the remembered one if it's still
    selected, else picked now. None when the pick is cancelled."""
    if req.get("key") in keys:
        key = req["key"]
    else:
        key = R.pick_key(uidoc, keys)
        if key is None:
            return None
    return (key, R.describe(doc.GetElement(R.ElementId(key))))


def _need(count, req):
    if req["action"] == "align" and req["mode"] == "line":
        if count < 1:
            raise R.Refused(hints.NEED_ONE_LINE)
    elif count < 2:
        raise R.Refused(hints.NEED_TWO)


def run(uiapp, req):
    """Run one palette request. Returns a Result."""
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None:
        raise R.Refused(hints.NO_MODEL)
    doc = uidoc.Document
    view = doc.ActiveView
    action = req["action"]

    if action == "select":
        R.select(uidoc, req.get("ids") or [])
        return Result(hints.SELECTED_SKIPPED)

    right, up = R.frame(view)
    ids = list(uidoc.Selection.GetElementIds())
    if not ids:
        raise R.Refused(hints.NO_SELECTION)
    items, skipped = R.collect(doc, view, ids)
    keys = [R.id_int(e.Id) for e in items]

    if action == "pick_key":
        if not items:
            raise R.Refused(hints.NOTHING_MOVABLE)
        key = _key_for(uidoc, doc, {"key": None}, keys)
        if key is None:
            return Result(hints.PICK_CANCELLED)
        return Result(hints.key_text(key[1]), key=key)

    if doc.IsReadOnly:
        raise R.Refused(hints.READ_ONLY)
    _need(len(items), req)

    # The key object and the line are picked before anything else, so the
    # prompt shows straight after the click.
    key = None
    key_info = None
    if action == "align" and req["mode"] == "key":
        key_info = _key_for(uidoc, doc, req, keys)
        if key_info is None:
            return Result(hints.PICK_CANCELLED)
        key = key_info[0]
    target = None
    if action == "align" and req["mode"] == "line":
        target = R.pick_line(uidoc, req["arg"], right, up)
        if target is None:
            return Result(hints.PICK_CANCELLED)

    boxes = R.measure(doc, view, items, right, up)
    for element in items:
        if R.id_int(element.Id) not in boxes:
            skipped.setdefault("extents", []).append(element.Id)
    _need(len(boxes), req)

    # Pinned elements never move: the rest line up to them (Aaron,
    # 2026-12-11), and they hold their place when distributing.
    pinned = set(R.id_int(e.Id) for e in items if e.Pinned) & set(boxes)
    try:
        if action == "align":
            moves = layout.align_moves(boxes.values(), req["arg"],
                                       target=target, key=key, fixed=pinned)
        else:
            moves = layout.distribute_moves(boxes.values(), req["arg"],
                                            fixed=pinned)
    except layout.LayoutError as err:
        raise R.Refused(u"{0}".format(err))

    by_id = dict((R.id_int(e.Id), e) for e in items)
    moved, failed, hosted = R.apply_moves(
        doc, by_id, moves, right, up, hints.undo_name(action, req["arg"]))
    if failed:
        skipped.setdefault("failed", []).extend(
            R.ElementId(k) for k in failed)

    counts = dict((reason, len(found)) for reason, found in skipped.items())
    skipped_ids = [R.id_int(i) for found in skipped.values() for i in found]
    status = hints.result(action, req["arg"], moved, counts, hosted,
                          len(pinned - set([key])))
    return Result(status, skipped_ids, key_info)


# ----- the ExternalEvent ------------------------------------------------------


class RunHandler(IExternalEventHandler):
    """Runs the latest palette request inside Revit's API context. A click
    while one is still waiting replaces it."""

    def __init__(self):
        self.window = None
        self.request = None

    def Execute(self, uiapp):
        window, req = self.window, self.request
        self.request = None
        if window is None or window.closed or req is None:
            return
        try:
            result = run(uiapp, req)
        except R.Refused as refused:
            result = Result(u"{0}".format(refused))
        except Exception:
            script.get_logger().error(traceback.format_exc())
            result = Result(hints.PROBLEM)
        window.show_result(result.status, result.skipped_ids, result.key)

    def GetName(self):
        return APP_NAME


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
        return
    if uiapp.ActiveUIDocument is None:
        forms.alert(hints.NO_MODEL, title=APP_NAME)
        return

    from flylow_superalign.window import SuperAlignWindow

    handler = RunHandler()
    event = ExternalEvent.Create(handler)   # must be made in API context

    def send(req):
        handler.request = req
        event.Raise()

    try:
        ext = uiapp.MainWindowExtents     # screen pixels
        extents = (ext.Left, ext.Top, ext.Right, ext.Bottom)
    except Exception:
        extents = None
    window = SuperAlignWindow(_cfg(), _save_cfg, send, extents)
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

    AppDomain.CurrentDomain.SetData(APPDOMAIN_KEY, window)
    window.show()
