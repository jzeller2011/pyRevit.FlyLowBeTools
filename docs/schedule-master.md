# Schedule Master

A pyRevit tool that opens a Revit schedule in an Excel-style grid beside the model, for editing and for QA/QC: see what a schedule leaves out, add any parameter as a column, and fix the elements so they join the schedule, without ever changing the schedule itself. You can paste ranges from Excel, fill down, delete rows, undo, then review and save everything as **one Revit undo step**. It works in workshared models: it saves what it can and explains anything it skips.

Targets Revit 2025, pyRevit 6.4, IronPython 2.7. Version 3.6.1. It was called Schedule Editor up to v1.2.0.

## Install

Schedule Master ships as part of the FlyLowBeTools extension (see the repo README). It's the `FlyLowBeTools.tab/Schedules.panel/Schedule Master.pushbutton` folder, which contains its own `schedule_master` package. To use it in another extension, copy that one folder into a panel there.

Then click pyRevit → **Reload**. After updating the files, always reload, because pyRevit keeps the tool's code in memory while Revit runs.

Upgrading from Schedule Editor: pulling the repo replaces the old button. The remembered window size resets once, because pyRevit stores settings under the tool's name.

## Use

1. Click **Schedule Master**. It opens on the active schedule, or one selected in the Project Browser, or else the schedule you had open last time. From then on only the dropdown changes the schedule (click one to open it; the search box filters the list). Switching views in Revit never changes it.
2. Edit in the grid:
   - Type to replace a cell, or press F2 to edit it. Each cell edits the way Revit's own schedule does (see **Cell editors** below).
   - Ctrl+C / Ctrl+V copies and pastes, including to and from Excel.
   - Ctrl+D fills down and Ctrl+R fills right. You can also drag the small square at the bottom-right corner of the selection, as in Excel. It follows Excel's series rules:
     - Text ending in a number counts up: `D-101` → D-102, D-103. Leading zeros are kept.
     - Two or more cells with a steady step continue it: 10, 15 → 20, 25.
     - A single plain number copies.
     - Anything else repeats.
     - Dragging up or left counts down.
     - Hold **Ctrl** as you release to switch between copy and series.
   - **Delete on cells** clears text cells.
   - **Delete on whole rows** marks those elements for deletion. Click a row header to select a row (Shift- or Ctrl-click for more). Marked rows are struck through and locked. Press Delete again, or Ctrl+Z, to restore them. Nothing is deleted until you save.
   - Ctrl+Z / Ctrl+Y undo and redo, edits and deletion marks alike.
3. Click **Save & Update** (Ctrl+S). The review lists every change, deletion, conflict and skip before anything is written. If Revit would delete other elements along with the marked rows (a wall's doors, a door's tags), a warning names them first.
4. Saved cells lose their tint. Deleted rows disappear (the grid reloads, keeping your other unsaved edits). Skipped cells stay orange and skipped deletions stay struck through; hover over one to see why.

The bottom-left corner of the window always shows the keys for what you have selected (for example, `Del delete rows · Ctrl+Z undo` when whole rows are selected). Hover the **?** beside it for the full list.

### QA/QC: the side pane

The pane on the left has four groups, top to bottom: **In schedule**, **Hidden in schedule**, **Filters** and **Not shown** (Builder adds **Sort**). Click a group's heading (with the ▾ / ▸ arrow) to fold or unfold it; the tool remembers which ones you folded. Nothing in it ever changes the Revit schedule: its fields, filters, sorting and formatting stay as they are. Ticking a parameter never moves it: its group depends only on the schedule.

Each group sits in its own panel with a thin coloured left edge, so you can find where one ends and the next starts at a glance: blue for In schedule, slate for Hidden in schedule, amber for Filters, gray for Not shown. The heading is small uppercase text with the group's count on the right (for example *2 of 3 on*), and a divider line separates it from the items. An empty group shrinks to its heading line, such as *FILTERS  none*. Parameters under Not shown are dimmer until you tick one. The edge colours only mark the groups; they never mean a state.

