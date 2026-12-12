# -*- coding: utf-8 -*-
"""ColorSchemeCopy entry point. IronPython only.

    from flylow_colorscheme.app import launch
    launch(__revit__)
"""
import traceback

from Autodesk.Revit.DB import ElementId, TransactionGroup

from pyrevit import forms, script

from flylow_colorscheme import APP_NAME, hints, revit as R
from flylow_ui.ask import ask


def _alert(text, warn=False, details=None):
    forms.alert(text, title=APP_NAME, expanded=details, warn_icon=warn)


def _start_choice(doc, groups):
    """Open on the scheme the active view shows, when there is one: an area
    plan's Areas scheme, otherwise its Rooms or Spaces scheme."""
    view = doc.ActiveView
    if view is None:
        return None, None
    try:
        area_scheme = view.AreaScheme
    except Exception:
        area_scheme = None
    for group in groups:
        cat, area = group["key"]
        if group["kind"] == "areas" and (
                area_scheme is None or R.id_int(area_scheme.Id) != area):
            continue
        try:
            scheme_id = view.GetColorFillSchemeId(R.eid(cat))
        except Exception:
            continue
        if scheme_id is None or scheme_id == ElementId.InvalidElementId:
            continue
        value = R.id_int(scheme_id)
        if any(s["id"] == value for s in group["schemes"]):
            return group["key"], value
    return None, None


def launch(uiapp):
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None:
        _alert(u"Open a project first.")
        return
    doc = uidoc.Document
    if doc.IsFamilyDocument or doc.IsReadOnly:
        _alert(u"ColorSchemeCopy works in a project you can edit.")
        return

    groups = R.read_groups(doc)
    if not any(g["schemes"] for g in groups):
        _alert(u"This model has no colour schemes for Areas, Rooms or "
               u"Spaces yet. Make one in Edit Color Scheme first.")
        return
    start_group, start_scheme = _start_choice(doc, groups)

    from flylow_colorscheme.window import CopyWindow
    window = CopyWindow(uiapp, groups, start_group, start_scheme,
                        lambda scheme_id: R.read_source(doc, scheme_id))
    window.ShowDialog()
    if not window.confirmed:
        return

    source = window.source
    name = window.name
    jobs, problems = R.plan_targets(doc, source, window.targets, name)
    if problems:
        text = hints.problems_text(problems, len(jobs))
        if not jobs:
            _alert(u"Nothing copied.\n\n" + text, True)
            return
        if not ask(text, hints.copy_others_label(len(jobs)),
                   u"Don't copy", title=APP_NAME + u" - Some targets",
                   warn=True):
            return

    group = TransactionGroup(doc, u"{0}: copy “{1}”".format(
        APP_NAME, name))
    group.Start()
    results = []
    try:
        for job in jobs:
            results.append((job["group"]["label"],
                            R.copy_one(doc, source, job, name,
                                       window.mode)))
    except Exception:
        group.RollBack()
        script.get_logger().error(traceback.format_exc())
        _alert(hints.UNEXPECTED, True, traceback.format_exc())
        return
    if any(r["status"] in ("created", "updated") for _, r in results):
        group.Assimilate()
    else:
        group.RollBack()

    for label, reason in problems:
        results.append((label, {"status": "skipped", "reason": reason}))
    failed = any(r["status"] == "failed" for _, r in results)
    _alert(u"\n".join(hints.summary(results)), failed)
