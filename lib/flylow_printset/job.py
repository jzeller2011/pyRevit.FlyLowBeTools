# -*- coding: utf-8 -*-
"""One Print Set run: print the ticked sheets into a new issuance folder,
then rebuild each chosen master. Pure Python: Revit export and PDF
merging are passed in, so the whole flow is tested in CPython.

    report = job.run(spec, settings, sheets, export, merge, progress)

spec      Spec (what the window collected)
settings  config dict
sheets    sheet number -> object with .number .name .placeholder .tokens()
export    export(sheet, folder, stem, pdf_setup) -> path of the PDF written
merge     merge([(path, bookmark)], out_path, bookmarks) -> pdf_ops.MergeResult
progress  progress(done, total, text) -> False to stop (optional)
"""
import datetime
import os
import shutil
import tempfile

from flylow_printset import (changes, config, disciplines, files,
                             issuelog, naming, plan, scan, timing)


class Spec(object):

    def __init__(self, sets, numbers=(), description=u"", date=None,
                 issue_pdf=True, orders=None, project=None):
        self.sets = list(sets)            # master set names to update
        self.numbers = list(numbers)      # sheets to print ([] = rebuild only)
        self.description = description
        self.date = date or datetime.date.today()
        self.issue_pdf = issue_pdf
        self.orders = orders or {}        # set name -> schedule order
        self.project = project or {}      # {project}, {projectname}


class SetReport(object):

    def __init__(self, name, master):
        self.name = name
        self.master = master
        self.plan = None
        self.pages = 0
        self.failed = []          # (path, message) PDFs that couldn't be read
        self.backup = None
        self.error = u""
        self.unmatched = 0
        self.links = 0            # sheet-to-sheet links in the master
        self.diff = None          # changes.Diff against the last rebuild
        self.changes_file = None  # "<master> - Changes.txt"


class Report(object):

    def __init__(self):
        self.issuance_folders = []    # paths created or added to
        self.printed = []             # (number, path)
        self.failed = []              # (number, message)
        self.placeholders = []        # numbers skipped: placeholder sheets
        self.issue_pdfs = []
        self.sets = []                # SetReport
        self.warnings = []
        self.stopped = False
        self.blocked = []             # reasons nothing was done
        self.link_targets = []        # extra sheets exported to keep links
        self.relinked = None          # consultant split: (re-pointed, links)
        self.timer = None             # timing.RunTimer of the run


def _norm(path):
    return os.path.normcase(os.path.normpath(path or u""))


def preflight(spec, settings):
    """Reasons the run can't start (empty list = go)."""
    reasons = []
    for name in spec.sets:
        s = _find(settings, name)
        if s is None:
            reasons.append(u"Master set “{0}” no longer exists.".format(name))
            continue
        if files.is_locked(s["master"]):
            reasons.append(u"{0} is open in another program (Bluebeam or "
                           u"Acrobat?). Close it and try again.".format(
                               s["master"]))
        if not (s.get("folder") or u"").strip():
            reasons.append(u"“{0}” has no sheet folder.".format(name))
    if spec.numbers and not naming.file_name(
            settings["issuance_folder"],
            _values(spec, None, u""), spec.date,
        settings.get("date_format")):
        reasons.append(u"The issuance folder name comes out empty: type a "
                       u"description, or change the pattern in Settings.")
    return reasons


def issuance_name(spec, settings, set_name=u""):
    return naming.file_name(settings["issuance_folder"],
                            _values(spec, None, set_name), spec.date,
        settings.get("date_format"))


class Linker(object):
    """How to keep sheet-to-sheet links (all optional; Revit side).

    export_many(sheets, folder, stem, pdf_setup) -> path of ONE combined
        PDF of those sheets, pages in the order given
    referenced(numbers) -> sheet numbers that views on those sheets
        point to (section, callout, elevation heads, view references)
    split(path, [(page index, out path)]) -> (written, page count)
    """

    def __init__(self, export_many=None, referenced=None, split=None):
        self.export_many = export_many
        self.referenced = referenced
        self.split = split


def run(spec, settings, sheets, export, merge, progress=None, user=None,
        now=None, linker=None, timer=None):
    report = Report()
    report.timer = timer = timer or timing.RunTimer()
    report.blocked = preflight(spec, settings)
    if report.blocked:
        return report
    user = user or _user()
    now = now or datetime.datetime.now()
    targets = [_find(settings, n) for n in spec.sets]

    total = len(spec.numbers) + len(targets)
    timer.plan(len(spec.numbers), len(targets),
               u"print" if spec.numbers else u"rebuild",   # kind: kept for history
               names=list(spec.numbers))
    step = [0]

    def tick(text):
        step[0] += 1
        if progress is not None and progress(step[0], total, text) is False:
            report.stopped = True
        return not report.stopped

    if spec.numbers:
        _print(spec, settings, sheets, export, merge, targets, report, tick,
               user, now, linker)
    for s in targets:
        if report.stopped:
            break
        tick(u"Rebuilding {0}".format(s["name"]))
        report.sets.append(_rebuild(s, spec, settings, sheets, merge, now,
                                    user, timer))
    return report


