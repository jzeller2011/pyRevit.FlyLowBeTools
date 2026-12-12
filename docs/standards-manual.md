# Standards Manual (v0.4.1)

**FlyLowBeTools → Standards → Standards Manual.** Opens the firm's standards / project manual (a folder of Word or PDF files) in a window beside Revit. The left side lists every document's headings as a tree; typing in the search box swaps the tree for ranked results with snippets. The right side shows the picked section and everything under it, with search words highlighted and pictures drawn where they sit.

- **Click:** open the manual (or bring the open window to the front).
- **Shift-click**, or **Settings...** in the window: the settings window (manual folder, pictures on/off, re-read the manual).
- **First run:** the settings window opens first, to pick the folder.

Status: skeleton. The readers, numbering, pictures, index and search are written and tested in CPython (11 tests) against sample Word files and PDFs. The windows and button are written but **untested in Revit**. Anything marked **GUESS** below or in the code needs checking.

## v0.4.1 changes: UX checklist pass

- A search with no hits says so and suggests what to try, instead of an empty list (docs/ux-standards.md §5).
- What's still missing is listed under UX checklist gaps in [ui-standards.md](ui-standards.md#ux-checklist-gaps).

## v0.4 changes: Word text keeps its layout

Built from Jim's sample procedure (2.02 Sheet Numbering), which has no Heading styles. A header table of "label: | value" rows sits at the top, and the whole body sits in one big table cell. v0.3 flattened that cell into one run-on line.

- **Document info card.** When a document starts with a table of `label:` | value rows (procedure for, approved by, date, revision, author, file location, description, goals), those rows become an info card. It's drawn as a shaded two-column box under the document's title. A label cell holding two labels ("description:", "goals:") is paired with the value cell's paragraphs in order. The card is searchable and included in Copy.
- **Tables that hold a document are read as a document.** A cell with more than two paragraphs, a heading or a nested table is read paragraph by paragraph. Small cells are still read as one "a | b" line per row.
- **One line per paragraph**, with empty paragraphs kept as a gap (several in a row become one).
- **Indents** follow Word's: each ~0.25" of first-line indent is one step. Indents are measured from the least-indented paragraph in the same cell, and taken from the paragraph, its list level or its style, as Word does.
- **Columns.** A short lead before a tab ("A100", "000", "A.", "1.") is lined up in its own column, so codes and descriptions read as a list. A line that starts with a tab lines up under the text above it.
- **Typed headings.** In a document with no Heading styles, a short, all-bold paragraph that starts with a number (".01 GENERAL - ARCHITECTURAL", "1.2 Submittals", "PART 1") or is in capitals becomes a heading. **GUESS**: tune as more documents are tried.
- Fixes: Word's tab-stop settings were read as tab characters; text inside content controls (the grey "click here" boxes) at the top level was missed; Wingdings check boxes come through as ☒ / ☐.
- The index format changed (version 3), so the manual is read again once, in the background.

Seen in the sample but left as is: "...(same scale as Building Plans)floor level..." has no space or break in the Word file itself.

## v0.3 changes (after the first Revit test hung)

- **Reading never blocks Revit.** The window opens at once with the last saved copy of the manual; new and changed files are read on a background thread, with progress in the status bar ("Reading 12 of 140 changed file(s): ...") and a **Stop reading** button.
- **Saved as it goes**, every 15 seconds and at the end, so stopping or closing Revit keeps what's been read. The next open carries on from there. Closing the window stops the reading after the current file.
- **Skip folders** in Settings, as in Valet Lite: *Skip folders named* (whole names, e.g. `Archive, Superseded`) and *Skip folders containing* (part of a name, e.g. `old` skips `_old` and `Old Versions`).
- Settings counts files only on Browse, when you leave the path box, or with **Count files**, and stops counting after 1,000 files or 3 seconds, so a huge folder can't hang it either. Over 200 files it suggests looking for old versions to skip.
- Where things are saved, from Revit: only `%APPDATA%\pyRevit\FlyLowBeTools\manual_index_<code>.json` and its `_images` folder. Nothing is written to the manual folder, so a read-only folder is fine.

## v0.2 changes

- **Settings window** for the manual folder, modelled on Valet Lite's (Schedule Master has no settings window; Valet Lite is the one with a *Settings...* button, Shift-click and a folder browse). Per user, in pyRevit's config, never hard-coded.
- **Pictures and exhibits** captured from Word and PDF and shown in the reading pane. Click one to open it full size.
- **Word list numbering** ("PART 1", "1.2", "A.") rebuilt, so headings read as they do in Word.
- One viewer window at a time (a second click brings it to the front); window size and place remembered.
- House style: tagline in the status bar, search highlight from the palette's Selection colour instead of a hard-coded yellow.

## How it fits together

