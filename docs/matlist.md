# MatList (v0.1.1)

**Materials panel → MatList.** A panel that stays open beside the model with every material name in it, so a name can be copied and pasted straight into a material parameter without opening the Material Browser. It replaces keeping a text file of material names open on the side. Personal-use version: whole numbers are kept for versions that are ready to share.

## What it does

- **Three lists**, each with a header that hides or shows it:
  - **Favorites:** names you've starred. Saved by name in your pyRevit settings, so they follow you to every project. A favourite the current model doesn't have stays listed, greyed, marked "Not in this model".
  - **Used in model:** materials on placed elements only.
  - **Loaded but unused:** everything else in the model, mostly materials that came in with families that were loaded but never placed. Starts collapsed.
- **Click a name to copy it.** The status line says what was copied. Click the star to star or unstar (a starred name also stays in its own list).
- **Search:** type anywhere in the panel. Several words match in any order ("oak vert" finds "Casework - Oak Vertical"). The first match is highlighted so Enter copies it.
- **Preview:** each row has a small swatch, and the highlighted material shows larger under the lists. It's the image linked in the appearance (Generic **Image**, or the colour map of an Advanced appearance), shown flat, not Revit's rendered cube or sphere. With no image, or a broken link, it shows the material's colour and says so.
- **Refresh** (or F5) scans again. It also scans when you click the button with the panel already open, and when you come back to the panel with another model active. It doesn't follow every change live.

## Keys

The "?" beside the hint line lists them: Up/Down move, Enter or Ctrl+C copy, Ctrl+D star, Esc clears the search (and closes the panel when the search is empty), F5 refreshes.

Which lists are open or folded is remembered. An open list with nothing in it says why and what to do.

## How "used" is worked out

MatList makes a temporary multi-category **Material Takeoff** with one field, Material: Name, not itemized, reads its rows and rolls the transaction back, so the model and the undo list are untouched. A takeoff has one row per element and material pair, so materials that only live inside loaded but unplaced families never show up. Painted faces count.

If the takeoff can't run (a read-only model, a family document), it falls back to asking each element for its materials, and the status line says so.

## Where an image is looked for

The stored path first; then, for a relative or moved path, the Autodesk material library (`Common Files\Autodesk Shared\Materials\Textures`) and each folder in Options → Rendering → **Additional render appearance paths** (read from your Revit.ini). Same order as Revit.

## Limits in v0.1

- Elements in linked models don't count as "used".
- The list is a snapshot: placing or deleting things doesn't update it until Refresh.

## Code

| File | What |
| --- | --- |
| `FlyLowBeTools.tab/Materials.panel/MatList.pushbutton/` | The button (persistent engine, for the modeless panel) |
| `lib/flylow_matlist/lists.py` | Used/unused split, favourites, search, sorting (pure Python, tested) |
| `lib/flylow_matlist/textures.py` | Which texture slot is the colour image, and finding its file (pure Python, tested) |
| `lib/flylow_matlist/hints.py` | Hint line, "?" list and status text (pure Python, tested) |
| `lib/flylow_matlist/revit.py` | Material scan, the rolled-back takeoff, reading the appearance's image path |
| `lib/flylow_matlist/window.py`, `window.xaml` | The panel; images load on a background thread |
| `lib/flylow_matlist/app.py` | One panel per session, ExternalEvent for Refresh |
| `dev/make_matlist_icon.py` | Icon: a list of swatches (full, half, empty) with name lines |