# ----- printing -------------------------------------------------------------

def _print(spec, settings, sheets, export, merge, targets, report, tick,
           user, now, linker=None):
    # Sets that share a folder share one issuance folder and one export.
    groups = []
    for s in targets:
        for g in groups:
            if _norm(scan.print_folder(g[0])) == _norm(scan.print_folder(s)):
                g.append(s)
                break
        else:
            groups.append([s])
    order = _print_order(spec)
    done = {}                   # pdf setup -> {number: path} already exported
    for gi, group in enumerate(groups):
        lead = group[0]
        setups = set(s.get("pdf_setup") or u"" for s in group)
        if len(setups) > 1:
            report.warnings.append(
                u"{0} share a folder but use different PDF setups; sheets "
                u"were exported once with “{1}”.".format(
                    u", ".join(s["name"] for s in group),
                    lead.get("pdf_setup") or u"Revit defaults"))
        name = issuance_name(spec, settings, lead["name"])
        home = scan.print_folder(lead)
        folder = os.path.join(home, name)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        report.issuance_folders.append(folder)
        printed = []
        revs = {}
        setup = lead.get("pdf_setup") or u""
        earlier = done.get(setup)
        linked = {} if earlier else _linked_export(
            spec, settings, sheets, order, group, folder, linker, report)
        for number in order:
            if gi == 0 and not tick(u"Exporting {0}".format(number)):
                break
            if report.stopped:
                break
            sheet = sheets.get(number)
            if sheet is None:
                report.failed.append((number, u"Sheet not found."))
                continue
            if sheet.placeholder:
                if gi == 0:
                    report.placeholders.append(number)
                continue
            stem = naming.file_name(settings["sheet_file"],
                                    _values(spec, sheet, lead["name"]),
                                    spec.date,
        settings.get("date_format")) or naming.clean(number)
            T = report.timer
            try:
                if earlier and number in earlier:
                    # same sheets, same PDF setup: copy, don't re-export
                    path = os.path.join(folder, stem + u".pdf")
                    with T.step(timing.COPY, u"{0} to {1}".format(
                            number, lead["name"])):
                        shutil.copy2(earlier[number], path)
                elif number in linked:
                    path = linked[number]
                else:
                    with T.step(timing.EXPORT, number, sheet=(gi == 0)):
                        path = export(sheet, folder, stem,
                                      lead.get("pdf_setup"))
            except Exception as exc:
                report.failed.append((number, u"{0}".format(exc)))
                continue
            printed.append((number, path))
            revs[number] = sheet.tokens().get(u"rev") or u"-"
            report.printed.append((number, path))
        issue_pdf = u""
        if spec.issue_pdf and printed and (settings.get("issue_pdf") or
                                           u"").strip():
            issue_name = naming.file_name(settings["issue_pdf"],
                                          _values(spec, None, lead["name"]),
                                          spec.date,
        settings.get("date_format"))
            if issue_name:
                issue_pdf = issue_name + u".pdf"
                out = os.path.join(folder, issue_pdf)
                table = _groups(settings)
                entries = [(p, _bookmark(sheets, n), _group(table, n),
                            _dest(sheets, n)) for n, p in printed]
                with report.timer.step(timing.ISSUE_PDF, issue_pdf):
                    res = _merge(merge, settings, entries,
                                 files.temp_beside(out), True)
                if res.pages:
                    try:
                        files.replace(files.temp_beside(out), out)
                        report.issue_pdfs.append(out)
                    except Exception as exc:
                        report.warnings.append(u"The issuance PDF couldn't "
                                               u"be saved: {0}".format(exc))
                for path, msg in res.failed:
                    report.warnings.append(u"{0} left out of the issuance "
                                           u"PDF: {1}".format(path, msg))
        if not earlier:
            done[setup] = dict(printed)
        log = issuelog.load(home)
        issuelog.add(log, {
            "folder": name, "date": spec.date.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M"), "by": user,
            "description": spec.description,
            "sets": [s["name"] for s in group], "issue_pdf": issue_pdf,
            "sheets": revs})
        try:
            with report.timer.step(timing.LOG, home):
                issuelog.save(home, log)
        except Exception as exc:        # .NET errors arrive as SystemError
            report.warnings.append(u"The issuance log couldn't be saved: "
                                   u"{0}".format(exc))
        if report.stopped:
            break