```
Manual folder (\\server\Standards\Manual)
  01 General.docx, 02 Drawings.docx ... or ... Div 01.pdf, Div 08.pdf ...
  _manual_index.json        <- optional shared index, built once per release
        |
        v
 docx_reader / pdf_reader  ->  section tree per file (title, level, page, text, children)
        |
        v
 index.py   one JSON for the whole manual; re-reads only files whose size/date changed
        |
        v
 search.py  AND-search over titles + text, phrase "quotes", title hits rank first
        |
        v
 viewer_window (WPF, modeless)  Contents tree | results list | reader pane
```

Each section is a plain dict, so the whole manual is one JSON file:
`{"t": "2.3 Wall Types", "l": 2, "p": 14, "x": "text under this heading", "c": [children]}`.

## Getting headings and text out of the files

pyRevit runs buttons in IronPython 2.7 by default; it also has a CPython 3 engine, but that one can't easily host WPF windows. So the plan is: **the window runs in IronPython, and anything that needs CPython happens when the index is built.**

| | Word (.docx) | PDF |
| --- | --- | --- |
| Where headings come from | Paragraph styles: *Heading 1–9*, any style based on them (firm templates' "Spec Heading" etc.), or a paragraph's own outline level | The PDF's bookmarks. Word's "Save as PDF" makes one per heading when *Create bookmarks using Headings* is on |
| Library | None: a .docx is a zip of XML, read with Python's own `zipfile` + `ElementTree` | `pypdf` (pure Python, CPython 3 only) |
| Runs inside Revit? | Yes (**GUESS**: IronPython's ElementTree is assumed to work; .NET `System.Xml` is the fallback) | No: read by `dev/build_manual_index.py` (or a CPython button later) |
| Tables | Kept, one row per line, cells split by `\|` | Whatever text order pypdf gives |
| Numbering | Typed-in numbers are in the text already. Word lists, including multilevel lists linked to Heading styles ("Define New Multilevel List"), are rebuilt from numbering.xml and put in front of the text | Printed numbers are in the text, so they come through |
| Pictures | Saved from the file and drawn in place (see below) | Embedded pictures saved and drawn at the end of their page's text |
| Known gaps | Old .doc files need saving as .docx. Text boxes, headers/footers, footnotes skipped. A few rare numbering options (lvlRestart, lists shared across ids) aren't copied exactly | No bookmarks means one section per page. Scanned PDFs need OCR. Two headings on one page are split where the next title's text is found (heuristic) |

**If the firm keeps both versions, Word is the better source**: real heading styles, clean text, and no build step. PDF is the fallback.

Other PDF routes considered: **PdfPig** (a .NET library, Apache 2.0) can be loaded from IronPython with `clr.AddReference` and reads bookmarks and text, so PDFs could be read inside Revit too. It's a bigger download to ship in the extension; worth it only if a build step is a problem. iTextSharp is AGPL and Word COM automation is slow and needs Word installed, so both are out.

## Pictures and exhibits

The index stays text only. Each picture is saved as a file in an image folder beside the index (`_manual_index_images\` next to the shared index, or beside the per-user one), and the section text holds a marker line where the picture sits. The reader draws a picture at each marker; search and Copy ignore them.

| | Word | PDF |
| --- | --- | --- |
| What's captured | Every inline or floating picture (`w:drawing`, and old-style VML), in reading order, including pictures in table cells | Raster pictures embedded in each page. Pictures on more than 2 pages (header logos) and tiny ones are skipped |
| Size | Word's display size (e.g. a 3" picture shows at 288 px), capped at 900 px | Natural size, capped at 900 px |
| Captions | Kept as text under the picture (Word's Caption style is ordinary text) | Whatever text the page has |
| Gaps | EMF/WMF pictures (common for exhibits pasted from Excel, Visio or CAD) are converted to PNG in Revit with System.Drawing (**GUESS**: untested) | Exhibits drawn as vector graphics aren't pictures to a PDF and won't show. A page snapshot (pypdfium2, Apache/BSD licence) could cover them later. Position on the page is lost |

Turn pictures off in Settings for a text-only view.

## Settings

| Setting | Where it's kept | Notes |
| --- | --- | --- |
| Manual folder | pyRevit config, per user (`flylow_standards_manual.folder`) | Browse... or paste a path; the window says how many Word files and PDFs it found and whether a shared index exists, so a wrong pick shows straight away |
| Skip folders named / containing | same (`skip_named`, `skip_containing`) | Comma-separated, case ignored, any depth. The tool's own image folders and hidden folders are always skipped |
| Show pictures | same (`show_images`) | On by default |
| Re-read manual | button | Deletes this computer's copy of the index and pictures, so the Word files are read again on Save |
| Window size and place | same (`window`) | Saved when the window closes |

A firm-wide default folder (so new users don't have to pick one) is a possible next step, for example from a small settings file in the extension.

## Window or dockable panel?

| | Modeless window (v0.1) | Dockable pane |
| --- | --- | --- |
| Feels like | A floating reference window; can sit on a second monitor | Part of Revit, docks beside Properties / Project Browser |
| pyRevit support | `forms.WPFWindow(...).show()` | `forms.WPFPanel` subclass registered in the extension's `startup.py` with `forms.register_dockable_panel`; the button calls `forms.open_dockable_panel` (**GUESS**: names from memory of pyRevit's source, to verify) |
| Cost | Simple; iterate fast | Must register at Revit startup (needs a restart to see changes); docking state is Revit's |

Plan: start with the window to settle the UX, then move to a pane. The XAML keeps everything in one `RootGrid` so the same layout can go into a `WPFPanel` later without redesigning.

## Search

- A plain scan over every section: all words must appear, any order, case-insensitive. `"quoted phrase"` must appear as typed.
- Score: title hits ×20, body hits capped at 10 per word, shallower headings win ties. Top 200 shown.
- Runs 250 ms after typing stops. A manual of a few thousand pages is a few MB of text; the scan should take well under a second (**GUESS** for IronPython; an inverted word index is the next step if it lags).
- A doc filter narrows search and the tree to one document.

Ideas for later: synonyms ("GWB" = "gypsum board"), searching only titles, recent / favourite sections.

## Caching

- `index.py` stores every file's size and modified time; only changed files are re-read.
- **Shared index** (`_manual_index.json` next to the manual) built by whoever publishes the manual: everyone opens instantly and PDFs work. **Per-user index** in `%APPDATA%\pyRevit\FlyLowBeTools\` for Word files that changed since, or when there's no shared one.
- The manual folder is remembered per user in pyRevit's config (asked for the first time).

## Files

| File | What |
| --- | --- |
| `FlyLowBeTools.tab/Standards.panel/Standards Manual.pushbutton/` | The button |
| `lib/flylow_manual/model.py` | Section tree helpers (pure Python, tested) |
| `lib/flylow_manual/docx_reader.py` | Word → section tree, with pictures (pure Python, tested) |
| `lib/flylow_manual/docx_numbering.py` | Word list numbering from numbering.xml (pure Python, tested) |
| `lib/flylow_manual/images.py` | Picture files and markers (pure Python, tested) |
| `lib/flylow_manual/pdf_reader.py` | PDF → section tree via pypdf (CPython, tested) |
| `lib/flylow_manual/index.py` | Build / load / save / staleness of the manual index (tested) |
| `lib/flylow_manual/search.py` | Search, snippets, highlight spans (tested) |
| `lib/flylow_manual/viewer_window.py`, `.xaml` | The window (IronPython, untested) |
| `lib/flylow_manual/settings_window.py`, `.xaml` | The settings window (IronPython, untested) |
| `lib/flylow_manual/app.py` | Entry point: settings, index, window (IronPython, untested) |
| `dev/make_standards_manual_icon.py` | Icon generator |
| `dev/build_manual_index.py` | Builds the shared index outside Revit: `python dev/build_manual_index.py "\\server\...\Manual"` |
| `tests/standards_manual/` | 11 tests; they build real .docx files (python-docx, plus hand-written numbering XML) and bookmarked PDFs with pictures (reportlab) to read back |

Not done yet: the dockable pane, a keyboard hint and "?" in the status bar (docs/ui-standards.md §5), a firm-wide default folder, jumping to the page or heading in "Open original", PDF page snapshots, and a test in Revit.

## Testing (in Revit 2025)

1. Check out the `standards-manual` branch in your FlyLowBeTools extension folder (`git fetch` then `git checkout standards-manual`), then reload pyRevit.
2. Click **Standards Manual**. Settings opens: browse to a copy of the manual (a few Word files is plenty). The line under the path should count the files. Save.
3. Check the Contents tree against Word's Navigation pane: same headings, same nesting, numbers as Word shows them.
4. Pick a section with pictures and exhibits. Note any that are missing, blank or the wrong size (EMF ones especially).
5. Search for a few things you'd look up for real. Are the top results the right ones?
6. For PDFs: on a machine with Python 3, `pip install pypdf`, then `python dev/build_manual_index.py "<manual folder>"`, and reopen. Compare the PDF's headings and pictures with the Word version's.
7. Shift-click the button: Settings should open, and saving a different folder should reload the open window.

## UX questions to work through

1. After a test run: which source gives better structure, Word or PDF? That decides whether the PDF route gets more work (page snapshots for vector exhibits).
2. When you pick a heading, do you want just that section, or that section plus everything under it (what it does now)?
3. Should the folder have a firm-wide default so new users skip the first-run Settings step?
4. Would **context links** help, for example opening the wall-types section when a wall is selected? That's possible later, via a lookup table from Revit categories or keynotes to headings.
