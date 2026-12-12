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

## 5. Material takeoffs (MatList v0.1)

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `ViewSchedule.CreateMaterialTakeoff(doc, ElementId.InvalidElementId)` makes a multi-category material takeoff. | Verified | [CreateMaterialTakeoff](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/f9d4a1d9-a8fb-5d21-e719-c7ea11c53897.htm) (Official) | 2026-12-09 |
| Each takeoff row (before grouping) is one element and material pair, so it lists only materials of elements in the model. | Verified (the pair rule); "only placed elements" Inferred from it | Same page | 2026-12-09 |
| In a takeoff, `ScheduleFieldType.Material` fields are parameters of the row's material (Material: Name is `MATERIAL_NAME`). | Verified (field type); the parameter id Inferred | [ScheduleFieldType](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/9888db7d-00d0-4fd7-a1a9-cdd1fb5fce16.htm) (Official) | 2026-12-09 |
| With `IsItemized` false, rows that match on every sort/group field share one row. | Verified | [Working with ViewSchedule](https://help.autodesk.com/cloudhelp/2017/ENU/Revit-API/files/GUID-F66DF1E1-7EF2-4CD5-AA3F-9DEA7D92DC49.htm) (Official) | 2026-12-09 |
| The body rows can be read with `GetCellText` inside the transaction after `doc.Regenerate()`, then the transaction rolled back. | Untested (Schedule Master reads schedules inside rolled-back transactions; MatList ignores any row that isn't a material name) | | 2026-12-09 |

## 6. Making schedules (Schedule Master 3.4.0 Builder)

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `ViewSchedule.CreateSchedule(doc, categoryId)` makes a regular schedule; it needs an open transaction, throws `ArgumentException` for a category that can't be scheduled, and for Areas without an area scheme. `InvalidElementId` makes a multi-category schedule. | Verified | [CreateSchedule(Document, ElementId)](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/1ecd67b8-3b02-df2e-9b85-f8254aebf570.htm) (Official) | 2026-12-09 |
| `ViewSchedule.IsValidCategoryForSchedule(categoryId)` says whether a category can have a regular schedule. | Verified | [IsValidCategoryForSchedule](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/6998c7b9-a44d-9b8e-839e-fb1d23ae26d1.htm) (Official) | 2026-12-09 |
| `ScheduleFilter` has constructors for (field id, type) and (field id, type, value) with an `ElementId`, `Double`, `Int32` or `String` value. | Verified | [ScheduleFilter class](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/a5dfec9f-1efd-b507-d079-eabcbf5032f8.htm) (Official) | 2026-12-09 |
| Only some fields take value filters (Equal ... LessThanOrEqual), and Workset, Family, Type fields take only Equal / NotEqual (`ScheduleDefinition.CanFilterByValue`). | Verified | [CanFilterByValue](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/5732ee93-4f05-7d0f-f566-2de13efec6fd.htm) (Official) | 2026-12-09 |
| Fields are added with `ScheduleDefinition.AddField(SchedulableField)` and filters with `AddFilter(ScheduleFilter)`. | Verified | [Creating a Schedule](https://help.autodesk.com/cloudhelp/2015/ENU/Revit-API/files/GUID-7DB8EEA6-2C4A-4BC3-A783-1C85B6776D53.htm), [Applying Filters](https://help.autodesk.com/cloudhelp/2018/CHT/Revit-API/files/GUID-A2686090-69D5-48D3-8DF9-0AC4CC4067A5.htm) (Official) | 2026-12-09 |
| `UIDocument.RequestViewChange(view)` switches the active view after the API call returns; usable from an ExternalEvent, not while the document is modifiable or has an open transaction. | Verified | [RequestViewChange](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/a2e920d4-2849-282e-c25f-40a4d2cbef2d.htm) (Official) | 2026-12-09 |
| A schedule created and its `GetSchedulableFields()` read inside a transaction that's then rolled back leaves nothing in the model and no undo step, also in workshared models. | Inferred (rollback discards changes) | | 2026-12-09 |
| `FilteredElementCollector(doc).OfCategoryId(id).WhereElementIsNotElementType()` lists the same elements a schedule of that category would (before filters). | Inferred (a schedule can leave out some elements, e.g. nested or in-place ones; Builder may show a few more) | | 2026-12-09 |
| Revit's schedule string filters ignore case. | Untested (Builder's own filters ignore case) | | 2026-12-09 |
| Sort order is added with `ScheduleDefinition.AddSortGroupField(ScheduleSortGroupField)`; a `ScheduleSortGroupField` takes a field id and a `ScheduleSortOrder` (Ascending / Descending). A hidden field can be a sort field. | Verified (hidden-field sort: Inferred, as in Revit's own Sorting/Grouping tab) | [AddSortGroupField](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/dec080e9-104d-1e1b-b436-b9d60a322815.htm), [ScheduleSortGroupField](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/526680eb-ea68-35a7-b0c5-d63459fac04d.htm) (Official) | 2026-12-10 |
| Builder sorts like Revit: numbers and lengths by value, text "naturally" (Level 2 before Level 10), blanks first. | Inferred (Revit's exact text collation isn't documented) | | 2026-12-10 |

## Open questions

1. Does the schedule collector reflect `SetFilters` inside the transaction after `doc.Regenerate()`? If not, Schedule Master's filter pane shows the wrong rows when a filter is off.
2. In a workshared model, can a schedule owned by someone else have its filters changed inside a rolled-back transaction, or does `SetFilters` throw?
3. Can the `ScheduleFilter` objects read before `SetFilters` be reused after it?