- **In schedule**: the schedule's visible fields, in the order the grid shows them. Start ticked; untick to hide a column here. Drag a field up or down (by its ≡ grip or anywhere on the row) to move that column; the grid follows, the same as dragging its header there. The row under the mouse also shows ▲ ▼ arrows, and **Alt+Up / Alt+Down** moves the selected field from the keyboard. The new order lasts while the window is open and never changes the Revit schedule.
- **Hidden in schedule**: the fields the schedule hides, often the ones it filters on. Start unticked; tick one to see it as a column. The schedule keeps it hidden. The group doesn't show when there are none.
- **Not shown**: every other instance and type parameter this schedule can show, by name, with a search box. Only parameters of the schedule's category are listed (built-in ones, project or shared parameters bound to the category, and family parameters the elements have), each name once. Tick one to add it as a *tool only* column. It lives only in Schedule Master and is never added to the schedule, but you can edit and save its values. It stays in its place in the list, ticked.
- Columns that aren't in the schedule have italic headers.

**Filters** lists the schedule's own filters, all on when it opens. Untick one to also show the elements it leaves out. Those rows get a teal tint and **In schedule: No**; hover one to see which filter drops it. Edit them like any other row.

**Save & Update** only writes values to elements. An element joins the schedule by itself once its values pass the schedule's filters, and its In schedule flag turns to Yes after the save. For example: a schedule filters on *Is Unit? = Yes*. Untick that filter, tick *Is Unit?* under Hidden in schedule, set it to Yes on the missing areas, and save. They appear in the schedule.

Turning a filter back on hides the rows it drops. If you have unsaved edits, the tool asks first, because edits on those rows are discarded.

### All areas (every scheme)

When an area schedule is open, the dropdown also offers **All areas (every scheme)**. It shows every area in the model across all area schemes in one grid, with an *Area scheme* column, and you can edit and save any of them. A Revit area schedule only ever lists one scheme, so areas from other schemes show In schedule: No. The filter pane is empty here. If an area doesn't have a parameter, its cell is locked and says so. Pick the schedule again in the dropdown to go back.

## Builder: every element of a category, no schedule needed

The switch at the top of the window picks the mode: **Revit schedules** (everything above) or **Builder**. Builder lets you QA/QC a category the project has no schedule for, such as every architectural column, without making one. It has two dropdowns:

- **Category** (where the schedule dropdown is in the other mode): every category a schedule can be made for, with how many elements this model has, empty ones included. Type to narrow it and click one: the grid lists every element of that category. It starts with Family and Type, a level parameter, Mark and Comments, when the category has them.
- **Workspace** (top bar, Builder only, optional): every saved workspace, whatever its category. A workspace is a category plus the columns and filters you set up. Click one to open it. It's the main way to switch between different QA/QC checks. You never need one just to look at a category.

Then:

1. Pick the columns in the pane. Its groups read **Columns** and **Not shown** (with search). Tick a parameter under Not shown and it moves up to Columns, at the end; untick one under Columns and it goes back to Not shown. Move columns by dragging a field in the pane or a header in the grid (or the ▲ ▼ arrows on the row under the mouse, or Alt+Up / Alt+Down).
2. **Filters** in Builder are Schedule Master's own: pick a parameter, a condition (equals, contains, begins with, is greater than, has a value...) and a value, then **Add** (or Enter). Untick one to see the rows it hides, or remove it with ✕. They only change which rows show. Lengths are read in the project's units, list values (a level) by name, Yes/No as Yes or No, and text ignoring case.
3. **Sort**, like Revit's Sorting/Grouping tab: pick a parameter and **Add**. Rows sort by the first field, then the next. Click **Ascending** / **Descending** to flip one, ▲ ▼ to change which sorts first, ✕ to remove it. With no sort, rows sort by the first three columns. Numbers and lengths sort by value and text in natural order (Level 2 before Level 10). Clicking a grid header still sorts the grid for a quick look.
4. Edit, delete rows and **Save & Update** exactly as in schedule mode: one reviewed Revit undo step.
5. **Save workspace** names and saves what's on screen (category, columns and their order, filters, sort). Workspaces are yours: they live in `%APPDATA%\pyRevit\FlyLowBeTools\schedule_master_views.json`, work in every project, and are never stored in the model. In the Workspace list, select one and press **Delete** to delete it. In another project, parameters are matched by built-in id, shared parameter GUID, or name; any the model doesn't have are named in the banner.
6. **Make Revit schedule** (optional) creates a real schedule from the columns that are shown, the filters that are on and the sort order, and opens it. Only when pressed. Parameters used only by a filter or a sort are added as hidden fields. A filter Revit won't take (more than 8, or a condition the field doesn't support) is left out and named in the banner. An Areas schedule lists one area scheme, so it uses the model's first scheme and says which.

