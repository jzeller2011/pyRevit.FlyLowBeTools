# Print Set (v0.8)

**FlyLowBeTools → Sheets → Print Set.** Prints sheets for an issuance, one PDF per sheet, into that issuance's own folder. It then rebuilds one or more **master sets**, such as "Contract Documents" or "Client Presentation". Each master always holds the newest PDF of every sheet in its Sheet List schedule, in the schedule's order, with a bookmark per sheet.

- **Click:** opens the print window. Tick the master sets to update, tick the sheets, then Export PDF.
- **Shift-click**, or **Settings...** in the window: opens the master sets and name patterns. The first run opens Settings first.

**Status:** v0.1 to v0.4 tested in Revit 2025 by Jim (2026-12-12). The v0.5 run window and multi-select ticking are tested in CPython only (timing and click logic).

## v0.8 (2026-12-16): links from sheet-number text

Exporting extra sheets just so Revit writes links was slow (Jim: a full export took 15 min). Revit always writes a callout's sheet number as text, even when it writes no link (Jim's single-sheet A101 sample has A201 to A204 as words). So:

- **New Links setting, the default for new projects: "Link sheet numbers found in the PDFs".** Each ticked sheet is exported once, on its own. When a master (or issuance PDF) is built, every word on a page that is exactly a sheet number in that master gets a link box to that sheet's page.
- **Existing projects keep their saved setting.** Pick the new one in Settings > Sheet links.
- **What gets linked:** callout, section and elevation heads, "SEE A201" in notes, and the sheet index on the cover. Consultant sheets too, from their text, with no re-split. Not the page's own number (title block), not where a Revit link already is, not a different case ("a201").
- **What doesn't:** level heads and other links whose head shows no sheet number (on Jim's sample, the elevations' L1/L2 heads that Revit links to the plans). Raster PDFs have no text to find. The link box is the sheet number's text plus a margin, not the whole bubble.
- **Speed:** the words of each sheet PDF are read once and cached in `_history\<master>.words.json`; later rebuilds only read new or changed files. On Jim's 22-sheet sample the whole rebuild with text links took 0.2 s in CPython.
- **Library:** PdfPig 0.1.16 (Apache 2.0) reads words and positions, in `lib/flylow_printset/bin/pdfpig/`. If it can't load, masters are still built, without text links, and the report says so.
- **Checked on Jim's samples:** the A101 sheet's four elevation callouts link to A201 to A204, in the same places as Revit's links; 0 unresolved links in the master.
- **Untested in Revit:** loading PdfPig, and PdfPig's page coordinates (it puts the crop box corner at 0,0; the tool adds Revit's negative corner back, see `pdf_ops._words_pdfpig`). If links land offset from the text, that's the place.

## v0.7.1 (2026-12-14): office date format, consultant file names

- **Date format (Settings > Date format):** how `{date}` is written in folder and file names. The default is now the office standard **YYYYMMDD** (20261214); YYYY-MM-DD, YYMMDD, YYYY.MM.DD and MM-DD-YYYY are offered. A pattern can still set its own (`{date:%Y-%m-%d}`). The date boxes in the Export PDF and split windows show this format and accept it, YYYY-MM-DD or YYYYMMDD.
- **Existing projects switch to YYYYMMDD** for new issuances. Older YYYY-MM-DD folders are still read and dated correctly.
- **No date in a name:** leave `{date}` out of the Issuance folder or Issuance PDF pattern.
- **Consultant splits keep the consultant's file name** for the copy of their whole PDF, so it can be matched with what they sent. Tick *Rename it by the Issuance PDF pattern* to name it like your own issuance PDFs instead. The sheet files are named from the consultant's page labels, with no date, as before.

## v0.7 (2026-12-12): sheet selections, Export PDF, Revit dialogs

Jim's asks after the UX pass:

