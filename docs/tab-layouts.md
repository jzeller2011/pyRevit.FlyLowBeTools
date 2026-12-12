# Tab Layouts (v0.1.1)

**Tabs panel → Tab Layouts → Save Layout / Load Layout.** Save the view tabs open in a project as a named layout, with how they're tiled and any floating windows, and open them again later. Revit's own *Tile Views* and *Tab Views* only tile everything or nothing; this puts each view back in its own tab group.

## What it does

**Save Layout**

1. Reads the tabs open in this project: which views, how they're split into tab groups (side by side or stacked, and how wide or tall each is), which tab is in front in each group, any views dragged out into floating windows (and where those windows are), the active view, and each view's zoom.
2. Asks for a name. Pick an existing name to replace that layout.

**Load Layout**

1. Lists this project's saved layouts, with the views in each (views deleted from the model since are marked). Delete a layout here too.
2. Options (remembered for next time):
   - **Close my open tabs** (default): this project's tabs that aren't in the layout are closed. Other open projects keep theirs.
   - **Keep my open tabs**: the layout's views are added and your other tabs go at the end of the first tab group.
   - **Restore zoom**: each view zooms back to the area it showed when saved.
3. **Load** opens the views, rebuilds the tab groups and floating windows, brings the saved active view to the front, then zooms.

Layouts are saved per project (by central model path for workshared models, so every local copy sees the same list) and per user, on this computer only, in `%APPDATA%\pyRevit\FlyLowBeTools\tab_layouts.json`. They depend on your monitors and how you work, so they don't go in the model.

## How it works, and what's unsupported

Revit's API can open, close and zoom views (supported) but has nothing for tab groups, tiling or floating windows. Revit draws those with the AvalonDock docking library, the same one pyRevit's tab colouring reads, so `dock.py` reads and rebuilds that library's layout model directly: it moves each tab into the right tab group, the same thing AvalonDock does when you drag a tab. **Autodesk doesn't support this**, so:

- If reading the tab groups fails on Save, the layout is saved as plain tabs and the message says so.
- If rebuilding fails on Load, the views are still opened, Revit's own **Tile Views** runs instead (when the layout had more than one tab group), and the message says so.
- A future Revit could change how tabs are drawn and break the exact rebuild, never the opening of views.

Tabs are matched to views by their title, only among this project's tabs (found the way pyRevit's tab colouring does it). A tab whose title fits two views equally is left out rather than risk a swap; Save lists any such tab.

## Limits in v0.1

- Tested in Revit 2025 on 2026-12-04 (every step under "Testing" passed). Mixed-DPI monitors not checked.
- A floating window that holds tiled tab groups of its own comes back as one tab group in that window.
- A sheet with an activated viewport is saved as the viewport's view (Revit's API reports it that way).
- 3D views get their zoom area back, not their orbit.
- Other open projects' tabs aren't saved or closed. If a layout's tab groups also held another project's tabs, those end up in the first tab group.

## Testing (in Revit 2025)

1. Open a project with a few views. Tile them into two or three tab groups (drag tabs to the edges), put two tabs in one group, and drag one view out into a floating window. Zoom somewhere specific in each.
2. **Save Layout** → name it. The summary should count the views, tab groups and floating window. Any "couldn't be matched" tab: note its title.
3. Close everything but one view (or Tab Views), then **Load Layout** with *Close my open tabs*. Check groups, sizes, which tab is in front, the floating window's place, the active view, the zoom.
4. Repeat with *Keep my open tabs*.
5. Open a second project, save a layout there; check each project only lists its own.
6. Delete a view that's in a layout, then load it: the message should name the missing view.
7. If anything goes wrong, the message's details (expand it) hold the error; pyRevit's output window shows more with debug on.

## Code

| File | What |
| --- | --- |
| `FlyLowBeTools.tab/Tabs.panel/Tab Layouts.pulldown/` | The pulldown and its two buttons |
| `lib/flylow_tablayouts/layout.py` | Layout data, pruning missing views, matching tabs to views, names (pure Python, tested) |
| `lib/flylow_tablayouts/store.py` | The per-user JSON file (pure Python, tested) |
| `lib/flylow_tablayouts/hints.py` | Window text and the load report (pure Python, tested) |
| `lib/flylow_tablayouts/revit.py` | Open, close, zoom views and Tile Views fallback (Revit API) |
| `lib/flylow_tablayouts/dock.py` | Reads and rebuilds tab groups and floating windows (AvalonDock, unsupported) |
| `lib/flylow_tablayouts/save_window.*`, `load_window.*` | The windows |
| `lib/flylow_tablayouts/app.py` | Entry points |
| `dev/make_tab_layouts_icons.py` | Icon generator |
| `tests/tab_layouts/` | Tests |

API facts and what's still untested: [capabilities/revit-view-windows.md](capabilities/revit-view-windows.md).