LINK_STEM = u"_printset_links"


def _linked_export(spec, settings, sheets, order, group, folder, linker,
                   report):
    """Export the ticked sheets in ONE combined export together with the
    sheets their views point to, so Revit writes the links; then split
    out the ticked pages into their sheet files. {number: path}, or {}
    (and the caller exports sheet by sheet) when links are off or this
    fails for any reason."""
    mode = settings.get("links", u"text")
    if mode in (u"off", u"text") or linker is None or linker.export_many is None:
        return {}
    lead = group[0]
    ticked = [n for n in order if n in sheets and not sheets[n].placeholder]
    if not ticked:
        return {}
    if mode == u"set":
        wanted = []
        for s in group:
            wanted += spec.orders.get(s["name"]) or []
    else:
        try:
            with report.timer.step(timing.TARGETS, u"{0} sheet(s)".format(
                    len(ticked))):
                wanted = sorted(linker.referenced(ticked) or (),
                                key=naming.natural_key)
        except Exception as exc:
            report.warnings.append(u"Couldn't work out which sheets the "
                                   u"exported sheets point to ({0}); links "
                                   u"may be missing.".format(exc))
            wanted = []
    chosen = set(ticked)
    extras = []
    for n in wanted:
        if n not in chosen and n in sheets and not sheets[n].placeholder:
            chosen.add(n)
            extras.append(n)
    tmp = tempfile.mkdtemp(prefix=u"printset_")
    try:
        try:
            with report.timer.step(
                    timing.COMBINED, u"{0} exported + {1} for links".format(
                        len(ticked), len(extras)),
                    sheet=True, count=len(ticked)):
                combined = linker.export_many(
                    [sheets[n] for n in ticked + extras], tmp, LINK_STEM,
                    lead.get("pdf_setup"))
        except Exception as exc:
            report.warnings.append(u"Revit couldn't make the combined export "
                                   u"for links "
                                   u"({0}); sheets were exported one by one, "
                                   u"without links.".format(exc))
            return {}
        out = {}
        jobs = []
        for i, n in enumerate(ticked):
            stem = naming.file_name(settings["sheet_file"],
                                    _values(spec, sheets[n], lead["name"]),
                                    spec.date,
        settings.get("date_format")) or naming.clean(n)
            out[n] = os.path.join(folder, stem + u".pdf")
            jobs.append((i, out[n]))
        split = linker.split
        if split is None:
            from flylow_printset import pdf_ops
            split = pdf_ops.split
        try:
            count = split(combined, [])[1]
            if count != len(ticked) + len(extras):
                report.warnings.append(
                    u"The combined export had {0} pages for {1} sheets, so "
                    u"pages couldn't be matched to sheets; sheets were "
                    u"exported one by one, without links.".format(
                        count, len(ticked) + len(extras)))
                return {}
            with report.timer.step(timing.SPLIT, u"{0} page(s)".format(
                    len(jobs))):
                split(combined, jobs)
        except Exception as exc:
            report.warnings.append(u"The combined export couldn't be split "
                                   u"({0}); sheets were exported one by one, "
                                   u"without links.".format(exc))
            return {}
        report.link_targets = sorted(set(report.link_targets) | set(extras),
                                     key=naming.natural_key)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _print_order(spec):
    """Ticked sheets in the first target set's schedule order, then the
    rest in natural order."""
    first = spec.orders.get(spec.sets[0], []) if spec.sets else []
    pos = dict((n, i) for i, n in enumerate(first))
    return sorted(spec.numbers, key=lambda n: (
        pos.get(n, len(pos)), naming.natural_key(n)))


# ----- rebuilding a master -------------------------------------------------------

