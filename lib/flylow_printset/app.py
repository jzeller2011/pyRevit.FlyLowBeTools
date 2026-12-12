# -*- coding: utf-8 -*-
"""Print Set entry point. IronPython only.

    from flylow_printset.app import run
    run(__revit__, shift_click)

Click: the print window. Shift-click, Settings... in the window, or no
master sets yet: the settings window first.

The window only collects choices. Printing and rebuilding happen after
it closes (job.run), in the button's own Revit API context, with a
pyRevit progress bar that can be cancelled between sheets. The result
goes to the pyRevit output window.
"""
import os
import traceback

from pyrevit import forms, script  # noqa: E402

from flylow_printset import (CONFIG_SECTION, TOOL_NAME, changes,  # noqa: E402
                             consultant, job, naming, pdf_ops, plan,
                             revit_data, scan, storage)

LOG = script.get_logger()


class Context(object):
    """What the windows need from the model, read once per opening."""

    def __init__(self, doc, settings, where):
        self.doc = doc
        self.settings = settings
        self.where = where
        self.sheets = revit_data.sheets(doc)
        self.revisions = revit_data.revisions(doc)
        self.sheet_sets = revit_data.sheet_sets(doc)
        self.schedules = revit_data.sheet_schedules(doc)
        self.project = revit_data.project_tokens(doc)
        self.orders = {}
        for s in settings["sets"]:
            vs = self.schedules.get(s["schedule"])
            if vs is None:
                continue
            try:
                grid = revit_data.schedule_grid(vs)
                self.orders[s["name"]] = plan.schedule_numbers(
                    grid, list(self.sheets))
            except Exception:
                LOG.debug(traceback.format_exc())

    def set_by_name(self, name):
        for s in self.settings["sets"]:
            if s["name"] == name:
                return s
        return None

    def matcher(self):
        return naming.SheetMatcher(list(self.sheets),
                                   self.settings["sheet_file"],
                                   self.settings.get("exclude"))

    def scan(self, name):
        return scan.scan_set(self.set_by_name(name), self.matcher())


def _alert(text, warn=False):
    forms.alert(text, title=TOOL_NAME, warn_icon=warn)


def _where_text(where, reason=None):
    if where == "model":
        return u"Settings are saved in this model, for everyone on the project."
    if where == "user":
        return (u"Settings are saved for you only: the model couldn't be "
                u"written{0}.".format(u" ({0})".format(reason) if reason
                                      else u""))
    return u"No settings in this model yet."


def open_settings(uiapp, doc, settings, where):
    from flylow_printset.settings_window import SettingsWindow
    dlg = SettingsWindow(uiapp, settings, list(
        revit_data.sheet_schedules(doc)), revit_data.pdf_setups(doc),
        _where_text(where))
    dlg.ShowDialog()
    if not dlg.saved:
        return None
    where, reason = storage.save(doc, dlg.data)
    if where == "user":
        _alert(_where_text(where, reason), warn=True)
    return dlg.data


def run(uiapp, shift_click=False):
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None or uidoc.Document.IsFamilyDocument:
        _alert(u"Open a project (not a family) first.")
        return
    doc = uidoc.Document
    problem = pdf_ops.available()
    if problem:
        _alert(u"PDFs can't be joined on this computer, so masters can't be "
               u"built.\n\n" + problem, warn=True)
        return
    settings, where = storage.load(doc)
    if shift_click or not settings["sets"]:
        saved = open_settings(uiapp, doc, settings, where)
        if saved is None:
            return
        settings, where = storage.load(doc)

    cfg = script.get_config(CONFIG_SECTION)
    chosen = naming.split_list(cfg.get_option("last_sets", u""))
    from flylow_printset.print_window import PrintWindow
    while True:
        ctx = Context(doc, settings, where)
        win = PrintWindow(uiapp, ctx, chosen)
        win.ShowDialog()
        if win.action == "settings":
            if open_settings(uiapp, doc, settings, where) is not None:
                settings, where = storage.load(doc)
            chosen = win.targets()
            continue
        if win.action == "split":
            from flylow_printset.split_window import SplitWindow
            sw = SplitWindow(uiapp, ctx, win.targets())
            sw.ShowDialog()
            if sw.spec is None:
                chosen = win.targets()
                continue
            report = _run_split(ctx, sw.spec)
            _show_report(report, sw.spec)
            return
        if win.action not in ("print", "rebuild"):
            return
        setattr(cfg, "last_sets", u"; ".join(win.spec.sets))
        try:
            script.save_config()
        except Exception:
            pass
        report = _run_job(doc, ctx, win.spec)
        _show_report(report, win.spec)
        return


