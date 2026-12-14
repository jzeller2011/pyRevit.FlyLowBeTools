# -*- coding: utf-8 -*-
"""Split a consultant's combined PDF into single-sheet files, named from
its page labels, into an issuance folder of each chosen master set; then
rebuild those masters. Pure Python: splitting and merging are passed in.

    rows = plan_rows(labels, sheets, settings)
    report = run(spec, settings, sheets, split, merge)

Page labels are what Bluebeam and Acrobat show in the page box; most
sets exported with sheet bookmarks label each page "S101 - Structural
Plans". A label that is only a sheet number ("S101") gets the sheet's
name from the model through the sheet file pattern. The file names can
be edited in the window before splitting.

With a package layout (master set "print_folder" set, e.g.
Architectural), the files go to <package>\\<discipline folder>\\<issuance>,
the discipline folder picked in the window (guessed from the sheets'
disciplines). With a plain layout they go to <set folder>\\<issuance>.
"""
import datetime
import os
import re
import shutil

from flylow_printset import disciplines, issuelog, job, naming, scan, timing


_HEAD = re.compile(r"^\s*([A-Za-z]{1,3}[-.]?\d[\w.\-]*)")


def page_number(row):
    """The sheet number a page stands for: the model sheet it matched,
    else the label's leading sheet-number-like word ("S300 - ...")."""
    if row.number:
        return row.number
    m = _HEAD.match(row.Label or u"")
    return m.group(1) if m else None


def retarget(rows):
    """{page index: sheet-number destination} for every page with a
    sheet number, skipped pages included (links may point at them)."""
    from flylow_printset.pdf_ops import sheet_dest
    out = {}
    for r in rows:
        n = page_number(r)
        if n:
            out[r.index] = sheet_dest(n)
    return out


def pdf_ops_stats():
    try:
        from flylow_printset.pdf_ops import SplitStats
        return SplitStats()
    except Exception:
        return None


class Row(object):
    """One page; attribute names are the window's column bindings."""

    def __init__(self, page, label, stem, number):
        self.Page = page + 1
        self.index = page
        self.Label = label
        self.FileName = stem
        self.Sheet = number or u"—"
        self.number = number


def plan_rows(labels, sheets, settings):
    matcher = naming.SheetMatcher(list(sheets), settings["sheet_file"])
    rows = []
    for i, label in enumerate(labels):
        text = (label or u"").strip()
        number = matcher.match(text) if text else None
        stem = naming.clean(text)
        if number and naming.number_key(text) == naming.number_key(number):
            sheet = sheets.get(number)     # label is just the number
            values = sheet.tokens() if hasattr(sheet, "tokens") else {
                u"number": number, u"name": getattr(sheet, "name", u"")}
            stem = naming.file_name(settings["sheet_file"], values) or stem
        if not stem or stem.isdigit():
            stem = u"Page {0}".format(i + 1)
        rows.append(Row(i, text, stem, number))
    return rows


def guess_folder(numbers, table, folders):
    """The discipline folder most of these sheets belong in, from the
    folder names offered (Architectural, Civil, Interiors, MEP...).
    Mechanical, Electrical, Plumbing, Fire Protection and Telecom sheets
    go to a folder with "MEP" in its name if there's no exact match."""
    if not folders:
        return u""
    votes = {}
    for n in numbers:
        name = disciplines.discipline(n, table)
        votes[name] = votes.get(name, 0) + 1
    low = dict((f.lower(), f) for f in folders)
    mep = (u"mechanical", u"electrical", u"plumbing", u"fire protection",
           u"telecommunications")
    for name, _ in sorted(votes.items(), key=lambda kv: -kv[1]):
        key = name.lower()
        if key in low:
            return low[key]
        for f in folders:
            if key in f.lower() or f.lower() in key:
                return f
        if key in mep:
            for f in folders:
                if u"mep" in f.lower():
                    return f
    return u""


def discipline_folders(sets):
    """Discipline folder names found in the chosen package-layout sets."""
    names = set()
    for s in sets:
        if (s.get("print_folder") or u"").strip():
            names.add(s["print_folder"].strip())
            for f in scan.source_folders(s):
                names.add(os.path.basename(f))
    return sorted(names, key=lambda n: n.lower())


class SplitSpec(object):

    def __init__(self, pdf, sets, rows, description=u"", date=None,
                 folder_name=u"", keep_original=True, orders=None,
                 project=None):
        self.pdf = pdf
        self.sets = list(sets)
        self.rows = list(rows)
        self.description = description
        self.date = date or datetime.date.today()
        self.folder_name = folder_name      # discipline folder (package layout)
        self.keep_original = keep_original
        self.orders = orders or {}
        self.project = project or {}
        self.numbers = []                   # job's rebuild expects this
        self.copy_name = u"original"        # whole-PDF copy: original | pattern


def target_folder(s, spec, settings):
    jspec = job.Spec(spec.sets, [], spec.description, spec.date,
                     project=spec.project)
    name = job.issuance_name(jspec, settings, s["name"])
    if (s.get("print_folder") or u"").strip() and spec.folder_name:
        return os.path.join(s["folder"], spec.folder_name), name
    return s["folder"], name