- **Ticks are kept between runs**, like Revit's in-session selection: close the window (Export PDF, Rebuild, Settings, Split or Close) and the next opening in the same Revit session ticks the same sheets. They're also copied to Revit's own in-session selection. The first opening in a session starts from Revit's in-session selection. The ticks live in the Revit process, so they're gone when Revit closes, as Revit's are.
- **Tick > Revit's in-session selection** ticks what Revit's Print/Export dialogs had selected.
- **Save as sheet set...** (beside Tick) saves the ticked sheets as a Revit sheet set, the same sets Revit's Print and Export PDF dialogs list. A name in use asks first ("Replace sheet set" / "Keep the old set"). One undo step.
- **Settings > Edit setups in Revit...** (beside PDF setup) saves the settings, closes Print Set and opens Revit's **Export PDF** dialog, where PDF setups are made and edited. Run Print Set again afterwards.
- **Revit TaskDialogs** for messages, titled "Print Set - ...".
- **"Export PDF" wording:** the main button is **Export PDF**, the tick column is **Export**, statuses read *Not exported* and *Other PDF* (a PDF this tool didn't export, e.g. a consultant's).
- **Untested in Revit:** writing the in-session selection (and whether Revit's Export PDF dialog shows it), saving sheet sets, posting Export PDF, the TaskDialogs. See docs/capabilities/revit-sheets-pdf.md.

## v0.6.1 (2026-12-12): UX checklist pass

Brought in line with [docs/ux-standards.md](ux-standards.md) after merging upstream:

- The print, split and run windows reopen where they were closed (`flylow_ui.window_place`).
- No blank grids: the sheet list says when the filter hides everything or the model has no sheets; the split window says to browse for a PDF.
- The count under the sheet list adds how many rows are selected and how many the filter shows.
- Revit-style window and notice titles ("Print Set - Split Consultant PDF", "Print Set - Nothing Printed").
- Softer wording: "couldn't", "a problem", never "failed".
- What's still missing is listed under UX checklist gaps in [ui-standards.md](ui-standards.md#ux-checklist-gaps).

## v0.6 (2026-12-12): consultant sheet links

- **The problem:** a consultant's Revit export names each link target after the sheet's ID in *their* model ("ViewDestination<id>"). The master only had targets named after sheets in our model, so consultant callouts were broken.
- **The fix:** when **Split consultant PDF...** splits their set, it reads where each of their link targets lands (which page, so which sheet number, from the page label) and re-points every link to a sheet-number target, e.g. `Sheet S300`. Links written as plain page jumps are re-pointed the same way.
- **The master** now gives every sheet two targets: Revit's `ViewDestination<id>` (our own links) and `Sheet <number>` (consultant links).
- **What works:** links between consultant sheets, when both sheets are in the master (as placeholder sheets in the schedule). A link to a consultant sheet that isn't in our schedule stays broken. Links between our sheets and theirs never existed (separate models).
- **Report:** the output window says how many consultant links were re-pointed.
- **Assumption (no sample shared):** consultants export from Revit, so their PDFs use the same link format as ours (Inferred from Jim's own samples). Tested in CPython with a Revit-style consultant PDF; the PDFsharp path (reading their named destinations) is untested in Revit.
- **Re-split** consultant sets added before v0.6 to get their links: existing split files still point at the consultant's IDs.

## v0.5.1 (2026-12-12)

- Fixed the error at the end of a run (`Precision not allowed in integer format specifier`): IronPython can't format a whole number with decimals, and "time left" is a whole 0 at the end. Times are now converted to decimals first. A problem in the run window after the run is now logged as a warning instead of an error, because by then the work is already done.

## v0.5 (2026-12-12): run window and ticking many rows

Prints were starting to take a long time, so every run is now timed and shown live.

- **Run window.** Opens when a print, rebuild or consultant split starts, and stays up when it ends. It shows:
  - a progress bar and one small square per sheet (waiting, running, done, slow, failed, not printed);
  - sheet *X of Y* and how many are left, elapsed time, the average time a sheet takes, and about how long the remaining sheets will take;
  - the last similar run ("Last print of this project: 4 min 10 s for 12 sheets") so you know what to expect;
  - a **log** of every step as it finishes: clock time, time since the start, step, sheet or set, how long it took. Sheets that take more than twice the average (and over 3 s) are marked *slow*; failed steps are marked too;
  - a **comparison** with earlier runs: each step's time in this run, the last similar run and the average of the last five, with the change against the average. "Similar" means the same kind of run (print, rebuild, consultant split) on the same project, or any project if this one has none yet.
- **Steps timed:** export sheet, copy sheet (other masters with the same PDF setup), find link targets, combined export, split combined export, issuance PDF, issuance log, scan folders, join master PDF, back up and replace master, change summary, split consultant PDF.
- **Stop** (or Esc) stops after the step that's running now. Closing the window mid-run does the same.
- **When done:** Copy log (Ctrl+C), Save log..., Open master(s) (Ctrl+O; this replaces the old "Open the master?" prompt), Close. The pyRevit output window report now ends with the total time, the average a sheet and the three slowest sheets.
- **History** is kept per computer in `%APPDATA%\pyRevit\FlyLowBeTools\print_set_runs.json` (last 50 runs; stopped runs aren't saved, so they don't skew the averages).
- **Limit:** Revit can't redraw the window during one long call, such as a combined export of many sheets. The window catches up as soon as that call ends; the step line says so while it runs.
- **Ticking many rows.** Select rows with Shift+click or Ctrl+click, then click the tick box of any selected row: every selected row is ticked (or unticked, if the clicked one was ticked). Shift+click a tick box to set every row from the last box clicked to that box's state. Space still ticks the selected rows. Placeholders never tick.
- **Reading the timings (where time usually goes):** *Combined export* is Revit printing every ticked sheet plus the sheets they link to; *Find link targets* tells you how many extra sheets were added. If that's the big number, try the Links setting *set* (all sheets in the master, one export) or *off* (one export per sheet, no links) and compare runs. *Join master PDF* grows with the size of the master. *Back up and replace* is slow on a busy network share.
- **Untested in Revit:** the run window and the multi-select click. Timing and comparison logic are tested in CPython.
- **To test:**
  1. Select 5 rows with Shift+click, click one of their tick boxes: all 5 tick. Click again: all 5 untick. Ctrl+click a box: only that one changes.
  2. Tick a box, then Shift+click a box 4 rows down: the 5 rows tick.
  3. Print 10+ sheets: the run window fills its squares, the log grows, and the figures update between steps.
  4. Press Stop mid-run: it stops after the current step and the report says so.
  5. When done: the comparison is empty the first time. Print again: the Last and Average columns fill in. Copy log and paste it into an email.
  6. Open master opens the rebuilt master(s).

## v0.4 (2026-12-12): Assembled Packages and consultant splits

**The office template (Jim):**

```
<Assembled Package>\           one master set each (e.g. CDs, DD, Permit)
    Architectural\<DATE - DESCRIPTION>\Compiled Print Set.pdf, [SHEET NUMBER] - [SHEET NAME].pdf
    Civil\  Interiors\  MEP\  Structural\      the same inside
```

- **Package layout.** A master set's folder can now be the package. A new setting, *Revit prints go to*, names the discipline folder for Revit prints (e.g. `Architectural`). Every discipline folder in the package is then read when the master is rebuilt. Leave it empty for the old layout, with issuance folders straight in the set folder. Each discipline folder keeps its own issuance log, so the same "DATE - DESCRIPTION" in two disciplines doesn't get mixed up.
- **Several masters, one export.** Each master still gets its own issuance folder and its own copy of the sheets. Masters with the same PDF setup now get **copies** of the files exported for the first one, instead of a second export.
- **Split consultant PDF...** (in the print window):
  1. Pick a consultant's combined PDF. Each page becomes one sheet file, named from its **page label** (e.g. `S101 - Structural Plans`). A label that is only a number gets the sheet's name from the model.
  2. File names can be edited in the list. Clearing one skips that page, such as a cover letter.
  3. Tick the master sets, and pick the discipline folder. It's guessed from the sheet numbers: S goes to Structural, and M, E, P, FP and T go to a folder with "MEP" in its name.
  4. Type the description and date.

  The pages are written to `<package>\<discipline>\<date - description>\`, plus a copy of the whole PDF named by the Issuance PDF pattern (e.g. `Compiled Print Set.pdf`), which is never read as a sheet. Those masters are then rebuilt, and the change summary says "consultant split".
- **Pages that don't match a model sheet** are still saved, but they're listed as left out of the master. Add a placeholder sheet to the schedule to bring a consultant sheet into the master.
- **Untested in Revit:** reading page labels through PDFsharp and the split window. In CPython, labels and splitting are tested with a Bluebeam-style labelled PDF.

## v0.3 (2026-12-12): sheet-to-sheet links work in the master

**What Jim's samples showed:**
- Revit's PDF export writes each callout, section and elevation head as a link to a *named destination*, `ViewDestination<sheet element id>`.
- It gives every sheet page one such destination, pointing at the whole sheet (`/Fit`).
- It only writes a link when the sheet it points to is **in the same export**. So sheets exported one at a time had no links at all.
- The master also lacked the list of destinations.

**The fix:**
- **Printing:** the ticked sheets are exported in one combined export, together with the sheets they point to. The combined PDF is then split, and only the ticked sheets are saved, each keeping its links. The extra sheets are exported only so Revit writes the links. They're listed in the results but never saved.
- **Finding the target sheets:** the reference heads in the views on each ticked sheet are read (sections, callouts, elevations, view references) (**GUESS**: best effort). Settings has a slower option, *export with every sheet in the master*, that catches everything, and an option to turn links off.
- **Rebuilding:** the master gets a destination for every sheet in it (`ViewDestination` + the sheet's id), so the links resolve. Each imported page's links are kept. If PDFsharp's import drops them, they're rebuilt from the source page.
- **Fallback:** if the combined export fails, or its page count doesn't match the sheets, the tool falls back to one export per sheet without links, and says so.
- **Earlier prints:** sheets printed before v0.3 have no links. Reprint the whole set once (Tick: *Everything in the master's schedule*) to get links everywhere.
- **Not done: zooming to the referenced view.** Revit's destinations point at the whole sheet, and a link doesn't say which view it means. Zooming would mean working out each head's view and that viewport's rectangle on the PDF page from the model. That's possible later, but it isn't in this build.
- **Checked here** with the links and destinations from Jim's combined Revit export: split into single pages and re-joined, 16 of 16 links resolve (pypdf path). The PDFsharp path is untested in Revit.

## v0.2 (2026-12-12)

- **Page labels:** each page's label (the page "number" shown in Bluebeam's and Acrobat's page box and thumbnails) is now the sheet's number and name, the same as its bookmark. A sheet with more than one page gets `(2)`, `(3)` on the extra pages. The labels are written as the PDF's `/PageLabels` number tree, using PDFsharp's low-level dictionaries (**GUESS**: check in Bluebeam).
- **Nested bookmarks:** sheet bookmarks sit under a discipline bookmark (A sheets under Architectural, S under Structural, and so on). The discipline comes from the letters at the front of the sheet number, matched against a CODE=Name list in Settings. The default is the US National CAD Standard designators, and the longest code wins (`FP=Fire Protection` beats `F`). Sheets with no match go under Other. Each run of consecutive sheets in the schedule makes one group. It can be turned off in Settings. The issuance PDF is nested the same way.
- **Change summary:** every rebuild compares the master with the previous rebuild and lists sheets Added, Removed (with why: no longer in the schedule, sheet deleted, or no PDF found), Revised (with the old and new issuance), and Moved (a new place in the schedule). The summary appears in the results window and the closing message. It's also added to the top of `<master name> - Changes.txt` beside the master, newest run first. The record it compares against is `_history\<master name>.contents.json`. The first run after updating has nothing to compare with, so it's listed as the starting point.

Earlier status: first build. The logic (naming, folder scan, schedule order, master rebuild, issuance log, the whole print run with a stand-in for Revit) is written and tested in CPython (33 tests). The windows, the Revit export, the settings stored in the model, and PDFsharp inside Revit are written but **untested in Revit**. Anything marked **GUESS** here or in the code needs checking.

## v0.1.1 (2026-12-12)

- **Fixed:** the second print stopped with "Access to the path is denied" when it overwrote the issuance log. .NET's `File.Replace` is refused on some network shares and synced folders. Overwriting now clears the target's read-only and hidden flags, tries `File.Replace`, and falls back to copying over the file. This applies to the log, the issuance PDF and the master.
- A log or issuance PDF that can't be saved is now a warning in the results, not a crash.

## Decisions (Jim, 2026-12-11)

- Use **Revit's own PDF export**. The QA/QC coordinator already uses it.
- A master's **page order follows a Sheet List schedule**.
- **Each issuance gets its own folder.** Sheets from every discipline sit side by side in it.
- A project can have **several master sets**, and the user picks which ones each print updates.
- **Name patterns are set by the user.**
- **Sheets are found by file name only.** That way a consultant's combined set can be split into single sheets, named the same way, and dropped into an issuance folder. Combined "revision" PDFs are ignored by name, so they can sit in the folder next to the single sheets.

## How it works

```
<set's sheet folder>\                      e.g. \\server\2417\Issued\CDs
    2026-11-20 Permit Set\                 one folder per issuance
        A2.01 - Floor Plan Level 2.pdf
        S2.01 - Framing Plan.pdf           a consultant's sheet, split and renamed
        2417 Permit Set 2026-11-20.pdf     combined set: ignored (no sheet number in front)
    2026-12-11 Bulletin 2\
        A2.01 - Floor Plan Level 2.pdf     newer issuance: this one goes in the master
    _printset_log.json                     who printed what, when, at which revision
<master path>                              e.g. 2417 CDs - Current.pdf
<master's folder>\_history\                earlier masters, stamped, last N kept
```

1. **Print:** each ticked sheet is exported on its own, using `Combine` with `FileName` set to the sheet file pattern, into `<set folder>\<issuance folder>`. Placeholder sheets are skipped, because Revit can't print them. Their PDFs come from consultants.
2. **Optionally,** the sheets just printed are also joined into one issuance PDF in the same folder. It's recorded in the log, so it's never read as a sheet.
3. **Rebuild:** for each ticked master set, the tool:
   - reads its schedule's rows;
   - takes the newest PDF of each sheet from the set's issuance folders;
   - backs up the old master;
   - writes the new one beside it and swaps it in.

   **Rebuild masters only** does just this step, for example after a schedule changes or a consultant's sheets are added.

**Which PDF is "newest":** the issuance date wins, then the file's modified time. The issuance date comes from the log, or else from a date in the folder name (2026-12-11, 2026.12.11, 20261211, 12-11-2026, 12.11.26), or else from the newest file in the folder.

**How a file is matched to a sheet:**

1. Files matching an *Ignore PDFs named* wildcard are skipped first, as are issuance PDFs this tool made.
2. The *Sheet file* pattern is read backwards: with `{number} - {name}`, the number is whatever comes before " - ".
3. Otherwise, the file name must start with a sheet number from the model, followed by the end of the name, a space, `-`, `_` or `(`. It can't be followed by `.`, so `A1` never claims `A1.01 ...`. The longest number wins.
4. Files that match no sheet are listed as unmatched and left out.

Sheets are matched by number, as file names are. Placeholder sheets count, so a consultant's sheets can appear in the schedule and the master as placeholders.

## Settings (Shift-click)

Settings are kept **in the model** (Extensible Storage on Project Information), so everyone on the project sees the same master sets. If the model can't be written, for example because someone else has borrowed Project Information, they're saved for this user only and the tool says so.

| Setting | Default | Notes |
| --- | --- | --- |
| **Master sets** (any number) | one, "Contract Documents" | Each has a name, a package/sheet folder, *Revit prints go to* (discipline folder, for the package layout), a master PDF path, a Sheet List schedule, a PDF setup, and bookmarks on or off. |
| Issuance folder | `{date} {description}` | e.g. `2026-12-11 Bulletin 2` |
| Sheet file | `{number} - {name}` | Must contain `{number}`. |
| Issuance PDF | `{project} {description} {date}` | Leave it empty to never make one. |
| Ignore PDFs named | (empty) | Wildcards, e.g. `*Combined*; *Rev ? Set*` |
| Backups to keep | 10 | Per master, in `_history\` beside it. |
| Nest bookmarks under disciplines | on | |
| Sheet links | export with the sheets they point to | or: with every sheet in the master (slower), or off (one export per sheet, no links) |
| Disciplines | US National CAD Standard | `A=Architectural; S=Structural; FP=Fire Protection; ...` |

**Tokens:** `{number} {name} {rev} {revdate} {revdesc} {date} {description} {project} {projectname} {set}`. A date can take a format, such as `{date:%Y%m%d}`. Characters Windows doesn't allow become `-`, and dangling separators left by empty tokens are dropped.

Sets that share a sheet folder share one issuance folder and one export (with the first set's PDF setup). If their PDF setups differ, the tool warns.

## The print window

- **Master sets** to update: tick one or more. The last choice is remembered for each user.
- **Tick:**
  - every sheet on a revision;
  - *Not exported or revised since* (in the master);
  - everything in the master's schedule;
  - a saved Revit sheet set;
  - nothing.
- **Sheet list:** Number, Name, Current rev, In master, Last issuance, Status. The status is one of:
  - *Not exported*;
  - *Revised since*: the current revision differs from the one logged when the newest PDF was printed;
  - *Up to date*;
  - *Other PDF*: a PDF exists but this tool didn't export it, such as a consultant's;
  - *Placeholder*.
- **Issuance:** description and date (they fill `{description}` and `{date}`), plus whether to make the issuance PDF. The folder each set will get is shown below. If the folder already exists, the sheets are added to it.
- **Keys:** Shift/Ctrl-select rows then click a tick box (or press Space) to tick them all, Shift+click a tick box ticks a range, Ctrl+F filters, Ctrl+Enter prints, Esc closes. The ? at the bottom left lists them.
- **While it runs** the run window shows progress and timings (see v0.5).
- **Results** go to the pyRevit output window, with links to the issuance folder, the issuance PDF and each master. They include sheets that weren't printed, scheduled sheets that were never printed, and printed sheets that aren't in the schedule.

## PDF library

pyRevit runs this in IronPython, so joining PDFs needs a .NET library. The tool uses **PDFsharp 6.2.4** (MIT), .NET 8 build, shipped in `lib/flylow_printset/bin/` with two small Microsoft.Extensions DLLs it depends on. See [bin/README.md](../lib/flylow_printset/bin/README.md) for versions and checksums.

**PDFsharp 6.5.0 on NuGet is AGPL-3.0, so don't upgrade past 6.2.x.** Tests use pypdf instead (CPython). Encrypted or damaged PDFs are skipped and listed.

## Files

| File | What |
| --- | --- |
| `FlyLowBeTools.tab/Sheets.panel/Print Set.pushbutton/` | The button (new **Sheets** panel) |
| `lib/flylow_printset/naming.py` | Patterns, tokens, file name cleaning, matching files to sheets (tested) |
| `lib/flylow_printset/config.py` | Settings JSON, defaults, checks (tested) |
| `lib/flylow_printset/scan.py` | The newest PDF per sheet in a set folder (tested) |
| `lib/flylow_printset/plan.py` | Schedule order from the schedule's cell text; master contents (tested) |
| `lib/flylow_printset/issuelog.py` | `_printset_log.json` (tested) |
| `lib/flylow_printset/files.py` | Lock check, backups, safe replace (tested) |
| `lib/flylow_printset/rows.py` | Sheet list rows, status, Tick choices (tested) |
| `lib/flylow_printset/job.py` | One print and rebuild run, with export and merge passed in (tested) |
| `lib/flylow_printset/pdf_ops.py` | Merge, nested bookmarks, page labels: PDFsharp in Revit, pypdf in tests (pypdf path tested) |
| `lib/flylow_printset/disciplines.py` | Sheet number to discipline name (tested) |
| `lib/flylow_printset/consultant.py`, `split_window.*` | Split a consultant's PDF by page labels into package discipline folders, re-pointing its links to sheet numbers (logic tested) |
| `lib/flylow_printset/changes.py` | Added, removed, revised and moved between rebuilds; Changes.txt (tested) |
| `lib/flylow_printset/revit_data.py` | Sheets, revisions, sheet sets, schedules, PDF setups, export (Revit, untested) |
| `lib/flylow_printset/storage.py` | Settings in the model (Revit, untested) |
| `lib/flylow_printset/app.py`, `print_window.*`, `settings_window.*` | Entry point and windows (Revit, untested) |
| `lib/flylow_printset/textlinks.py` | Links from sheet-number text (tested) |
| `lib/flylow_printset/timing.py` | Step and sheet timing, run history, comparison (tested) |
| `lib/flylow_printset/run_window.*` | The live run window (Revit, untested) |
| `dev/make_print_set_icon.py` | Icon generator |
| `tests/print_set/` | 82 tests |

## Testing in Revit 2025

Use a copy of a project, or a test folder, the first time.

1. Update the extension from this branch, then reload.
2. **Shift-click Print Set.** Add a master set:
   - point its sheet folder at an empty test folder;
   - name the master PDF in a test folder;
   - pick the project's Sheet List schedule and a PDF setup the QA/QC coordinator uses.

   Save. Does Settings reopen with the same values? Do they show for a colleague who opens the model (synced)?
3. **Click Print Set.** Tick a revision with a few sheets, type a description, and Print. Check:
   - the issuance folder and file names;
   - the paper size and quality, against the coordinator's normal export;
   - the issuance PDF;
   - the master: page order should match the schedule, with one bookmark per sheet;
   - the output window.
4. **Drop a consultant PDF** into the issuance folder, named like `S2.01 - Framing Plan.pdf`, with S2.01 a placeholder sheet in the schedule. Also drop in a combined PDF named like `2417 Rev 4 Combined.pdf`. Then click **Rebuild masters only**. S2.01 should be in the master, and the combined PDF should not.
5. **Print one revised sheet** into a new issuance (a later date). The master should swap just that sheet, and the old master should be in `_history\`.
6. **Open the master** in Bluebeam and try to print again. It should stop before exporting, and say why.

**Untested points to watch:**

- PDFsharp and its dependencies loading in Revit 2025 (`pdf_ops.available()` reports this first).
- Extensible Storage writes from IronPython.
- `GetCellText` on the schedule body, with headers and grouping.
- Whether Revit adds `.pdf` to `FileName` itself (both are handled).
- Whether `File.Replace` works on the office's network shares.
- Scanning speed on a big issued folder.

## Next

- **Split a consultant's combined PDF** into single sheets named by the pattern. This could be a second button: pick a PDF, type or pick the sheet number per page, and write the sheets to an issuance folder.
- Remember the window size and place, and a transmittal from the issuance log.
