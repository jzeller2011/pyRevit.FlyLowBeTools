# UI standards

Every FlyLowBeTools tool should look like part of one toolbar. How tools behave (wording, clicks, grids, windows, errors) is in [ux-standards.md](ux-standards.md). These rules apply to **every pyRevit tool**, new and existing. When a change touches a tool that doesn't meet them yet, bring it in line in the same piece of work.

Known gap: Valet Lite keeps its own window palette; apart from the tagline magenta, its colours don't come from `flylow_ui.palette` yet.

Known gap: Standards Manual (v0.4) has keyboard shortcuts (Ctrl+F, Esc, Down) but no status-bar hint or "?" yet (section 5).

The colours live in one file: [`lib/flylow_ui/palette.py`](../lib/flylow_ui/palette.py). Import from it; never retype a hex value in a tool.

```python
from flylow_ui import palette   # pyRevit puts the extension lib/ on the path
```

## 1. Magenta goes in two places only

| Where | Dark theme | Light theme |
| --- | --- | --- |
| Ribbon icons | `#FF5CD6` (`icon.dark.png`) | `#B5158F` (`icon.png`) |
| "Fly Low, Be Cool" tagline | `#FF5CD6` | `#B5158F` |

Nothing else is magenta: no buttons, accents, highlights, cell states or borders. Keeping it rare keeps it a signature.

Why two values: one magenta can't read well on both ribbons. Each value clears 3:1 against its ribbon (the minimum for icons, WCAG 2.1 SC 1.4.11) and 4.5:1 against its window background (the minimum for small text, WCAG 2.1 SC 1.4.3). `tests/flylow_ui/test_palette.py` checks both ratios.

## 2. Ribbon icons

- **One colour, line art.** The whole icon is drawn in the theme's magenta on a transparent background: no fills of other colours, no gradients, no shadows.
- **Two files per button:** `icon.png` (light ribbon, `palette.ICON_COLORS["icon.png"]`) and `icon.dark.png` (dark ribbon). pyRevit picks the right one.
- **Draw at 96 × 96 px**, centred, with an even stroke weight across the set. pyRevit scales down to the ribbon's 32 px (large) and 16 px (small) buttons.
- **Readable at 16 px.** One idea per icon. If it needs a label to make sense at small size, simplify it.
- **Layout like a good ribbon:** small buttons with text labels, grouped in named panels by task, with pulldowns for related tools.

## 3. Windows

