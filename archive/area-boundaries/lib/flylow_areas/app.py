# -*- coding: utf-8 -*-
"""Area Boundaries entry point. IronPython only.

    from flylow_areas.app import launch
    launch(__revit__, "click")   # or "all"
"""
import traceback

from Autodesk.Revit.DB import SketchPlane, TransactionGroup, UV
from Autodesk.Revit.Exceptions import OperationCanceledException

from pyrevit import forms, script

from flylow_areas import (
    APP_NAME, CONFIG_KEY, CONFIG_SECTION, engine as E, hints, rules as R,
)


def _alert(text, warn=False, details=None):
    forms.alert(text, title=APP_NAME, expanded=details, warn_icon=warn)


def _load_saved(cfg):
    try:
        return R.load(cfg.get_option(CONFIG_KEY, ""))
    except Exception:
        return {}


def _save(cfg, saved):
    try:
        setattr(cfg, CONFIG_KEY, R.dump(saved))
        script.save_config()
    except Exception:
        pass


def _ensure_work_plane(doc, view, level):
    """PickPoint needs a work plane in the view (Revit raises otherwise)."""
    if view.SketchPlane is not None:
        return
    t, _ = E.transaction(doc, u"work plane")
    t.Start()
    view.SketchPlane = SketchPlane.Create(doc, level.Id)
    t.Commit()


def _pick_loop(uidoc, run):
    while True:
        try:
            xyz = uidoc.Selection.PickPoint(hints.PICK_PROMPT)
        except OperationCanceledException:
            return
        run.place(run.space_at(UV(xyz.X, xyz.Y)))
        try:
            uidoc.RefreshActiveView()
        except Exception:
            pass


def _place_all(run):
    spaces = run.read_spaces()
    if not spaces:
        return
    # Every boundary first, then the areas: an area placed before its
    # neighbours' lines exist can take over their spaces.
    total = 2 * len(spaces)
    with forms.ProgressBar(title=u"Placing areas ({value} of {max_value})",
                           cancellable=True) as bar:
        ready = []
        for index, space in enumerate(spaces):
            if bar.cancelled:
                return
            if run.draw(space):
                ready.append(space)
            bar.update_progress(index + 1, total)
        for index, space in enumerate(ready):
            if bar.cancelled:
                return
            run.fill(space)
            bar.update_progress(len(spaces) + index + 1, total)


def launch(uiapp, mode):
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None:
        _alert(u"Open a project first.")
        return
    doc = uidoc.Document
    if doc.IsFamilyDocument or doc.IsReadOnly:
        _alert(u"Area Boundaries works in a project you can edit.")
        return
    view = doc.ActiveView
    if not E.is_area_plan(view) or view.GenLevel is None:
        _alert(u"Open an area plan first, then run Area Boundaries.")
        return

    level = view.GenLevel
    plans = E.area_plans_on_level(doc, level.Id)
    active_key = E._id_int(view.AreaScheme.Id)
    plans[active_key] = (view.AreaScheme, view)
    schemes = sorted(((k, s.Name) for k, (s, _) in plans.items()),
                     key=lambda kv: (kv[0] != active_key, kv[1].lower()))

    cfg = script.get_config(CONFIG_SECTION)
    saved = _load_saved(cfg)
    try:
        fields = E.area_fields(doc, view)
    except Exception:
        script.get_logger().debug(traceback.format_exc())
        fields = []

    from flylow_areas.window import SettingsWindow
    window = SettingsWindow(uiapp, mode, schemes, active_key, saved, fields,
                            lambda field: E.number_parser(doc, field))
    window.ShowDialog()
    if not window.confirmed:
        return
    _save(cfg, window.saved)

    target = plans[window.scheme_key][1]
    run = E.Engine(doc, target, window.rules, fields, window.values,
                   crop_view=view)
    group = TransactionGroup(doc, u"{0}: {1}".format(
        APP_NAME, u"Place Areas" if mode == "click" else u"Place All"))
    group.Start()
    try:
        if mode == "click":
            _ensure_work_plane(doc, view, level)
            run.read_spaces()       # once, so each click is quick
            _pick_loop(uidoc, run)
        else:
            _place_all(run)
    except Exception:
        group.RollBack()
        script.get_logger().error(traceback.format_exc())
        _alert(u"Something went wrong; the whole run was undone.", True,
               traceback.format_exc())
        return
    group.Assimilate()

    counts = run.counts
    if mode == "click" and not any(counts.values()):
        return      # Esc straight away: nothing to report
    lines = hints.summary(counts)
    if run.option_note:
        lines.insert(-1, run.option_note)
    if not run.spaces:
        lines.insert(0, u"Found no enclosed spaces on this level; see "
                        u"details.")
    details = run.details + run.read_notes
    _alert(u"\n".join(lines), bool(counts["failed"]) or not run.spaces,
           u"\n".join(details) if details else None)
