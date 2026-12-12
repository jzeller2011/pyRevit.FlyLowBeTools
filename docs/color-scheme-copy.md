# ColorSchemeCopy (v0.1.1)

**Areas panel → ColorSchemeCopy.** Copies a colour scheme from one area scheme, Rooms or Spaces to any number of others, which Revit's Edit Color Scheme dialog can't do. Personal-use version: whole numbers are kept for versions that are ready to share.

## What it does

1. **Copy from:** pick the category (as Revit lists it: *Areas (Rentable)*, *Rooms*, *Spaces*) and one of its colour schemes. It opens on the scheme the active view shows, when there is one. The line under it shows the legend title, the Color By parameter and how many entries it has.
2. **Copy to:** the scheme name (starts as the source's) and a tick box for every Areas, Rooms and Spaces category. Each row says what will happen there:
   - *updates "name"*: that category already has a scheme with this name; it gets rewritten.
   - *new scheme*: an existing scheme there is duplicated under this name, then rewritten (Revit can't move a scheme between categories, so that's the only way in).
   - *the source* / *no colour scheme yet*: can't be ticked.
3. **Mode:**
   - **Replace** (default): each target ends up with exactly the source's entries, in the source's order.
   - **Merge**: adds the values a target is missing and gives values both have the source's colour, pattern and visibility. Nothing is removed.
4. **Copy.** Every target is copied in its own step, so one failure doesn't stop the rest, and the whole run is one Ctrl+Z.

What's copied: the legend title, the Color By parameter, "Include elements from links", and each entry's value, colour, fill pattern, visibility and caption. Entries that aren't in use copy too, so the full legend arrives before those areas or rooms exist.

## Things Revit decides

- **Values in use stay.** Revit always lists a value some element has, and won't remove its entry. So Replace keeps those (at the end, colours unchanged unless the source has the value too) and the report counts them as "in use kept".
- **Across categories** (a Rooms legend onto an area scheme, say) works when the Color By parameter exists on both sides. Name and Department do. If a target doesn't have it, the tool lists it before changing anything and asks whether to go ahead with the others.
- Changing a target's Color By parameter clears its entries first (Revit does that), then the source's are written.

## Limits in v0.1

- By value schemes only. A By range source can't be copied, and an existing By range target is skipped.
- Areas, Rooms and Spaces only (not Ducts, Pipes or HVAC Zones).
- A category with no colour scheme at all can't take a copy: open Edit Color Scheme on it once so Revit makes one, then run again.
- Workshared: a target scheme someone else is editing is skipped and named in the report.

## Code

| File | What |
| --- | --- |
| `FlyLowBeTools.tab/Areas.panel/ColorSchemeCopy.pushbutton/` | The button |
| `lib/flylow_colorscheme/entries.py` | Replace and Merge: which entries a target ends with (pure Python, tested) |
| `lib/flylow_colorscheme/groups.py` | Categories, target decisions, name check, Color By matching (pure Python, tested) |
| `lib/flylow_colorscheme/hints.py` | Window text and the report (pure Python, tested) |
| `lib/flylow_colorscheme/revit.py` | Reads and writes schemes through `ColorFillScheme` |
| `lib/flylow_colorscheme/window.py`, `window.xaml` | The window |
| `lib/flylow_colorscheme/app.py` | Entry point: window, checks, transactions, report |
| `dev/make_color_scheme_copy_icon.py` | Icon generator |
| `tests/color_scheme_copy/` | Tests |

API facts and what's still untested: [capabilities/revit-color-schemes.md](capabilities/revit-color-schemes.md).