def _rebuild(s, spec, settings, sheets, merge, now, user=u"", timer=None):
    T = timer or timing.RunTimer()
    rep = SetReport(s["name"], s["master"])
    order = spec.orders.get(s["name"])
    if not order:
        rep.error = (u"The schedule “{0}” lists no sheets (or wasn't found), "
                     u"so the master was left as it was.".format(
                         s.get("schedule")))
        return rep
    matcher = naming.SheetMatcher(list(sheets), settings["sheet_file"],
                                  settings.get("exclude"))
    with T.step(timing.SCAN, s["name"]):
        found = scan.scan_set(s, matcher)
    if found.missing_folder:
        rep.error = u"The sheet folder {0} can't be found.".format(s["folder"])
        return rep
    rep.unmatched = len(found.unmatched)
    names = dict((n, sh.name) for n, sh in sheets.items())
    rep.plan = plan.build(order, found, names)
    if not rep.plan.pages:
        rep.error = u"No PDFs were found for any sheet in the schedule."
        return rep
    master = s["master"]
    folder = os.path.dirname(master)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    tmp = files.temp_beside(master)
    table = _groups(settings)
    with T.step(timing.MERGE, u"{0} ({1} sheets)".format(
            s["name"], len(rep.plan.pages))):
        res = _merge(merge, settings,
                     [(p.path, p.bookmark, _group(table, p.number),
                       _dest(sheets, p.number)) for p in rep.plan.pages],
                     tmp, s.get("bookmarks", True), master)
    rep.links = res.links + getattr(res, "text_links", 0)
    rep.failed = res.failed
    if not res.pages:
        rep.error = u"None of the sheet PDFs could be read."
        return rep
    try:
        with T.step(timing.REPLACE, s["name"]):
            rep.backup = files.backup(master,
                                      settings.get("history_keep", 10), now)
            files.replace(tmp, master)
    except Exception as exc:            # .NET errors arrive as SystemError
        rep.error = u"The master couldn't be replaced: {0}".format(exc)
        return rep
    rep.pages = res.pages
    with T.step(timing.CHANGES, s["name"]):
        _record_changes(rep, master, sheets, spec, now, user,
                        set(p for p, _ in res.failed))
    return rep


def _record_changes(rep, master, sheets, spec, now, user, failed):
    """Compare with the last rebuild, save the new record, add to the
    master's Changes.txt. Never stops the run."""
    pages = [p for p in rep.plan.pages if p.path not in failed]
    new = changes.contents(pages)
    why = dict((n, u"no PDF of it found") for n in rep.plan.never_printed)
    old = changes.load_state(master)
    for e in old or []:
        n = e["number"]
        if n not in sheets:
            why[n] = u"sheet deleted from the model"
        elif n not in why:
            why[n] = u"no longer in the schedule"
    rep.diff = changes.compare(old, new, why)
    if getattr(spec, "pdf", None):
        what = u"consultant split: {0} ({1})".format(
            spec.description, os.path.basename(spec.pdf))
    elif spec.numbers:
        what = u"export: " + spec.description
    else:
        what = u"rebuild only"
    header = u"{0}  {1}  {2}  ({3} pages)".format(
        now.strftime("%Y-%m-%d %H:%M"), user or u"", what, rep.pages)
    try:
        changes.save_state(master, new)
        rep.changes_file = changes.write_log(master, header,
                                             changes.lines(rep.diff))
    except Exception:
        rep.changes_file = None


# ----- helpers ---------------------------------------------------------------

def _find(settings, name):
    for s in settings.get("sets", []):
        if s.get("name") == name:
            return s
    return None


def _values(spec, sheet, set_name):
    v = dict(spec.project)
    v[u"description"] = spec.description
    v[u"set"] = set_name
    if sheet is not None:
        v.update(sheet.tokens())
    return v


def _groups(settings):
    if not settings.get("group_bookmarks", True):
        return None
    return config.discipline_table(settings)


def _group(table, number):
    return None if table is None else disciplines.discipline(number, table)


def _merge(merge, settings, entries, out, bookmarks, master=None):
    """merge(), finding links from sheet-number text when the Links
    setting is "text" (words cached beside the master)."""
    if settings.get("links", u"text") != u"text":
        return merge(entries, out, bookmarks)
    from flylow_printset import pdf_ops
    cache = pdf_ops.WordCache(os.path.join(
        files.history_dir(master), os.path.splitext(os.path.basename(
            master))[0] + u".words.json") if master else None)
    res = merge(entries, out, bookmarks, find_links=True, word_cache=cache)
    cache.save()
    return res


def _dest(sheets, number):
    """Named destinations for a sheet's page: the one Revit's links use
    ("ViewDestination<id>") and a sheet-number one ("Sheet S300") that
    re-pointed consultant links use."""
    from flylow_printset import pdf_ops
    names = [getattr(sheets.get(number), "dest", None),
             pdf_ops.sheet_dest(number)]
    return [n for n in names if n]


def _bookmark(sheets, number):
    s = sheets.get(number)
    return u"{0} - {1}".format(number, s.name) if s and s.name else number


def _user():
    name = os.environ.get("USERNAME") or os.environ.get("USER")
    if name:
        return name
    try:
        import getpass
        return getpass.getuser()
    except Exception:
        return u""
