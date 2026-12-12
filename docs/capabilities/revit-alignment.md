# Revit alignment (measuring and moving elements in a view)

What Revit and its API offer for lining elements up: native align tools, element extents in a view, and moving elements, viewports, pinned and hosted elements. Written for Revit 2025; the API reference pages linked are the 2026 edition (the closest online), so re-check anything version-sensitive. First used by Super Align v0.1.

Status and source rules: see [README.md](README.md).

## 1. What Revit and add-ins already do

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| Revit 2025 aligns and distributes multiple tags, text or keynotes from the Modify tab's Multiple Align panel: Top, Middle, Bottom, Left, Center, Right, Distribute Vertically and Horizontally. | Verified | [Autodesk Help: Multiple Tags, Text and Keynotes](https://help.autodesk.com/cloudhelp/2025/ENU/Revit-DocumentPresent/files/GUID-69778A37-2DDC-4021-B7F0-ADAA6820E67F.htm) (Official) | 2026-12-11 |
| Multiple Align doesn't cover other categories such as walls or furniture; users have asked for it on Revit Ideas. | Verified | [Revit Ideas: Multiple alignment for all categories](https://forums.autodesk.com/t5/revit-ideas/multiple-alignment-for-all-categories/idi-p/13420913) (Community) | 2026-12-11 |
| The free Align add-in (BIM 42) aligns and distributes "every Revit element" by its bounding box. | Verified | [align-tag on GitHub](https://github.com/simonmoreau/align-tag) (Community) | 2026-12-11 |
| Whether Revit's Multiple Align commands can be called from the API is unknown. | Untested | | |

## 2. Extents in a view

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `Element.get_BoundingBox(view)` returns view-specific (for example cut) geometry's box, or the model box when the view box can't be worked out, or null. | Verified | [Element.BoundingBox](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/def2f9f2-b23a-bcea-43a3-e6de41b014c8.htm) (Official) | 2026-12-11 |
| That box is always aligned to the model's axes and may enclose more than is obvious (for example flip controls). | Verified | Same page | 2026-12-11 |
| So for a rotated element or a rotated view the box is too big; projecting the element's view geometry (`get_Geometry` with `Options.View`) onto `View.RightDirection` and `UpDirection` gives a tight box. | Inferred (from the two rows above); Super Align relies on it | | 2026-12-11 |
| A tag's box includes its leader. A known way to measure the head alone: free the leader end, move head and elbow onto it, commit, read the box, then roll back an enclosing `TransactionGroup` (a plain rollback didn't restore the tag). | Verified (community code on the Building Coder) | [The Building Coder: tag extents](https://jeremytammik.github.io/tbc/a/1958_detail_component.html) (Vendor staff blog) | 2026-12-11 |
| Switching a tag's `HasLeader` off (or `TextNote.RemoveLeaders`) inside a committed transaction, reading the box and rolling back the group leaves the tag head where it was and gives the head's box. | Untested (Super Align's simpler version of the row above) | | |

## 3. Viewports on sheets

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `Viewport.GetBoxOutline()` returns the viewport's outline on the sheet, without its label; it throws if the viewport isn't on a sheet. | Verified | [GetBoxOutline](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/034750ce-be6c-456b-7f3f-ee0ab5b5e2c0.htm) (Official) | 2026-12-11 |
| `Viewport.GetBoxCenter()` / `SetBoxCenter(point)` read and move the viewport by its outline's centre. | Verified | [SetBoxCenter](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/71734b96-6582-e6c5-674a-e6c092ced0f2.htm) (Official) | 2026-12-11 |
| `View.GetModelToProjectionTransforms()` and `Viewport.GetProjectionToSheetTransform()` (2023+) map a view's crop onto the sheet, for aligning by crop rather than outline. | Verified (forum solution, "seems to work") | [Revit API forum: align viewports by their crop box](https://forums.autodesk.com/t5/revit-api-forum/align-viewports-by-their-cropbox-using-new-api-methods/m-p/12394830) (Community) | 2026-12-11 |
| Matching viewport positions across sheets (by placement, or by model coordinates for plans) is what DiRoots ViewAligner does. | Verified | [ViewAligner docs](https://docs.dirootsone.diroots.com/docs/pages/ViewAligner/VA-ViewAligner.html) (Official, vendor) | 2026-12-11 |

## 4. Moving

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `ElementTransformUtils.MoveElement` throws `InvalidOperationException` when the element can't be moved, for example when it's pinned. | Verified | [MoveElement](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/aaddd413-01b0-2878-3f79-a281abb6d364.htm) (Official) | 2026-12-11 |
| Hosted families (doors, windows, face-based) only slide along their host, so a move across the host is partly lost. | Inferred; Super Align compares the location point before and after to count them | | 2026-12-11 |
| A placed group moves as one element; a member can't be moved on its own outside Edit Group. | Inferred (whole group); Untested (member). Super Align skips members | | |
| Moving a wall drags walls joined to it. | Inferred (same as Revit's Move) | | |
| `UIApplication.MainWindowExtents` is "the screen pixel coordinates of the Revit main window"; Super Align opens in its bottom-left corner. | Verified | [MainWindowExtents](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/1e99edf8-234b-b636-ce88-dde92a75e8a8.htm) (Official) | 2026-12-11 |
| `Selection.PickObject` works when called from an `ExternalEvent` raised by a modeless window. | Untested (Super Align's key object and line picks depend on it) | | |

## Open questions

1. Do Super Align's key object and line picks (`PickObject` from an ExternalEvent) work, and does Revit take focus from the palette for the pick?
2. Does switching leaders off inside a rolled-back transaction group give the tag head's box, with the head left where it was?
3. Does `get_Geometry(Options.View)` return drawn geometry for detail items, filled regions and model elements in sections and elevations, or do some fall back to the loose box?
4. On a sheet, does `View.Scale` throw, and do schedules and title blocks move with `MoveElement`?