def run(spec, settings, sheets, split, merge, now=None, user=None,
        progress=None, timer=None):
    report = job.Report()
    report.timer = timer = timer or timing.RunTimer()
    now = now or datetime.datetime.now()
    user = user or job._user()
    targets = [job._find(settings, n) for n in spec.sets]
    if any(t is None for t in targets) or not targets:
        report.blocked.append(u"Pick at least one master set.")
        return report
    rows = [r for r in spec.rows if (r.FileName or u"").strip()]
    if not rows:
        report.blocked.append(u"No pages to split: every file name is empty.")
        return report
    if not job.issuance_name(job.Spec(spec.sets, [], spec.description,
                                      spec.date, project=spec.project),
                             settings):
        report.blocked.append(u"The issuance folder name comes out empty: "
                              u"type a description.")
        return report
    for s in targets:
        if not (s.get("folder") or u"").strip():
            report.blocked.append(u"“{0}” has no sheet folder.".format(
                s["name"]))
    if report.blocked:
        return report

    # unique file names
    seen, jobs_rows = {}, []
    for r in rows:
        stem = naming.clean(r.FileName)
        k = stem.lower()
        seen[k] = seen.get(k, 0) + 1
        if seen[k] > 1:
            stem = u"{0} ({1})".format(stem, seen[k])
        jobs_rows.append((r, stem))

    timer.plan(len(jobs_rows), len(targets), u"consultant split",
               names=[stem for _, stem in jobs_rows])
    written_once = None
    homes = set()
    for s in targets:
        home, name = target_folder(s, spec, settings)
        folder = os.path.join(home, name)
        if scan.norm(folder) in homes:
            continue
        homes.add(scan.norm(folder))
        if not os.path.isdir(folder):
            os.makedirs(folder)
        report.issuance_folders.append(folder)
        wanted = [(r.index, os.path.join(folder, stem + u".pdf"))
                  for r, stem in jobs_rows]
        try:
            if written_once is None:
                with timer.step(timing.SPLIT_PDF, u"{0} page(s) into {1}"
                                .format(len(wanted), s["name"]), sheet=True,
                                count=len(wanted)):
                    stats = pdf_ops_stats()
                    split(spec.pdf, wanted, retarget(spec.rows), stats)
                    if stats is not None and stats.links:
                        report.relinked = (stats.relinked, stats.links)
                written_once = wanted
            else:                       # same pages again: copy
                with timer.step(timing.COPY, u"{0} page(s) to {1}".format(
                        len(wanted), s["name"])):
                    for (_, src), (_, dst) in zip(written_once, wanted):
                        shutil.copy2(src, dst)
        except Exception as exc:
            report.warnings.append(u"Couldn't split into {0}: {1}".format(
                folder, exc))
            continue
        for (r, stem), (_, path) in zip(jobs_rows, wanted):
            report.printed.append((r.number or stem, path))
        issue_pdf = u""
        if spec.keep_original:
            pattern = (settings.get("issue_pdf") or u"").strip() \
                if getattr(spec, "copy_name", u"original") == u"pattern" \
                else u""
            base = naming.file_name(pattern, job._values(
                job.Spec(spec.sets, [], spec.description, spec.date,
                         project=spec.project), None, s["name"]),
                spec.date, settings.get("date_format")) if pattern else u""
            issue_pdf = (base or os.path.splitext(
                os.path.basename(spec.pdf))[0]) + u".pdf"
            try:
                shutil.copy2(spec.pdf, os.path.join(folder, issue_pdf))
            except (IOError, OSError) as exc:
                report.warnings.append(u"The consultant's PDF couldn't be "
                                       u"copied: {0}".format(exc))
                issue_pdf = u""
        log = issuelog.load(home)
        issuelog.add(log, {
            "folder": name, "date": spec.date.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M"), "by": user,
            "description": spec.description,
            "sets": [t["name"] for t in targets], "issue_pdf": issue_pdf,
            "source": os.path.basename(spec.pdf), "sheets": {}})
        try:
            issuelog.save(home, log)
        except Exception as exc:
            report.warnings.append(u"The issuance log couldn't be saved: "
                                   u"{0}".format(exc))
        if issue_pdf:
            report.issue_pdfs.append(os.path.join(folder, issue_pdf))
    unmatched = [r for r, _ in jobs_rows if not r.number]
    if unmatched:
        report.warnings.append(
            u"{0} page(s) don't start with a sheet number from the model, so "
            u"they won't appear in a master: {1}".format(
                len(unmatched), u", ".join(r.FileName for r in unmatched[:8])))
    for i, s in enumerate(targets):
        if progress is not None:
            progress(i + 1, len(targets), u"Rebuilding {0}".format(s["name"]))
        report.sets.append(job._rebuild(s, spec, settings, sheets, merge,
                                        now, user, timer))
    return report
