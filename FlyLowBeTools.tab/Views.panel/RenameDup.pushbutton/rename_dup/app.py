# -*- coding: utf-8 -*-
"""Entry point: read the model, show the window, then make the changes."""
import traceback

from pyrevit import forms, script

from flylow_rename import settings as S
from rename_dup import APP_NAME, execute
from rename_dup.collect import Collector

CONFIG_SECTION = "RenameDup"
CONFIG_KEY = "settings_json"


def _load_settings(cfg):
    try:
        return S.from_json(cfg.get_option(CONFIG_KEY, ""))
    except Exception:
        return S.defaults()


def _save_settings(cfg, settings):
    try:
        setattr(cfg, CONFIG_KEY, S.to_json(settings))
        script.save_config()
    except Exception:
        pass


def _plural(n, word):
    return u"{0} {1}{2}".format(n, word, u"" if n == 1 else u"s")


def _report(result, mode):
    lines = []
    if mode == "rename":
        lines.append(u"Renamed {0}.".format(_plural(result.renamed, u"item")))
    else:
        made = [_plural(n, word) for n, word in (
            (result.created["sheet"], u"sheet"),
            (result.created["view"], u"view"),
            (result.created["legend"], u"legend"),
            (result.created["schedule"], u"schedule"),
            (result.created["model_group"], u"model group type"),
            (result.created["detail_group"], u"detail group type")) if n]
        lines.append(u"Created {0}.".format(u", ".join(made) if made
                                            else u"nothing"))
        if result.placed_renamed:
            lines.append(u"Renamed {0} copied onto the new sheets.".format(
                _plural(result.placed_renamed, u"view")))
        if result.parts_renamed:
            lines.append(u"Renamed {0} copied with the groups.".format(
                _plural(result.parts_renamed, u"attached detail group")))
        if result.nested_made:
            lines.append(u"Copied {0}.".format(
                _plural(result.nested_made, u"nested group type")))
        if result.swapped:
            lines.append(u"Swapped {0} to the new type.".format(
                _plural(result.swapped, u"placed group")))
    if result.failures:
        lines.append(u"Unable to do {0}; the details below say why.".format(
            _plural(len(result.failures), u"item")))
    lines.append(u"Ctrl+Z undoes the whole batch.")
    details = [u"{0}: {1}".format(what, why) for what, why in result.failures]
    details += result.notes
    forms.alert(u"\n".join(lines), title=APP_NAME,
                expanded=u"\n".join(details) if details else None,
                warn_icon=bool(result.failures))


def launch(uiapp):
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None:
        forms.alert(u"Open a project first.", title=APP_NAME)
        return
    doc = uidoc.Document
    if doc.IsFamilyDocument:
        forms.alert(u"Rename&Dup works in projects, not families.",
                    title=APP_NAME)
        return
    if doc.IsReadOnly:
        forms.alert(u"This document is read-only.", title=APP_NAME)
        return

    collector = Collector(doc)
    if not collector.items:
        forms.alert(u"There are no views, sheets or groups to work on.",
                    title=APP_NAME)
        return
    cfg = script.get_config(CONFIG_SECTION)
    settings = _load_settings(cfg)

    from rename_dup.ui.main_window import MainWindow
    window = MainWindow(uiapp, collector, settings,
                        collector.ids_from_selection(uidoc), cfg)
    window.ShowDialog()
    try:
        script.save_config()      # the window's size and spot
    except Exception:
        pass
    if not window.confirmed:
        return
    _save_settings(cfg, window.settings)
    try:
        result = execute.run(doc, collector, window.items, window.rows,
                             window.settings)
    except Exception:
        script.get_logger().error(traceback.format_exc())
        forms.alert(u"There was a problem making the changes, so nothing "
                    u"was changed. Try again; the details show where it "
                    u"stopped.",
                    title=APP_NAME, expanded=traceback.format_exc(),
                    warn_icon=True)
        return
    _report(result, window.settings["mode"])
