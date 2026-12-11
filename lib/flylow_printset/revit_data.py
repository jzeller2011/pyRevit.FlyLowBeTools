# -*- coding: utf-8 -*-
"""Everything Print Set reads from, or asks of, Revit. IronPython only.

Claims about the Revit API are in docs/capabilities/revit-sheets-pdf.md
with their status; the GUESS notes below are the Untested ones.
"""
import os

from Autodesk.Revit.DB import (  # noqa: E402
    BuiltInCategory, BuiltInParameter, ElementId, ExportPDFSettings,
    FilteredElementCollector, PDFExportOptions, Revision, SectionType,
    ViewSchedule, ViewSheet, ViewSheetSet,
)
from System.Collections.Generic import List  # noqa: E402

DEFAULT_SETUP = u"(Revit defaults)"


class SheetInfo(object):
    """One sheet, flattened to plain values for the window and planner."""

    def __init__(self, sheet):
        self.id = sheet.Id
        self.uid = sheet.UniqueId
        self.number = sheet.SheetNumber or u""
        self.name = sheet.Name or u""
        self.placeholder = bool(sheet.IsPlaceholder)
        self.rev = _param(sheet, BuiltInParameter.SHEET_CURRENT_REVISION)
        self.revdate = _param(sheet,
                              BuiltInParameter.SHEET_CURRENT_REVISION_DATE)
        self.revdesc = _param(
            sheet, BuiltInParameter.SHEET_CURRENT_REVISION_DESCRIPTION)
        self.revision_ids = set(_id_value(i) for i in _rev_ids(sheet))

    def tokens(self):
        return {u"number": self.number, u"name": self.name,
                u"rev": self.rev, u"revdate": self.revdate,
                u"revdesc": self.revdesc}


def _param(element, bip):
    try:
        p = element.get_Parameter(bip)
        return (p.AsString() or p.AsValueString() or u"") if p else u""
    except Exception:
        return u""


def _id_value(eid):
    # Revit 2024+ has ElementId.Value; IntegerValue was removed in 2026.
    try:
        return eid.Value
    except AttributeError:
        return eid.IntegerValue


def sheets(doc):
    """Sheet number -> SheetInfo, for every sheet (placeholders too)."""
    out = {}
    for s in FilteredElementCollector(doc).OfClass(ViewSheet):
        try:
            if s.IsTemplate:
                continue
        except Exception:
            pass
        info = SheetInfo(s)
        out[info.number] = info
    return out


def _rev_ids(sheet):
    try:
        return list(sheet.GetAllRevisionIds())
    except Exception:
        return []


def revisions(doc):
    """[(id value, label)] in sequence order, e.g. 'Seq 4 - Bulletin 2'."""
    out = []
    for rid in Revision.GetAllRevisionIds(doc):
        r = doc.GetElement(rid)
        if r is None:
            continue
        label = u"{0} - {1}".format(
            r.RevisionNumber or u"Seq {0}".format(r.SequenceNumber),
            r.Description or u"(no description)")
        if r.RevisionDate:
            label += u" ({0})".format(r.RevisionDate)
        out.append((_id_value(rid), label))
    return out


def sheet_sets(doc):
    """Saved Print/Export sheet sets: name -> set of sheet numbers."""
    out = {}
    for vs in FilteredElementCollector(doc).OfClass(ViewSheetSet):
        nums = set()
        try:
            for v in vs.Views:
                if isinstance(v, ViewSheet):
                    nums.add(v.SheetNumber)
        except Exception:
            continue
        out[vs.Name] = nums
    return out


def sheet_schedules(doc):
    """Name -> ViewSchedule for every Sheet List schedule."""
    sheet_cat = _id_value(ElementId(BuiltInCategory.OST_Sheets))
    out = {}
    for vs in FilteredElementCollector(doc).OfClass(ViewSchedule):
        try:
            if vs.IsTemplate or vs.IsTitleblockRevisionSchedule:
                continue
            if _id_value(vs.Definition.CategoryId) != sheet_cat:
                continue
        except Exception:
            continue
        out[vs.Name] = vs
    return out


def schedule_grid(schedule):
    """The schedule body as rows of cell text, top to bottom, as Revit
    shows it (sorting, grouping, filters applied). GUESS: GetCellText
    on the body gives the displayed text, header rows included when
    the schedule shows headers; plan.schedule_numbers copes either way."""
    data = schedule.GetTableData().GetSectionData(SectionType.Body)
    rows = []
    first_col = data.FirstColumnNumber
    for r in range(data.FirstRowNumber, data.LastRowNumber + 1):
        row = []
        for c in range(first_col, data.LastColumnNumber + 1):
            try:
                row.append(schedule.GetCellText(SectionType.Body, r, c))
            except Exception:
                try:
                    row.append(data.GetCellText(r, c))
                except Exception:
                    row.append(u"")
        rows.append(row)
    return rows


def pdf_setups(doc):
    names = [s.Name for s in FilteredElementCollector(doc)
             .OfClass(ExportPDFSettings)]
    return [DEFAULT_SETUP] + sorted(names)


def pdf_options(doc, setup_name):
    """PDFExportOptions from a saved setup (or Revit's defaults)."""
    if setup_name and setup_name != DEFAULT_SETUP:
        found = ExportPDFSettings.FindByName(doc, setup_name)
        if found is not None:
            return found.GetOptions()
    return PDFExportOptions()


def export_sheet(doc, sheet_id, folder, stem, options):
    """Export one sheet to folder\\stem.pdf; returns the file's path.

    One Export call per sheet with Combine on and FileName set, so Revit
    writes exactly the name we chose; the setup's own naming rule isn't
    used. (Combine with a single sheet = one file: Verified for FileName
    when Combine is true. That Revit adds the .pdf extension itself is a
    GUESS; both are checked.)"""
    options.Combine = True
    options.FileName = stem
    ids = List[ElementId]()
    ids.Add(sheet_id)
    ok = doc.Export(folder, ids, options)
    for name in (stem + u".pdf", stem):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            if not name.lower().endswith(u".pdf"):
                os.rename(path, path + u".pdf")
                path += u".pdf"
            return path
    raise IOError(u"Revit reported {0} but no file named {1}.pdf "
                  u"appeared.".format(u"success" if ok else u"a failure",
                                      stem))


def project_tokens(doc):
    info = doc.ProjectInformation
    try:
        number = info.Number or u""
        name = info.Name or u""
    except Exception:
        number = name = u""
    return {u"project": number, u"projectname": name}
