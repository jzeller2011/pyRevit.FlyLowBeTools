# Revit schedules

What the Revit API can do with schedules: their fields, filters and area schemes, and how to read which elements a schedule lists. Written for Revit 2025; the API reference pages linked are the 2026 edition (the closest online). First used by Schedule Master v3.0.0 (QA/QC side pane).

Status and source rules: see [README.md](README.md).

## 1. Fields

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `ScheduleDefinition.GetSchedulableFields()` returns every non-calculated, non-combined field that could be added to the schedule, as `SchedulableField` objects. | Verified | [GetSchedulableFields](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/66f9648b-dd64-6ff5-ef89-4f1d6b5c4a23.htm) (Official) | 2026-12-03 |
| `SchedulableField.GetName(doc)` gives the field's name. | Verified | [SchedulableField.GetName](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/b217ab1e-3027-c5a1-10dc-49912b313562.htm) (Official) | 2026-12-03 |
| `GetSchedulableFields()` returns more fields than Revit's Fields dialog shows: it includes shared and project parameters, which the dialog adds separately. The post's sample treats a negative `ParameterId` as a built-in field (its prose says the opposite, so the sign is from the code). | Verified | [Building Coder: GetSchedulableFields returns more fields than UI](https://blog.autodesk.io/revitapi-scheduledefinitiongetschedulablefields-returns-more-fields-than-ui/) (Vendor staff) | 2026-12-03 |
| In practice it returns every project and shared parameter in the model whatever category it's bound to (an area schedule offered "Window Frame Width" and four "Width"s). Confirmed in Revit 2025 on 2026-12-03 by Aaron's live run. Schedule Master 3.1.1 keeps built-ins, parameters bound to the schedule's category (`doc.ParameterBindings`), and parameters the listed elements or their types actually have. | Verified (live) | Aaron's live run | 2026-12-03 |
| A schedule can filter on a field it doesn't display, by marking that field hidden (`ScheduleField.IsHidden`). | Verified | [ScheduleFilter class remarks](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/a5dfec9f-1efd-b507-d079-eabcbf5032f8.htm) (Official) | 2026-12-03 |

## 2. Filters

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| A schedule filter is a condition an element must meet to appear; every filter must be met. | Verified | [ScheduleFilter class](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/a5dfec9f-1efd-b507-d079-eabcbf5032f8.htm) (Official) | 2026-12-03 |
| `ScheduleFilter` exposes `FieldId`, `FilterType`, `IsStringValue` / `IsIntegerValue` / `IsDoubleValue` / `IsElementIdValue` / `IsNullValue` and the matching `Get...Value()` methods. | Verified | Same page | 2026-12-03 |
| `ScheduleDefinition.SetFilters(IList<ScheduleFilter>)` replaces all of a schedule's filters; at most 8. | Verified | [SetFilters](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/db0674e3-8d0d-9753-2938-652e1f7f46cb.htm) (Official) | 2026-12-03 |
| After `SetFilters` and `doc.Regenerate()` inside a transaction, `FilteredElementCollector(doc, schedule.Id)` returns the elements the schedule would list with those filters. | Untested (Schedule Master 3.0.0's filter pane depends on it) | | |
| Changing a schedule's filters inside a transaction that's rolled back leaves no trace and no undo step, even when someone else owns the schedule in a workshared model. | Inferred (rollback discards changes; worksharing checks happen at commit) | | |
| `ScheduleFilter` objects from `GetFilters()` stay usable after `SetFilters` replaces the schedule's filters, so they can be put back in another `SetFilters` call. | Untested | | |

## 3. Area schedules

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| A schedule of the Areas category lists areas of one area scheme only; `ScheduleDefinition.AreaSchemeId` (read-only) says which. Area key schedules apply to every scheme and have no scheme. | Verified | [AreaSchemeId](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/9f7b2f19-1b20-fa58-72b8-0331bd8bb7bc.htm) (Official) | 2026-12-03 |
| What `AreaSchemeId` returns for a schedule that isn't of areas isn't documented. Schedule Master only reads it for Areas schedules. | Verified (absent from the page) | Same page | 2026-12-03 |
| Parameter values on an area can be written whatever its scheme; schedules of each scheme pick up their own areas. | Inferred (parameters live on the element, not the schedule) | | 2026-12-03 |

## 4. Editing values by type (Schedule Master 3.2.0)

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| An element's workset is changed by setting the built-in parameter `ELEM_PARTITION_PARAM` to the workset's id as an integer (`param.Set(workset.Id.IntegerValue)`) inside a transaction. `Element.WorksetId` itself is read-only. | Verified | [Building Coder: Change Element Workset](https://jeremytammik.github.io/tbc/a/0890_change_workset.htm) (Vendor staff) | 2026-12-07 |
| The parameter stores an integer while Revit (and `AsValueString()`) shows the workset's name. Schedule Master 3.1.1 wrote the name back as a whole number, hence "is not a whole number". | Verified (live, Aaron's bug report) | Bug report, 2026-12-07 | 2026-12-07 |
| `FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset)` lists the model's user worksets, the ones Revit's own schedule offers. | Verified | [FilteredWorksetCollector.OfKind](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/98be6e5a-6238-c2bd-0fb5-aab53ab6d582.htm) (Official) | 2026-12-07 |
| Some elements' workset parameter is read-only (a forum report for grids in Revit 2024). `param.IsReadOnly` covers it; Schedule Master locks those cells. | Verified (report) | [Revit API forum: setting ELEM_PARTITION_PARAM in 2024](https://forums.autodesk.com/t5/revit-api-forum/issue-with-setting-elem-partition-param-in-revit-2024-api/m-p/12967569) | 2026-12-07 |
| Phase Created / Phase Demolished, Level and Material parameters store an `ElementId` and are set with `param.Set(ElementId)`. | Inferred (standard `Parameter.Set(ElementId)` overload for ElementId storage) | | 2026-12-07 |
| A material parameter's data type is `SpecTypeId.Reference.Material`; Revit shows an empty one as "<By Category>". | Inferred | | 2026-12-07 |
| Revit's schedule offers a dropdown for list values (workset, phase, level) and only keeps values from the list; text fields offer values already used in the column and accept new text. | Verified (Aaron, in Revit) | Aaron, 2026-12-07 | 2026-12-07 |
| There is no general API to list an integer enumeration's options (a wall's Function and similar); Schedule Master offers the names already used in the column. | Inferred | | 2026-12-07 |

## Open questions

1. Does the schedule collector reflect `SetFilters` inside the transaction after `doc.Regenerate()`? If not, Schedule Master's filter pane shows the wrong rows when a filter is off.
2. In a workshared model, can a schedule owned by someone else have its filters changed inside a rolled-back transaction, or does `SetFilters` throw?
3. Can the `ScheduleFilter` objects read before `SetFilters` be reused after it?