One click opens an entry in any of the dropdowns (schedules, categories, workspaces).

Switching modes keeps where you were: going back to Revit schedules reopens the schedule you left, and Builder reopens what you had open. Unsaved edits are discarded when you switch (the tool asks first).

**Type parameters** are marked in both modes: a small bold **TYPE** badge in the column header and the same **TYPE** tag in the pane (muted, not a new colour: every colour in the window already means something). Editing a type value changes every instance of that type in the model, not just the row.

In Builder, rows are always itemized (one per element). Areas list every area in every scheme.

### Itemize every instance

The **Itemize every instance** checkbox starts out matching the schedule's own Revit setting.

- **On:** one row per element.
- **Off:** elements that share every sort/group value share one row, as Revit shows them. The row header shows how many elements a row holds, and a Count column shows the same number. Cells whose elements differ show `<varies>`.
  - Typing or pasting into a shared row writes that value to every element in it.
  - Copying or filling from a `<varies>` cell is skipped, so it never writes the placeholder.
  - Deleting a shared row marks every element in it.
  - Elements locked inside a shared row (read-only, in a model group) are left unchanged; the tooltip says how many.

The checkbox only changes the editor's view; the Revit schedule keeps its own setting. Your edits are kept when you switch back and forth.

Other controls:

- **Search rows** narrows the grid to rows containing the text, without changing the model.
- **Refresh** (F5) reloads values from the model and keeps your unsaved edits and deletion marks.
- **Show in Revit** selects and zooms to the elements of the selected rows in Revit. Double-clicking a row header does the same for one row.
- **Delete rows** marks the selected rows' elements for deletion (the same as Delete on whole rows); it reads **Restore rows** when they are already marked.
- Click a column header to sort the grid by it (again to reverse). Drag a header to move the column.
- The status bar shows how many cells and rows are selected, how many rows the filters hide and how many match the search. An empty grid says why and what to do.
- The window reopens where you closed it (and at that size, maximised or not). If that spot isn't on a connected monitor any more, it opens centred.

### Cell editors

Each column edits the way the same column does in Revit's schedule, with the grid's copy, paste, fill and undo on top.

