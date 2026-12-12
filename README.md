# pyRevit.FlyLowBeTools

In-house pyRevit tools for Revit 2025 (pyRevit 6.4, IronPython 2.7), packaged as one extension: **FlyLowBeTools**.

| Tool | Panel | What it does | Docs |
| --- | --- | --- | --- |
| Update & Reload (v1.1.0) | FlyLow | Pull the latest FlyLowBeTools from GitHub and reload pyRevit in one click (Shift+click: reload only), once Valet Lite and Schedule Master are closed | [docs/reload.md](docs/reload.md) |
| Super Align (v0.2) | Modify | A small palette in Revit's bottom-left corner that lines up whatever is selected (tags, text, detail items, families, walls, viewports on sheets) by the edges you see, also in rotated views: Left, Center, Right, Top, Middle, Bottom to the selection, a key object or a picked line, with pinned elements staying put as the anchor; plus distribute with equal gaps | [docs/super-align.md](docs/super-align.md) |
| Valet Lite (v2.2.0) | Library | Family browser: search office libraries with thumbnails, load only the types you need, place them or drag them into a view | [docs/valet-lite.md](docs/valet-lite.md) |
| MatList (v0.1) | Materials | A panel that stays open with every material name (Favorites, Used in model, Loaded but unused) and its image: click a name to copy it into a material parameter | [docs/matlist.md](docs/matlist.md) |
| Schedule Master (v3.6.1) | Schedules | Edit and QA/QC a schedule in an Excel-style grid: add any parameter as a column, switch filters off to see what it leaves out, edit every area across schemes, or build a working view of any category without a schedule (Builder), then save as one reviewed Revit undo step without touching the schedule itself | [docs/schedule-master.md](docs/schedule-master.md) |
| Rename&Dup (v1.2.2) | Views | Duplicate and rename views, sheets, legends, schedules and model and detail group types in one window: prefix, suffix, find and replace, or a full rename with tokens and a counter, with a live clash-checked preview | [docs/rename-dup.md](docs/rename-dup.md) |
| NoMoreCopy1 (v1.2.0) | Views | Toggle: duplicate one view or sheet and a rename box pops up (a sheet's views too), so "Copy 1" names never stick | [docs/no-more-copy1.md](docs/no-more-copy1.md) |
| ColorSchemeCopy (v0.1) | Areas | Copy a colour scheme to other area schemes, Rooms or Spaces (title, Color By parameter and every entry, used or not), with Replace or Merge | [docs/color-scheme-copy.md](docs/color-scheme-copy.md) |
| Tab Layouts (v0.1) | Tabs | Save the open view tabs as a named layout (tab groups, floating windows, zoom) and open it again later, closing or keeping the tabs you have open | [docs/tab-layouts.md](docs/tab-layouts.md) |
| Standards Manual (v0.4.1) | Standards | Browse and search the firm standards and project manual (Word or PDF files) in a window beside Revit, headings, numbering and pictures included | [docs/standards-manual.md](docs/standards-manual.md) |
| Print Set (v0.6.1) | Sheets | Print an issuance (one PDF per sheet, in its own folder) and keep master "current set" PDFs up to date with the newest print of every sheet, in Sheet List schedule order | [docs/print-set.md](docs/print-set.md) |

Retired: **Area Boundaries** (v1.2.1, archived 2026-12-11). Its code and docs are in [archive/area-boundaries/](archive/area-boundaries/README.md).

## Install

The repo root is the pyRevit extension, so pyRevit can install it straight from GitHub and keep it up to date.

1. Open a Command Prompt and run:

   ```
   pyrevit extend ui FlyLowBeTools https://github.com/aaronjmccauley/pyRevit.FlyLowBeTools.git --branch=main
   ```

   pyRevit clones the repo into its extensions folder as `FlyLowBeTools.extension` (add `--dest="<folder>"` to put it somewhere else).
2. Click pyRevit → **Reload** (or restart Revit). A **FlyLowBeTools** tab appears. From then on, **Update & Reload** at the left of the FlyLowBeTools tab pulls the latest version and reloads.
3. **Update at startup:** pyRevit → Settings → Core Settings, turn on **Check for updates at startup** and **Automatically update**, then **Save Settings and Reload**. From the command line: `pyrevit configs checkupdates enable` and `pyrevit configs autoupdate enable`.

To update by hand: **FlyLow → Update & Reload**, or `pyrevit extensions update FlyLowBeTools`. (pyRevit's own Update button didn't pick up an install in a custom folder.) The repo is public so these updates need no GitHub sign-in. (While it was private, pyRevit used a token only for the first clone and didn't keep it, so every update failed with "remote authentication required". Keep it public, or updates need `--token` each time.) After a command-line update, reload with **FlyLow → Update & Reload**, after closing Valet Lite and Schedule Master: they keep their code in memory while their windows are open.

## Layout

```
                                  the repo root is the extension; pyRevit loads only
                                  FlyLowBeTools.tab/, lib/ and startup.py
FlyLowBeTools.tab/
  bundle.yaml                     panel order, left to right (list new panels here)
  FlyLow.panel/Reload.pushbutton/
  Modify.panel/SuperAlign.pushbutton/
  Library.panel/ValetLite.pushbutton/
  Materials.panel/MatList.pushbutton/
  Schedules.panel/Schedule Master.pushbutton/
  Views.panel/RenameDup.pushbutton/
  Views.panel/NoMoreCopy1.smartbutton/
  Areas.panel/ColorSchemeCopy.pushbutton/
  Tabs.panel/Tab Layouts.pulldown/        Save Layout and Load Layout buttons
  Standards.panel/Standards Manual.pushbutton/
  Sheets.panel/Print Set.pushbutton/
startup.py                        runs when pyRevit loads (starts NoMoreCopy1's listener)
lib/flylow_ui/                    shared UI palette and WPF theme, importable by every tool
lib/flylow_rename/                shared rename engine (rules, tokens, sheet numbers)
lib/flylow_nomorecopy/            NoMoreCopy1: duplicate detection, rename form, listener
lib/flylow_session/               Update & Reload: open-window check, GitHub fast-forward
lib/flylow_colorscheme/           ColorSchemeCopy: Replace/Merge plan, scheme reading and writing, window
lib/flylow_matlist/              MatList: used/unused split, favourites, texture lookup, panel
lib/flylow_superalign/           Super Align: align and distribute maths, view measuring, palette
lib/flylow_tablayouts/            Tab Layouts: layout data, per-user store, view tabs and tab groups, windows
lib/flylow_manual/                Standards Manual: Word/PDF readers, numbering, pictures, index, search, windows
lib/flylow_printset/              Print Set: naming, folder scan, schedule order, print run, PDFsharp (bin/), windows
docs/                             one page per tool
  handoffs/                       dated coding-session handoffs (YYYY.MM.DD Handoff - <Topic>.md)
  ui-standards.md                 house look: colours, magenta icons, tagline
  ux-standards.md                 house behaviour: wording, clicks, grids, windows, errors
  capabilities/                   what Revit, Enscape, Rhino and pyRevit are documented to do, with sources
tests/<tool>/                     pytest suites for pure-Python code
archive/                          retired tools, kept for reference; not loaded by pyRevit or pytest
dev/                              developer scripts (icon generator)
```

Add a new tool as a pushbutton folder under a panel (a new panel also goes in `FlyLowBeTools.tab/bundle.yaml`), with its docs in `docs/` and any tests in `tests/<tool>/`. New tools follow [docs/ui-standards.md](docs/ui-standards.md) and [docs/ux-standards.md](docs/ux-standards.md).

## Development

To work on the code and try it in Revit, clone into a folder named `FlyLowBeTools.extension` (pyRevit only loads folders ending in `.extension`) and add its **parent** folder in pyRevit → Settings → **Custom Extension Directories**:

```
git clone https://github.com/aaronjmccauley/pyRevit.FlyLowBeTools.git FlyLowBeTools.extension
```

Don't have both this and the `extend ui` install loaded at once: the tab would appear twice.

Install the dev requirements:

```bash
pip install -r requirements-dev.txt
```

Run every tool's tests:

```bash
python3 -m pytest
```

## Versions and history

Tools are versioned separately. Tags are prefixed with the tool name (`schedule-master-v2.0.0`, `valet-lite-v2.2.0`, `rename-dup-v1.1.0`, `nomorecopy1-v1.0.0`, `area-boundaries-v1.0.0`, `color-scheme-copy-v0.1`; Schedule Master's tags up to v1.2.0 use its old name, `schedule-editor-v1.2.0`). Each tool keeps its original history: Valet Lite came from `aaronjmccauley/Valet-Lite` and Schedule Master (then Schedule Editor) from its own repository.
