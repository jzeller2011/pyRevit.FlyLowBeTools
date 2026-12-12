# Area Boundaries

Place area boundary lines and areas from walls, so area plans stop being redrawn by hand. Click inside a space (or let it do every space on the level) and it draws a closed boundary on the face or centerline your rules pick, then places an area.

Targets Revit 2025, pyRevit 6.4, IronPython 2.7, workshared models. Version 1.2.1. Design: the "Area Boundary Tool: pyRevit Spec" doc, including its Review notes.

## Install

Part of the FlyLowBeTools extension (see the repo README). It's the **Area Boundaries** pulldown on the **Areas** panel, in `FlyLowBeTools.tab/Areas.panel/Area Boundaries.pulldown`, with two buttons:

- **Place Areas**: click inside spaces one at a time, Esc to finish.
- **Place All**: every enclosed space inside the area plan's crop (the whole level when the crop is off).

The code lives in the shared package `lib/flylow_areas`. After pulling an update, click **FlyLow → Update & Reload**.

## Use

1. Open an area plan.
2. Pick **Place Areas** or **Place All**. A window opens:

```
┌ Area Boundaries  v1.2.1 ───────────────────────┐
│ Place Areas: after Run, click inside each ...  │
│ ┌ Boundary rules ────────────────────────────┐ │
│ │ Area scheme      [Rentable          ▾]     │ │
│ │ Exterior walls   [Exterior face     ▾]     │ │
│ │ Interior walls   [Centerline        ▾]     │ │
│ │                  ☑ Tag new areas           │ │
│ └────────────────────────────────────────────┘ │
│ ┌ Area parameters ───────────────────────────┐ │
│ │ Stamped on every area this run places ...  │ │
│ │ Comments         [                    ]    │ │
│ │ Name             [                    ]    │ │
│ └────────────────────────────────────────────┘ │
│ Enter run · Esc cancel           [Run][Cancel] │
│                               Fly Low, Be Cool │
└────────────────────────────────────────────────┘
```

3. Press **Run** (or Enter). In Place Areas, the status bar reads "Click inside a space · Esc to finish". Each click draws that space's lines and area straight away.
4. A summary shows areas placed, lines added and lines skipped (already drawn), plus anything that didn't work and who owns it.

The whole run is one Revit undo step: **Ctrl+Z** takes it all back.

### Boundary rules

Each wall's **Function** (on its type) picks the setting:

| Wall Function | Choices | Default |
| --- | --- | --- |
| Exterior | Exterior face · Interior face · Centerline | Exterior face |
| Anything else | Centerline · Face (both sides) | Centerline |

- **Face (both sides)**: each space keeps its own face of the wall, leaving a thin strip inside the wall with no area.
- **Centerline**: one line per wall; the second space to be placed reuses the line that's already there.
- Edges with no wall (room separation lines, columns) stay where they are.
- **Tag new areas** (on by default) puts the project's default area tag on each area the run places, with no leader, centred on the area's own point.
- Rules are remembered per area scheme (by name, so they carry across projects). Parameter values start blank every run.

**Area scheme** lists the schemes that have an area plan on the open view's level. Picking another one draws into that scheme's plan; you still click in the open view.

### Area parameters

Every writable parameter of an area is listed (project and shared parameters too). Text and numbers take typed values, numbers in project units (`12' 6"` works); Yes/No is a three-state box whose starting dash means "leave alone". A blank field leaves that parameter alone, and only areas this run places are stamped. Area Type and Workset aren't offered.

## How it works