- **Pick from a list** (Workset, Phase Created / Demolished, Level parameters, Material parameters): a dropdown of what exists in the model. Type to jump to a name. Only names on the list are accepted: typing anything else reverts to the original value, as in Revit, and the status bar says why. Pasted or filled names are matched to the list too (ignoring case and extra spaces); a name that isn't on it turns the cell **red** with the reason, and it is never saved. Fix it or press Ctrl+Z.
  - A list value copies by its name, so pasting a level into a text column gives the level's name, never an id number.
  - Fill never counts up through a list: `Level 1` dragged down stays `Level 1`.
  - Integer parameters that Revit shows as names (for example a wall's Function) offer the names already used in that column.
- **Yes/No:** a checkbox. Click it to tick or untick, or select Yes/No cells and press **Space** to tick them all (Space again unticks). Fill, paste (Yes/No, Y/N, 1/0, True/False) and multi-cell edits work as before. A grouped row whose elements differ shows the in-between box; clicking it ticks them all.
- **Text** (Comments, Mark...): type anything, or open the dropdown (Alt+Down) to pick a value already used in the column.
- **Numbers and lengths:** typed, and read in the project's units (see **Lengths** below).

**Cell colours:** blue = edited · grey = locked (still readable; hover for the reason) · teal = not in the Revit schedule (filtered out, another area scheme, or edited out of it by a save; still editable). Calculated and related-element columns (formulas, Room fields) show the values the schedule displays, wherever a row can be matched to its element without doubt · purple = owned by someone else · red = invalid · amber = conflict (the model changed since you edited) · orange = skipped at the last save · muted red, struck through = marked for deletion.

**Lengths:** type them as you would in Revit (`3'-6"`, `42"`, `1067 mm`). A bare number is read in project units: `42` means 42 feet, just as in Revit. The review flags any length that changes by more than 10×.

**Type parameters:** editing a type value changes every row of that type, and every instance of the type in the model.

## Safety

- Nothing is written until you confirm the review. A save is one Revit undo step, so one Ctrl+Z in Revit undoes all of it, deletions included.
- Deleting skips pinned elements and members of model groups; unpin or edit the group in Revit first. The review counts anything else Revit deletes with the marked rows.
- In workshared models, edited elements are checked out (borrowed) at save time. Anything owned by someone else, or changed in central, is skipped with a reason. After large saves the tool suggests Synchronize with Central, but it never syncs on its own.
- If Revit rejects one element (for example, a Room offset error), only that element is skipped. The rest are still saved.
- The tool only writes to the document it opened on. If you switch to another document, editing pauses.

## If something goes wrong

Errors appear in the yellow banner. Full details go to the pyRevit output window. Copy the banner text, or the output window text, into the conversation and we'll fix it.

## Development

The code is split in two:

- **Pure Python** (`config`, `values`, `choices`, `clipboard`, `series`, `table_model`, `hints`, `review_text`, `qa`, `builder`) imports no .NET and is tested with pytest under CPython 3.
- **Revit and UI** (`revit_*` including `revit_choices` and `revit_builder`, `bridge`, `doc_watch`, `ui/`) only runs inside Revit.

### How Builder reads a category

`revit_builder.read_builder` lists the category's elements with a `FilteredElementCollector`, not through a schedule. The parameters it offers come from a temporary schedule of the category (`ViewSchedule.CreateSchedule`), made and rolled back in one transaction, so the list matches what Revit's schedule offers and Make Revit schedule can add each one. The tool's filters run in Python on the values read (`builder.passes`).

Run the tests (from the repo root) and regenerate the icons with:

```bash
pip install -r requirements-dev.txt
```

```bash
python3 -m pytest
```

```bash
python3 dev/make_schedule_master_icon.py
```

### How the filter pane works

With a filter off, the tool asks Revit itself which elements the schedule would list: inside a transaction that is always rolled back, it replaces the schedule's filters (`ScheduleDefinition.SetFilters`), reads the schedule's element list, then undoes it. It does this once with the filters still on, and once per filter that's off (with only that filter) to tell which filter drops which element. Nothing is committed, so there's no undo step and the schedule never changes. See [docs/capabilities/revit-schedules.md](capabilities/revit-schedules.md).

## Known limits (v1)

- Key schedules, sheet and view lists, material takeoffs and other special schedules are not listed.
- Element references other than Phase, Level and Material (a host, a family type, a room) are read-only, as are calculated fields and fields from related elements (Room, host).
- Integer enumerations (a wall's Function...) only offer values already used in the column.
- With a filter off, calculated and related-element columns can't show values for rows the schedule doesn't list (they show `(calculated)` or the related value).
- The parameter pane lists instance and type parameters only (not Room, host or other related-element fields).
- Tool-only columns and filter switches reset when you switch to another schedule.
- Builder: one category per workspace (no multi-category), no sorting or grouping options, and its filters can't use calculated or related-element fields.
- Linked-model elements are not shown.
- Closing the window or switching schedules with unsaved edits offers discard or cancel; save first if you want to keep them.
- With Itemize off, rows group by the text of the schedule's sort/group fields. Hidden sort fields that read from a related element (Room, host) don't take part, so grouping can differ slightly from Revit's in that case.
- In a one-column schedule, selecting a cell selects the whole row, so Delete marks the row rather than clearing the cell.