def _run_job(doc, ctx, spec):
    def export(sheet, folder, stem, setup):
        options = revit_data.pdf_options(doc, setup)
        return revit_data.export_sheet(doc, sheet.id, folder, stem, options)

    title = u"{0}: printing and rebuilding...".format(TOOL_NAME)
    with forms.ProgressBar(title=title, cancellable=True) as bar:
        def progress(done, total, text):
            bar.title = u"{0}: {1}".format(TOOL_NAME, text)
            bar.update_progress(done, total)
            return not bar.cancelled
        def export_many(sheets, folder, stem, setup):
            options = revit_data.pdf_options(doc, setup)
            return revit_data.export_sheets(doc, [s.id for s in sheets],
                                            folder, stem, options)

        def referenced(numbers):
            return revit_data.referenced_sheets(
                doc, [ctx.sheets[n].id for n in numbers if n in ctx.sheets])

        linker = job.Linker(export_many, referenced)
        return job.run(spec, ctx.settings, ctx.sheets, export, pdf_ops.merge,
                       progress, linker=linker)


def _run_split(ctx, spec):
    title = u"{0}: splitting and rebuilding...".format(TOOL_NAME)
    with forms.ProgressBar(title=title) as bar:
        def progress(done, total, text):
            bar.title = u"{0}: {1}".format(TOOL_NAME, text)
            bar.update_progress(done, total)
        return consultant.run(spec, ctx.settings, ctx.sheets, pdf_ops.split,
                              pdf_ops.merge, progress=progress)


def _link(path):
    return u'<a href="file:///{0}">{1}</a>'.format(
        path.replace(u"\\", u"/"), path)


def _show_report(report, spec):
    out = script.get_output()
    out.set_title(TOOL_NAME)
    if report.blocked:
        _alert(u"\n".join(report.blocked), warn=True)
        return
    kind = u"split consultant PDF" if getattr(spec, "pdf", None) else (
        u"print" if spec.numbers else u"rebuild masters")
    out.print_md(u"## {0}: {1}".format(TOOL_NAME, kind))
    if report.stopped:
        out.print_md(u"**Stopped before the end.** What's listed below was "
                     u"done.")
    for folder in report.issuance_folders:
        out.print_html(u"Issuance folder: " + _link(folder))
    if getattr(spec, "pdf", None):
        out.print_md(u"Split **{0}** sheet files from {1}.".format(
            len(report.printed), os.path.basename(spec.pdf)))
    elif spec.numbers:
        out.print_md(u"Printed **{0}** of {1} ticked sheets.".format(
            len(report.printed), len(spec.numbers)))
    for path in report.issue_pdfs:
        out.print_html(u"Issuance PDF: " + _link(path))
    if report.placeholders:
        out.print_md(u"Placeholder sheets can't be printed from Revit (their "
                     u"PDFs come from consultants): " +
                     u", ".join(report.placeholders))
    if report.link_targets:
        out.print_md(u"To keep their links, these sheets were exported "
                     u"alongside (not saved): " +
                     u", ".join(report.link_targets))
    for number, msg in report.failed:
        out.print_md(u"- **{0}** wasn't printed: {1}".format(number, msg))
    for sr in report.sets:
        out.print_md(u"### {0}".format(sr.name))
        if sr.error:
            out.print_md(u"**Not rebuilt.** " + sr.error)
            continue
        out.print_html(u"Master: " + _link(sr.master) +
                       u" ({0} pages)".format(sr.pages))
        if sr.diff is not None:
            out.print_md(u"**Changes: {0}.**".format(sr.diff.counts()))
            body = changes.lines(sr.diff)[1:]
            if body:
                out.print_code(u"\n".join(l.strip() for l in body))
            if sr.changes_file:
                out.print_html(u"Saved to " + _link(sr.changes_file))
        out.print_md(sr.plan.summary() + u"; {0} sheet-to-sheet link{1}."
                     .format(sr.links, u"" if sr.links == 1 else u"s"))
        if sr.plan.never_printed:
            out.print_md(u"Never printed: " + u", ".join(
                sr.plan.never_printed))
        if sr.plan.unscheduled:
            out.print_md(u"Printed but not in the schedule (left out): " +
                         u", ".join(sr.plan.unscheduled))
        for path, msg in sr.failed:
            out.print_md(u"- Couldn't read {0}: {1}".format(path, msg))
        if sr.backup:
            out.print_md(u"The previous master was copied to the _history "
                         u"folder.")
    for w in report.warnings:
        out.print_md(u"- " + w)
    masters = [sr.master for sr in report.sets
               if not sr.error and os.path.isfile(sr.master)]
    if masters and not report.stopped:
        lines = [u"{0}: {1}.".format(sr.name, sr.diff.counts())
                 for sr in report.sets if sr.diff is not None]
        pick = forms.alert(u"Done. Open the master{0}?".format(
            u"s" if len(masters) > 1 else u""), title=TOOL_NAME,
            sub_msg=u"\n".join(lines), options=[u"Open", u"Close"])
        if pick == u"Open":
            for m in masters:
                try:
                    os.startfile(m)
                except Exception:
                    LOG.debug(traceback.format_exc())