1. **Find the walls, once per run.** In a throwaway transaction that is rolled back afterwards, the tool makes Revit's room engine see exactly what the area plan shows (its phase and its design options, see below), clears the level's rooms, and fills every enclosed region with a temporary room (`NewRooms2` in the plan's phase; with the rooms cleared it reaches every region, and it falls back to one room per plan circuit). Boundaries are read at the walls' **finish** faces, so each edge sits on the face that looks into the space and names the wall behind it (through the link for a linked wall). A click then picks the smallest space holding the point.

For each space:

1. **Offset and re-close.** Each edge moves outward by its rule: 0 (face the space sees), half the wall width (centerline) or the full width (far face). Then every pair of neighbouring edges is re-intersected so corners close even when the rules differ (exterior face meeting an interior centerline). Neighbours that run parallel at different offsets get a short jog line; an edge that the offsets swallow is dropped.
2. **Skip what's drawn.** Any stretch already covered by an area boundary line in the plan (or drawn earlier in this run) is cut out, so shared centerlines are drawn once.
3. **Draw and place.** Draw the remaining lines, place an area at the click unless an area already sits inside the new boundary, and stamp the parameter values.

Place All works view by view: only spaces whose point lies inside the view's crop region are touched. It draws **every** space's boundary first and only then places the areas, so an area never lands before its neighbours' lines exist. Place Areas draws and places the one you click straight away.

### Design options

Revit bounds a main-model room by the main model plus the **primary** option of every option set, whatever the view shows. So when the area plan shows a secondary option (for example Visible In Option = Option Set 1 : Option 3), the tool, inside the throwaway transaction, deletes that set's primary-option walls, room separation lines and columns, and puts the shown option's ones into the main model: walls are rebuilt with `Wall.Create` (same curve, type, location line, flip, height and phases), anything else is copied. The temporary rooms then follow the plan's option. Which options the plan shows is read from the room-bounding elements visible in it. The summary says when it used a design option. If a run finds no spaces, the summary says so and its details explain what the read saw (rooms made, rooms enclosed, walls rebuilt).

The geometry is pure Python in `lib/flylow_areas/geometry.py`, tested in `tests/area_boundaries/`.

## Limits

- Only the outside loop of each space is used: an island inside a space (a free-standing column) doesn't make a hole in the area.
- Boundary lines are plain lines. They don't follow walls that move later (a sync mode is a future idea).
- "Interior face" and "Exterior face" mean the face toward and away from the space being placed, so they assume the space is inside the building.
- Linked walls only count if the link is set to Room Bounding.
- Lines already drawn are found through the plan view; if area boundaries are hidden in that view's Visibility/Graphics, duplicates may be drawn.
- In a workshared model, a space whose lines would change an area someone else owns fails on its own and is listed with the owner; the rest carry on.

API facts behind this, with sources: [docs/capabilities/revit-areas.md](capabilities/revit-areas.md).

## Versions

- **1.2.1** (2026-12-03): area tags have no leader and sit on their own area's point (1.2.0 stacked all nine at one spot with leaders).
- **1.2.0** (2026-12-03): view-specific (Place All only touches spaces inside the view's crop); every boundary is drawn before any area is placed; new areas get the default area tag (option in the window). New line ends that land within 1/8" of a line already drawn are snapped exactly onto it, so T-junctions close. An area that won't fit says how many of its edges aren't drawn.
- **1.1.2** (2026-12-03): 1.1.1 found the plan's 10 spaces but read every room's area as 0. Regenerate after placing the temporary rooms, accept any room with a closed boundary, and build stand-in walls at the original's full height (at least 10 ft) so they cut the room computation height.
- **1.1.1** (2026-12-03): fixes 1.1.0 finding no spaces in a plan showing a secondary option. Temporary rooms come from `NewRooms2` after the level's rooms are cleared (1.1.0 relied on `NewRoom(room, circuit)` alone), option walls are rebuilt in the main model rather than copied, and an empty result explains itself.
- **1.1.0** (2026-12-03): boundaries follow the design option the area plan shows, not the primary option. Spaces are read once per run (clicks are quicker), in the plan's phase, with no fallback guessing.
- **1.0.0** (2026-12-03): first version. Place Areas and Place All, two boundary rules, corner re-intersection, de-duplication, parameter stamping, workshared failure reporting.
