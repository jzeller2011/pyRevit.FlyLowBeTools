# Capability reference

What each program we build tools around is **documented** to do, written down once so we don't research the same thing twice, and so tool designs start from facts instead of memory.

| Program | File |
| --- | --- |
| Revit materials (appearance assets, and what the API can set) | [revit-materials.md](revit-materials.md) |
| Revit groups (model, detail and attached detail groups) | [revit-groups.md](revit-groups.md) |
| Revit areas and rooms (area boundaries, areas, the room engine, picking) | [revit-areas.md](revit-areas.md) |
| Enscape (for Revit and for Rhino) | [enscape.md](enscape.md) |
| Rhino (PBR materials, scripting, rendering) | [rhino.md](rhino.md) |
| pyRevit (bundles, engines, install, helpers) | [pyrevit.md](pyrevit.md) |
| Revit families in a model (preview images, drag and drop, placing) | [revit-families.md](revit-families.md) |
| Revit schedules (fields, filters, area schedules) | [revit-schedules.md](revit-schedules.md) |
| Revit colour schemes (ColorFillScheme, entries, SetEntries) | [revit-color-schemes.md](revit-color-schemes.md) |
| Revit view windows (tabs, tiling, floating views, AvalonDock) | [revit-view-windows.md](revit-view-windows.md) |
| Revit sheets, Sheet List schedules and PDF export | [revit-sheets-pdf.md](revit-sheets-pdf.md) |
| Revit alignment (native align, extents in a view, moving viewports, pinned and hosted elements) | [revit-alignment.md](revit-alignment.md) |

## The rule

Before proposing any tool design or workflow:

1. Read the files here for every program involved.
2. If the design leans on something that isn't here, look it up in the official docs and add it, with a source.
3. In the design proposal, mark each capability claim as **Verified** (with a source link), **Inferred** or **Untested**. Never present general knowledge as fact.

## How each claim is written

Every file is a set of tables. Each row is one claim:

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| One plain sentence about what the program can or can't do. | Verified | [link](https://example.com) (Official) | 2026-11-30 |

**Status**

- **Verified**: a source we actually read says so. The link goes in the Source column.
- **Inferred**: a reasonable conclusion from verified facts, but no source says it outright. Say what it's inferred from.
- **Untested**: we think it's true (or someone claimed it) but haven't confirmed it in the docs or in the program. These are the things a first test should check.

**Source quality**, in brackets after the link, because not every source is equally solid:

- **Official**: the vendor's own docs or API reference (help.autodesk.com, docs.mcneel.com, docs.pyrevitlabs.io, Chaos docs).
- **Vendor staff**: an answer by someone who works for the vendor, on their forum or developer blog (for example Autodesk's Building Coder blog, McNeel staff on discourse.mcneel.com).
- **Community**: a forum answer, reseller blog or tutorial by someone else. Good enough to mark Verified, but worth re-checking if a design depends on it.

**Checked** is the date someone last read the source. Software changes, so a claim checked more than a year ago should be re-read before a design leans on it.

**Tested in the program** beats any document. When a test in Revit, Rhino or Enscape confirms or contradicts a row, update it and say so in the claim, for example "Confirmed in Revit 2025 on 2026-12-04".

## Keeping it up to date

- Add rows whenever new research is done, in any thread. Don't delete a wrong row silently: fix it and add a short note on what changed, so later readers know an earlier design may have assumed the old answer.
- Keep each claim to one plain sentence. Put background in a short paragraph under the table if it's needed.
- Each file ends with **Open questions**: the Untested items worth a test, roughly in order of how much a design depends on them.
