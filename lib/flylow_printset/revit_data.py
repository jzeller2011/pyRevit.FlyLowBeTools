# -*- coding: utf-8 -*-
"""Everything Print Set reads from, or asks of, Revit. IronPython only.

Claims about the Revit API are in docs/capabilities/revit-sheets-pdf.md
with their status; the GUESS notes below are the Untested ones.
"""
import os

from Autodesk.Revit.DB import (  # noqa: E402
    BuiltInCategory, BuiltInParameter, ElementId, ExportPDFSettings,
    FilteredElementCollector, PDFExportOptions, Revision, SectionType,
    Transaction, ViewSchedule, ViewSet, ViewSheet, ViewSheetSet,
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
        # The named destination Revit's PDF links use for this sheet
        # (seen in Jim's samples: "ViewDestination" + sheet element id).
        self.dest = u"ViewDestination{0}".format(_id_value(sheet.Id))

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


def _view_set(doc, sheet_ids):
    vset = ViewSet()
    for i in sheet_ids:
        v = doc.GetElement(i)
        if v is not None:
            vset.Insert(v)
    return vset


def in_session_numbers(doc):
    """Sheet numbers in Revit's in-session Print/Export selection, or
    None when it can't be read."""
    try:
        views = doc.PrintManager.ViewSheetSetting.InSession.Views
        return set(v.SheetNumber for v in views if isinstance(v, ViewSheet))
    except Exception:
        return None


def set_in_session(doc, sheet_ids):
    """Copy the ticked sheets into Revit's in-session selection, so
    Revit's own Print and Export PDF dialogs see them. Best effort, no
    transaction (it isn't stored in the model). GUESS: Untested whether
    Revit's dialogs pick it up. Returns True when Revit accepted it."""
    try:
        setting = doc.PrintManager.ViewSheetSetting
        setting.InSession.Views = _view_set(doc, sheet_ids)
        return True
    except Exception:
        return False


def save_sheet_set(doc, name, sheet_ids):
    """Save the sheets as a named Print/Export sheet set (replacing one
    of that name), as one undo step. Follows the approach on the Revit
    API forum (2015): set the current set's views, then Save / SaveAs.
    GUESS: Untested in Revit 2025."""
    existing = None
    for vs in FilteredElementCollector(doc).OfClass(ViewSheetSet):
        if vs.Name.lower() == name.lower():
            existing = vs
    t = Transaction(doc, u"Print Set - Save sheet set")
    t.Start()
    try:
        setting = doc.PrintManager.ViewSheetSetting
        vset = _view_set(doc, sheet_ids)
        if existing is not None:
            setting.CurrentViewSheetSet = existing
            setting.CurrentViewSheetSet.Views = vset
            setting.Save()
        else:
            setting.CurrentViewSheetSet = setting.InSession
            setting.CurrentViewSheetSet.Views = vset
            setting.SaveAs(name)
        t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    return existing is not None


def post_export_pdf(uiapp):
    """Ask Revit to open its own Export PDF dialog once this command
    ends (PostableCommand.ExportPDF). Returns True when posted."""
    from Autodesk.Revit.UI import PostableCommand, RevitCommandId
    cid = RevitCommandId.LookupPostableCommandId(PostableCommand.ExportPDF)
    if cid is None or not uiapp.CanPostCommand(cid):
        return False
    uiapp.PostCommand(cid)
    return True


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


def export_sheets(doc, sheet_ids, folder, stem, options):
    """One combined PDF of several sheets, pages in the order given
    (Verified: the view list is ordered). With every link target in the
    same export, Revit writes the sheet-to-sheet links."""
    options.Combine = True
    options.FileName = stem
    ids = List[ElementId]()
    for i in sheet_ids:
        ids.Add(i)
    ok = doc.Export(folder, ids, options)
    for name in (stem + u".pdf", stem):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return path
    raise IOError(u"Revit reported {0} but no combined PDF appeared."
                  .format(u"success" if ok else u"a failure"))


VIEWER_CATS = ("OST_Viewers", "OST_Elev", "OST_ReferenceViewer",
               "OST_ReferenceViewerSymbol", "OST_Callouts", "OST_Sections")


def referenced_sheets(doc, sheet_ids):
    """Sheet numbers that views placed on these sheets point to, read
    from the reference heads visible in those views: sections, callouts
    and elevations (their "Sheet Number" / referencing sheet parameter)
    and view references (their target view's sheet). GUESS: best effort;
    a target it misses just keeps its link out. The "whole set" link
    mode in Settings doesn't depend on this."""
    found = set()
    sheet_param = getattr(BuiltInParameter, "VIEWER_SHEET_NUMBER", None)
    target_param = getattr(BuiltInParameter, "REFERENCE_VIEWER_TARGET_VIEW",
                           None)
    for sid in sheet_ids:
        sheet = doc.GetElement(sid)
        if sheet is None:
            continue
        for vp_id in sheet.GetAllViewports():
            vp = doc.GetElement(vp_id)
            if vp is None:
                continue
            for name in VIEWER_CATS:
                cat = getattr(BuiltInCategory, name, None)
                if cat is None:
                    continue
                try:
                    els = FilteredElementCollector(doc, vp.ViewId) \
                        .OfCategory(cat).WhereElementIsNotElementType()
                except Exception:
                    continue
                for el in els:
                    _collect_targets(doc, el, sheet_param, target_param,
                                     found)
    return found


def _collect_targets(doc, el, sheet_param, target_param, found):
    views = []
    try:                                    # elevation markers
        for i in range(el.MaximumViewCount):
            vid = el.GetViewId(i)
            if vid is not None and _id_value(vid) > 0:
                views.append(doc.GetElement(vid))
    except Exception:
        pass
    if target_param is not None:            # view references
        try:
            p = el.get_Parameter(target_param)
            if p is not None and p.AsElementId() is not None:
                views.append(doc.GetElement(p.AsElementId()))
        except Exception:
            pass
    for thing in [el] + [v for v in views if v is not None]:
        if sheet_param is None:
            break
        try:
            p = thing.get_Parameter(sheet_param)
            text = (p.AsString() or u"").strip() if p else u""
        except Exception:
            text = u""
        if text and text not in (u"-", u"---"):
            found.add(text)


def project_tokens(doc):
    info = doc.ProjectInformation
    try:
        number = info.Number or u""
        name = info.Name or u""
    except Exception:
        number = name = u""
    return {u"project": number, u"projectname": name}
