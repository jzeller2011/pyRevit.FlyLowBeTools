# -*- coding: utf-8 -*-
"""Print Set entry point. IronPython only.

    from flylow_printset.app import run
    run(__revit__, shift_click)

Click: the print window. Shift-click, Settings... in the window, or no
master sets yet: the settings window first.

The window only collects choices. Printing and rebuilding happen after
it closes (job.run), in the button's own Revit API context, with the
live run window (run_window.py) up: timings per step and sheet, Stop
between steps, comparison with earlier runs on this computer. The full
report goes to the pyRevit output window.
"""
import os
import traceback

from pyrevit import forms, script  # noqa: E402

from flylow_printset import (CONFIG_SECTION, TOOL_NAME, changes,  # noqa: E402
                             consultant, job, naming, notice, pdf_ops, plan,
                             revit_data, scan, selection, storage, timing)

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
        self.in_session = revit_data.in_session_numbers(doc)
        self.key = selection.doc_key(doc.PathName, doc.Title)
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

    def save_sheet_set(self, name, numbers):
        ids = [self.sheets[n].id for n in numbers if n in self.sheets]
        replaced = revit_data.save_sheet_set(self.doc, name, ids)
        self.sheet_sets = revit_data.sheet_sets(self.doc)
        return replaced

    def ticks(self):
        return selection.initial(selection.recall(self.key), self.in_session)

    def keep_ticks(self, numbers):
        """Remember the ticks for the next run in this Revit session and
        copy them to Revit's in-session selection."""
        selection.remember(self.key, numbers)
        revit_data.set_in_session(
            self.doc, [self.sheets[n].id for n in numbers if n in self.sheets])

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


def _alert(text, warn=False, title=None):
    """Revit TaskDialog titled "Print Set - <short title>"."""
    notice.tell(title or (u"Problem" if warn else u"Notice"), text, warn)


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
        _alert(_where_text(where, reason), warn=True,
               title=u"Settings Saved for You Only")
    if dlg.open_revit_pdf:
        if revit_data.post_export_pdf(uiapp):
            return POSTED
        _alert(u"Revit's Export PDF dialog couldn't be opened from here.\n"
               u"Open it from File > Export > PDF.", title=u"Export PDF")
    return dlg.data


POSTED = "posted"      # Revit's Export PDF opens once this command ends


def run(uiapp, shift_click=False):
    uidoc = uiapp.ActiveUIDocument
    if uidoc is None or uidoc.Document.IsFamilyDocument:
        _alert(u"Open a project (not a family) first.",
               title=u"Open a Project")
        return
    doc = uidoc.Document
    problem = pdf_ops.available()
    if problem:
        _alert(u"PDFs can't be joined on this computer, so masters can't be "
               u"built.\n\n" + problem, warn=True, title=u"PDF Library Missing")
        return
    settings, where = storage.load(doc)
    if shift_click or not settings["sets"]:
        saved = open_settings(uiapp, doc, settings, where)
        if saved is None or saved is POSTED:
            return
        settings, where = storage.load(doc)

    cfg = script.get_config(CONFIG_SECTION)
    chosen = naming.split_list(cfg.get_option("last_sets", u""))
    from flylow_printset.print_window import PrintWindow
    while True:
        ctx = Context(doc, settings, where)
        win = PrintWindow(uiapp, ctx, chosen, ctx.ticks())
        win.ShowDialog()
        ctx.keep_ticks(win.ticked())
        if win.action == "settings":
            saved = open_settings(uiapp, doc, settings, where)
            if saved is POSTED:
                return
            if saved is not None:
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
            _run_split(uiapp, ctx, sw.spec)
            return
        if win.action not in ("print", "rebuild"):
            return
        setattr(cfg, "last_sets", u"; ".join(win.spec.sets))
        try:
            script.save_config()
        except Exception:
            pass
        _run_job(uiapp, doc, ctx, win.spec)
        return


HISTORY_FILE = u"print_set_runs.json"


def _history():
    base = os.environ.get("APPDATA") or os.path.expanduser(u"~")
    return timing.History(os.path.join(base, u"pyRevit", u"FlyLowBeTools",
                                       HISTORY_FILE))


def _title(spec):
    if getattr(spec, "pdf", None):
        return u"Splitting {0}".format(os.path.basename(spec.pdf))
    sets = u", ".join(spec.sets)
    if spec.numbers:
        return u"Exporting {0} sheet{1} into {2}".format(
            len(spec.numbers), u"" if len(spec.numbers) == 1 else u"s", sets)
    return u"Rebuilding " + sets


