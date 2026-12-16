# Revit sheets, schedules and PDF export

What Print Set relies on. Revit 2025 unless noted.

## PDF export

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `Document.Export(folder, viewIds, PDFExportOptions)` exports views or sheets to PDF. The folder must already exist; the list must hold at least one valid view and no duplicates. It returns false if any view fails. | Verified | [Revit API: Document.Export (PDF)](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/93d66d57-c20e-a103-39a1-77bc2ea05183.htm) (Official) | 2026-12-11 |
| `Export` throws a FileAccessException when the target PDF is open elsewhere, and an InvalidOperationException when an export is already running or too many (3) are in progress. | Verified | Same page (Official) | 2026-12-11 |
| `PDFExportOptions.Combine` sets one PDF for all views, or one file each. `FileName` is used only when `Combine` is true. | Verified | [Revit API: PDFExportOptions](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/e4236fc8-f8e7-fc74-1b81-9e3a4d9e966b.htm) (Official) | 2026-12-11 |
| With `Combine` off, files are named by the options' naming rule (`GetNamingRule` / `SetNamingRule`). | Verified | Same page; [Setup PDF Naming Rules](https://help.autodesk.com/cloudhelp/2025/ENU/Revit-DocumentPresent/files/GUID-DE8C98E7-FF9F-4C00-9719-F57FC45D92E3.htm) (Official) | 2026-12-11 |
| Exporting one sheet per call with `Combine` on and `FileName` set writes exactly `<folder>\<FileName>.pdf`. | Inferred | From the two rows above. Whether Revit adds ".pdf" itself is Untested; Print Set checks both. | 2026-12-11 |
| Revit's PDF export writes view reference heads (callouts, sections, elevations) as /Link annotations with a GoTo action to a named destination `ViewDestination<id>`, where id is the target sheet's element id; every exported sheet page gets one such destination with /Fit (whole sheet). | Verified | Tested in Revit 2025: Jim's sample exports, 2026-12-12 (A101 = ViewDestination359502) | 2026-12-12 |
| A consultant's Revit export uses the same link format, with sheet ids from the consultant's model, so its `ViewDestination<id>` names don't match sheets in ours. | Inferred | Jim's own samples (2026-12-12); element ids are per model. No consultant sample checked. Print Set v0.6 re-points them to `Sheet <number>` when splitting. | 2026-12-12 |
| Revit's in-session Print/Export selection is `PrintManager.ViewSheetSetting.InSession` (an `InSessionViewSheetSet` with `Views`); it can't be stored in the model. | Verified (members) / Untested (writing it, and whether the Export PDF dialog shows it) | [ViewSheetSetting](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/e85ce148-ef47-7640-1864-6035b6773411.htm), [InSessionViewSheetSet](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/61a44d58-c862-5fb6-6a06-dd3d3abac585.htm) | 2026-12-12 |
| A named sheet set is saved by setting `CurrentViewSheetSet.Views` then `Save()` (existing set) or `SaveAs(name)` (new). | Inferred | [Revit API forum, 2015](https://forums.autodesk.com/t5/revit-api-forum/saving-viewsheetsetting-problem-insession-issue/m-p/5742059); run in a transaction here (Untested in 2025) | 2026-12-12 |
| `PostableCommand.ExportPDF` ("Creates PDF files") exists, so `UIApplication.PostCommand` can open Revit's Export PDF dialog; posted commands run after the current command ends. | Verified (member) / Inferred (timing) | [PostableCommand, 2025](https://rvtdocs.com/2025/f6ccdc1b-6ac3-9c49-d0bb-8a7d1877eab0) | 2026-12-12 |
| A link is written only when its target sheet is in the same export: single-sheet exports have the sheet's own destination but no links. | Verified | Tested in Revit 2025: Jim's samples, 2026-12-12 | 2026-12-12 |
| Revit writes a callout or elevation head's sheet number as real text even in a single-sheet export with no links; the page's user space is centred (crop box from about -1512,-1080). | Verified | Jim's A101 sample, read with pypdf 2026-12-16 | 2026-12-16 |
| Revit's links on elevation sheets come from level heads (L1, L2) that show no sheet number, so links from text can't recreate them. | Verified | Jim's combined sample, A201 page, 2026-12-16 | 2026-12-16 |
| PdfPig's word positions put the crop box's lower-left corner at 0,0 ("display space"). | Inferred | PdfPig 0.1.16 XML docs, `CropBox.GetVisibleBounds` and `OperationContextHelper.GetInitialMatrix` | 2026-12-16 |
| Saved PDF setups are `ExportPDFSettings` elements; `FindByName(doc, name)` and `GetOptions()` give their options. | Verified | Confirmed in Revit 2025 by Jim's test of Print Set v0.1.1, 2026-12-12. | 2026-12-11 |

## Sheets and revisions

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `ViewSheet.IsPlaceholder` marks placeholder sheets, which can't be printed or exported. | Untested | General API knowledge; check in a test model. | 2026-12-11 |
| `ViewSheet.GetAllRevisionIds()` lists every revision on a sheet (clouds plus additional revisions). `SHEET_CURRENT_REVISION` (and `_DATE`, `_DESCRIPTION`) give the current revision as the title block shows it. | Untested | General API knowledge; check against a sheet's Revisions on Sheet dialog. | 2026-12-11 |

## Sheet List schedules

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `ViewSchedule` has `GetCellText` (inherited from `TableView`), `IsTitleblockRevisionSchedule`, and `Definition` (the ScheduleDefinition, with `CategoryId`). | Verified | [Revit API: ViewSchedule](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/0dae24ba-5dcb-9a34-cccc-0cf8cc52bcd3.htm) (Official) | 2026-12-11 |
| `GetCellText(SectionType.Body, row, col)` returns the displayed text of the schedule body, in the schedule's sort and group order, with filters applied. | Untested | The overload's parameters weren't on the page read. Print Set falls back to `TableSectionData.GetCellText(row, col)`. | 2026-12-11 |

## Extensible Storage

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| A schema with one string field, public read/write, can hold a JSON string on `ProjectInformation` and be written from IronPython inside a transaction. | Untested | General API knowledge. On workshared models, Project Information must be editable by the user. | 2026-12-11 |

## Open questions

0. Whether `VIEWER_SHEET_NUMBER` on the reference heads in a view finds every sheet that view's links point to (Print Set's *referenced* link mode).

1. Whether `ExportPDFSettings.FindByName` and `GetOptions` exist and are named as above in 2025.
2. What `GetCellText` returns for header and group rows of a Sheet List schedule.
3. Whether PDFsharp 6.2.4 (net8.0) and Microsoft.Extensions.Logging.Abstractions 8.0.3 load beside Revit 2025's own assemblies.
4. Extensible Storage writes on a workshared or cloud model when someone else has Project Information borrowed.