- **Follow Revit's theme** (light or dark, dark by default), including the title bar, as Schedule Master does. Every colour comes from `palette.PALETTES[theme]`.
- **Main windows reopen where they were closed** (position, size, maximised) with `flylow_ui.window_place`, as long as that spot is still on a connected monitor; otherwise they open centred. Schedule Master and Valet Lite do this.
- **Dialogs open centred on Revit** (`WindowStartupLocation="CenterOwner"`). One exception: NoMoreCopy1's rename box opens centred on the Project Browser, like Revit's own Sheet Title and Rename boxes, kept on that monitor. It falls back to centred on Revit when the panel is closed. Keep it to that box: the other windows are big and get moved anyway, and Valet Lite and Schedule Master usually stay open while you work.
- **Neutral UI.** The accent for buttons, selection and focus is the existing blue (`Accent`), not magenta.
- **Side-pane sections** (Schedule Master's parameter pane) use `PaneSection` panels with a thin left edge from `palette.PANE_EDGES`. Edge colours mark which group you're in and never mean a state. Reuse them for any grouped side pane.
- **State colours keep one meaning everywhere** (see `palette.STATE_MEANINGS`): edited, locked, owned by another user, invalid, conflict, pending, skipped, left. Reuse them; don't give a state colour a new meaning in a new tool.

### Shared theme code

`flylow_ui.theme` does the window setup in one call, so new tools don't copy it:

```python
from flylow_ui import theme
theme.load_styles(window)                 # shared control styles (flylow_ui/styles.xaml)
theme.apply(window, theme.revit_theme())  # palette brushes, title bar, tooltip timing
```

`styles.xaml` holds no colour values; every brush comes from the palette. Because the styles are merged after the window's XAML loads, refer to them with `DynamicResource`, not `StaticResource`.

### Tooltips

Give every option and input a short, plain tooltip (one or two sentences, an example where it helps). `theme.apply` sets the timing for the whole window: tooltips appear after about 1 second (`TOOLTIP_DELAY_MS`), so they don't pop up while the mouse is just passing, and stay for 20 seconds.

## 4. The tagline

Every **main window** carries "Fly Low, Be Cool" in small text, bottom-right corner. Not on dialogs, prompts, error messages or the review/confirm windows.

```xml
<!-- last child of the window's root Grid, spanning all rows and columns -->
<TextBlock Text="Fly Low, Be Cool"
           Foreground="{DynamicResource Tagline}"
           FontSize="10"
           HorizontalAlignment="Right" VerticalAlignment="Bottom"
           Margin="0,0,10,6"
           IsHitTestVisible="False"
           Grid.RowSpan="99" Grid.ColumnSpan="99"/>
```

- If the window ends in a status bar, dock the tagline as the bar's right-most item instead (Schedule Master, Valet Lite), so status text can never run under it.
- Use `palette.TAGLINE` if the text is set from code.
- Full opacity only (fading it drops it below the text contrast minimum).
- It must never cover a control or the status bar text; add bottom padding if it would.

## 5. Keyboard hints

If a window has keyboard shortcuts, people should never have to guess them.

- **Bottom-left of the status bar:** a short hint for what's selected right now, in `Key action · Key action` form (`Del delete rows · Ctrl+Z undo`). It changes with the selection and while a cell is being edited. Muted text (`FgMuted`), never magenta.
- **A "?" beside it** whose tooltip lists every shortcut, one per line.
- **Search boxes say how to reach them** in their placeholder when typing anywhere focuses them ("Type anywhere to search").
- Small dialogs whose only keys are Enter and Esc (NoMoreCopy1's rename box) show the hint line bottom-left and skip the "?": there's nothing more to list.
- Keep the hint text in a pure-Python module so tests can check it (Schedule Master: `schedule_master/hints.py`).

## Checklist (new tools, and existing tools when touched)

- [ ] Imports colours from `flylow_ui.palette`; no hex values in the tool
- [ ] `icon.png` and `icon.dark.png`, monochrome magenta, 96 × 96 px
- [ ] Main window follows Revit's theme and shows the tagline bottom-right
- [ ] No magenta anywhere else
- [ ] State colours used with their standard meaning
- [ ] Shortcuts shown in a bottom-left hint and a "?" list
- [ ] Window set up with `flylow_ui.theme`; tooltips on every option and input
- [ ] Main window reopens where it was closed (`flylow_ui.window_place`)
- [ ] Passes the [UX standards checklist](ux-standards.md#checklist-new-tools-and-existing-tools-when-touched)

## UX checklist gaps

The UX checklist (docs/ux-standards.md) applies to every tool. What an existing tool still misses once it has been brought in line:

**Schedule Master 3.6.0**

- Esc closes the dropdown and cancels a cell edit, but doesn't close the window.
- On a Revit schedule, a moved column order lasts only while the window is open; column widths and the grid's header-click sort aren't remembered. (Builder keeps column order and sort in the workspace.)
- The Save workspace and Make Revit schedule name prompts are pyRevit's own dialog (OK button, no default focus control of ours).
- Builder's Category and Workspace lists keep their own search box; Not shown's search filters only that group.
- Long reads show "Loading..." but no progress bar past 10 seconds.


**ColorSchemeCopy 0.1.1**

- It's a dialog, so it opens centred on Revit and doesn't remember its size.

**Super Align 0.2.0**

- No default button, so Enter does nothing (every button acts on the selection; there's no single main action).
- The align and distribute buttons are pictures only, named in their tooltips, to keep the palette small (Aaron, 2026-12-11).
- It always opens in Revit's bottom-left corner instead of where it was last closed (Aaron's choice); only its size is remembered.

**MatList 0.1.1**

- A scan shows "Scanning…" but no progress bar, even on a very large model.

**Rename&Dup 1.2.3**

- Typing a name in the preview takes a second click on a selected row (or double-click, or F2); there's no one-click edit button.
- Column widths and header-click sort in both grids aren't remembered.

**NoMoreCopy1 1.2.1**

- None known.

**Update & Reload 1.2.1**

- Shift+click (reload without updating) has no button of its own; pyRevit's own Reload does the same thing.

**Tab Layouts 0.1.1**

- The Load window is resizable but opens centred each time instead of where it was last closed.

**Valet Lite 2.5.2**

- Library scans show status text, not a progress bar.
- Colours come from its own palette (see the known gap at the top of this page).

**Print Set 0.6.1**

- The sheet list sorts by header click, but the sort, column widths and column order aren't remembered, and there's no column menu.
- Settings is a dialog, so it opens centred on Revit and doesn't remember its size.
- Notices are pyRevit's alert box (titled "Print Set - ..."), not a Revit TaskDialog.
- Opening the print window reads the model and scans the sheet folders with no busy note; on a slow share this may pass 10 s (Untested).
- During one long Revit call (a combined export) the run window can't redraw: Revit is busy. It says so and catches up when the call ends.
- "Print" is the office's word for it; Revit calls the same thing Export PDF.

**Standards Manual 0.4.1**

- The viewer remembers its spot with its own code, not `flylow_ui.window_place`, so a spot on a monitor that's gone isn't checked the same way.
- Settings is a dialog: opens centred, size not remembered.
- Esc with text in the search box clears it; whether pyRevit's own Esc handling then also closes the window is Untested.
- Reading the manual shows status text and a Stop button, not a progress bar.