def _monitored(uiapp, ctx, spec, work):
    """Run work(progress, timer) with the live run window up, save the
    timing to this computer's history, show the report, then leave the
    window up (modal) until it's closed."""
    from flylow_printset.run_window import RunWindow
    history = _history()
    project = ctx.project.get(u"project") or u""
    win = RunWindow(uiapp, _title(spec), project, history.load())
    win.Show()
    win.pump()
    timer = timing.RunTimer(listener=win.on_event)
    try:
        report = work(win.progress, timer)
    except Exception:
        win.running = False
        win.Close()
        raise
    if report.blocked:
        win.running = False
        win.Close()
        _show_report(report, spec)
        return report
    record = timer.finish({"project": project,
                           "model": ctx.doc.Title,
                           "computer": os.environ.get("COMPUTERNAME", u""),
                           "stopped": bool(report.stopped)})
    saved = None
    if not report.stopped:              # stopped runs would skew averages
        try:
            saved = len(history.add(record))
        except Exception:
            LOG.debug(traceback.format_exc())
    masters = [sr.master for sr in report.sets if not sr.error]
    _show_report(report, spec)
    try:
        win.finished(report, record, masters, saved)
        win.Hide()
        win.ShowDialog()
    except Exception:                   # the run is done: never fail here
        LOG.warning(u"The run window couldn't show the result:\n" +
                    traceback.format_exc())
        win.running = False
        try:
            win.Close()
        except Exception:
            pass
    return report


def _run_job(uiapp, doc, ctx, spec):
    def export(sheet, folder, stem, setup):
        options = revit_data.pdf_options(doc, setup)
        return revit_data.export_sheet(doc, sheet.id, folder, stem, options)

    def export_many(sheets, folder, stem, setup):
        options = revit_data.pdf_options(doc, setup)
        return revit_data.export_sheets(doc, [s.id for s in sheets],
                                        folder, stem, options)

    def referenced(numbers):
        return revit_data.referenced_sheets(
            doc, [ctx.sheets[n].id for n in numbers if n in ctx.sheets])

    def work(progress, timer):
        linker = job.Linker(export_many, referenced)
        return job.run(spec, ctx.settings, ctx.sheets, export, pdf_ops.merge,
                       progress, linker=linker, timer=timer)
    return _monitored(uiapp, ctx, spec, work)


def _run_split(uiapp, ctx, spec):
    def work(progress, timer):
        return consultant.run(spec, ctx.settings, ctx.sheets, pdf_ops.split,
                              pdf_ops.merge, progress=progress, timer=timer)
    return _monitored(uiapp, ctx, spec, work)


def _link(path):
    return u'<a href="file:///{0}">{1}</a>'.format(
        path.replace(u"\\", u"/"), path)


def _show_report(report, spec):
    out = script.get_output()
    out.set_title(TOOL_NAME)
    if report.blocked:
        _alert(u"\n".join(report.blocked), warn=True, title=u"Nothing Exported")
        return
    kind = u"split consultant PDF" if getattr(spec, "pdf", None) else (
        u"export" if spec.numbers else u"rebuild masters")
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
        out.print_md(u"Exported **{0}** of {1} ticked sheets.".format(
            len(report.printed), len(spec.numbers)))
    for path in report.issue_pdfs:
        out.print_html(u"Issuance PDF: " + _link(path))
    if report.placeholders:
        out.print_md(u"Placeholder sheets can't be exported from Revit (their "
                     u"PDFs come from consultants): " +
                     u", ".join(report.placeholders))
    if report.link_targets:
        out.print_md(u"To keep their links, these sheets were exported "
                     u"alongside (not saved): " +
                     u", ".join(report.link_targets))
    if getattr(report, "relinked", None):
        done, total = report.relinked
        out.print_md(u"Consultant links: {0} of {1} re-pointed to sheet "
                     u"numbers, so they work in the master when that sheet "
                     u"is in it.".format(done, total))
    for number, msg in report.failed:
        out.print_md(u"- **{0}** wasn't exported: {1}".format(number, msg))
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
            out.print_md(u"Never exported: " + u", ".join(
                sr.plan.never_printed))
        if sr.plan.unscheduled:
            out.print_md(u"Exported but not in the schedule (left out): " +
                         u", ".join(sr.plan.unscheduled))
        for path, msg in sr.failed:
            out.print_md(u"- Couldn't read {0}: {1}".format(path, msg))
        if sr.backup:
            out.print_md(u"The previous master was copied to the _history "
                         u"folder.")
    for w in report.warnings:
        out.print_md(u"- " + w)
    timer = getattr(report, "timer", None)
    if timer is not None and timer.ended:
        text = u"**Took {0}**".format(timing.fmt(timer.elapsed()))
        if timer.sheets_done:
            text += u", {0} a sheet on average".format(
                timing.fmt(timer.per_sheet()))
        slow = sorted(timer.sheet_times, key=lambda x: -x[1])[:3]
        if slow:
            text += u"; slowest: " + u", ".join(
                u"{0} ({1})".format(n, timing.fmt(t)) for n, t in slow)
        out.print_md(text + u".")
