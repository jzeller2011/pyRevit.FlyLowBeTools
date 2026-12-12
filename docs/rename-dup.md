# Rename&Dup

Duplicate and rename Project Browser items in one window. Tick the views, sheets, legends, schedules or group types you want, choose how Revit should copy them, set the naming rules, check the live preview and click **Duplicate**. It can also rename items without copying them.

The usual job takes three steps: select items in the Project Browser, open Rename&Dup, type a suffix, then click Duplicate. The window remembers your last settings, so a repeat job is open and click.

Targets Revit 2025, pyRevit 6.4, IronPython 2.7. Version 1.2.3.

## Install

Rename&Dup is part of the FlyLowBeTools extension (see the repo README). It's the **Rename&Dup** button on the **Views** panel, in the folder `FlyLowBeTools.tab/Views.panel/RenameDup.pushbutton`. It uses two shared packages from the extension's `lib/` folder: `flylow_rename` (the rename engine) and `flylow_ui` (colours and theme).

After pulling an update, click pyRevit → **Reload**.

## Use

```
┌ Rename&Dup ─────────────────────────────────────────────────────────┐
│ Mode [Duplicate|Rename only]                                        │
├──────────────────────┬──────────────────────────────────────────────┤
│ ITEMS                │ DUPLICATE OPTIONS                            │
│ [Filter by name   ]  │  Copies of each [3]⇕                         │
│ [All kinds ▾] ☑Ticked│  Views   (•) Duplicate ( ) Detailing ( ) Dep │
│ ☑ Level 1 - Plan     │  Groups  ☐ Swap selected ☐ Nested too        │
│ ☑ Level 2 - Plan     ├──────────────────────────────────────────────┤
│ ☑ A101 - Plans       │ RENAME  [Views|Sheet number|...|Group types] │
│ ☑ Unit A             │ Rule     │ Prefix [OPT {#} ] Suffix [      ] │
│                      │ groups*  │ Find [    ] Replace [    ]        │
│                      │ Main · 4 │ ☐ Full [{name}     ] [Insert token]│
│                      │ Opt B · 2│ Case [Keep] ☑ Remove " Copy 1"    │
│                      │ [name][x]│ Counter {#} [Letters A B C] start 1│
│                      ├──────────────────────────────────────────────┤
│                      │ PREVIEW [New rule group from selection] [▾]  │
│                      │  Type · Original · New · Rule group · Opt…   │
├──────────────────────┴──────────────────────────────────────────────┤
│ 6 to create · 1 name clash   [Fix name clashes] [Cancel] [Duplicate]│
└ ? Space tick selected · …                          Fly Low, Be Cool ┘
  * The Rule groups list shows only once you've made a rule group.
```

1. **Pick items.** Anything selected in the Project Browser opens ticked, with **Ticked only** switched on. Viewports selected on a sheet tick their views. Groups selected in the model tick their group type (an attached detail group ticks its model group). With nothing selected, the list shows every item, unticked.
   - Type in the filter box to search names. The kind dropdown narrows the list to views, sheets, legends, schedules, model groups or detail groups.
   - Select several rows and press **Space** to tick or untick them together. **Tick shown** and **Untick shown** act on the list as it's filtered.
2. **Choose the mode.** **Duplicate** makes copies; **Rename only** renames the ticked items themselves.
3. **Duplicate options.** **Copies of each** (1 to 50) makes several copies of every item. Type a number, click the small up and down arrows beside the box (hold to keep counting), or press Up and Down while the box has focus; it never goes below 1. Below it, only the kinds you've ticked show up.
   - **Views, legends and schedules:** Duplicate, With Detailing or As Dependent. A row that Revit can't copy that way (for example a drafting view as dependent) is marked *Skipped* and doesn't stop the rest.
   - **Sheets:** Empty sheet or With sheet detailing, and **Placed views:** don't copy, Duplicate, With Detailing or As Dependent. Copying placed views always copies the sheet's detailing too, because Revit requires it. Legends and schedules aren't copied; the new sheet shows the same ones.
   - **Groups:** each copy is a new group type in the Project Browser, not placed in the model. See [Model and detail groups](#model-and-detail-groups).
   - **One row different:** select rows in the preview and pick an option from **Selected rows** (views only).
4. **Set the rename rules.** The preview updates as you type. The tabs give each kind its own rules:
   - **Views:** views, legends and schedules.
   - **Sheet number** and **Sheet name:** sheets, separately.
   - **Views on sheets:** views copied with a sheet. By default they get the same suffix as the sheet name; untick that to give them their own rules.
   - **Group types:** model and detail group types.
   - **Attached & nested:** attached detail groups, and nested groups when they're copied too. By default they get the same suffix as the group type; untick that to give them their own rules.
5. **Give some rows different rules (rule groups).** See [Rule groups and typed names](#rule-groups-and-typed-names).
6. **Check the preview.** Rows are coloured by status; click a row and the line under the preview says why (hovering shows it too). **Duplicate** (or **Rename**) stays greyed out until nothing is invalid or clashing. **Fix name clashes** adds (2), (3) ... to clashing names.
7. **Run.** The window closes, the changes are made, and a summary lists anything that didn't work. **Ctrl+Z** undoes the whole batch.

## Rename rules

Rules run in this fixed order, which is also shown under the rules:

1. **Start from** the original name, or from the **Full** pattern if it's ticked.
2. **Remove " Copy 1"** strips the ending Revit adds to copies (on by default).
3. **Find / Replace.** Matching ignores capitals unless **Match case** is ticked. Leave Replace empty to delete the found text.
4. **Prefix / Suffix** are added.
5. **Case:** Keep, UPPER, Title (first letter of each word; acronyms like HVAC are left alone) or lower.

### Tokens

Tokens work in the Full pattern, Prefix, Suffix and Replace boxes. Use **Insert token** to put one where the cursor is in the last box you typed in.

| Token | Value |
| --- | --- |
| `{name}` | original name (after Remove " Copy 1") |
| `{#}` | counter |
| `{level}` | the view's level |
| `{number}`, `{sheetname}` | for a sheet, its own number and name. For a view, the sheet it's placed on. In **Views on sheets** rules, the *new* sheet. |
| `{template}` | the view template's name |
| `{group}` | in **Attached & nested** rules, the model group's *new* name, e.g. `{group} - Furniture` |
| `{param:Name}` | any parameter, e.g. `{param:Title on Sheet}` |

A token with no value for an item (a drafting view has no level) or a misspelled token marks that row *Invalid*, so nothing is ever silently left blank.

**Counter `{#}`.** With **Copies of each** above 1, it counts the copies of each item. Otherwise it counts down the list. The counter row under the rules sets:
- **Style:** Numbers (1 2 3), Letters (A B C or a b c), or **My list**: your own values separated with commas, e.g. `Existing, Demo, New`. Copy 1 gets the first value, copy 2 the second, and so on. A list that's too short marks the extra rows *Invalid*.
- **Start** and **step.** For letters and lists, start 1 means A or the first value.
- **Digits** (numbers only): 3 gives 001.

For example, three copies with prefix `OPT {#} ` and Letters give OPT A, OPT B, OPT C, all from one rule set. The counter is shared by every rule group.

**Regular expressions.** Click **Advanced** and tick **Find uses regular expressions**. Use `\1`, `\2` in Replace for captured groups. An invalid pattern marks the rows *Invalid*, and clicking the row shows the error under the preview.

### Sheet numbers

Every sheet number in a project must be different. After the number rules run, a number that's already taken is changed using **If taken**:

| Mode | A101 becomes |
| --- | --- |
| Add a letter (default) | A101a, A101b ... |
| Add a point | A101.1, A101.2 ... |
| Next number | A102, or the next free one (A099 becomes A100) |

## Model and detail groups

Model group and detail group types are in the Items list beside views and sheets. They use the same rules, counter, preview and checks, on the **Group types** tab.

- **Rename only** renames the group type, so every placed group of that type shows the new name.
- **Duplicate** makes a new, unplaced group type for each copy (like Duplicate in the type properties).
- **Attached detail groups** show under their model group in the preview and are renamed with it, using the **Attached & nested** rules. When a model group is copied, its attached detail groups are expected to come with it, and those copies are renamed. If Revit doesn't copy them, or names a copy in a way that can't be matched to its original, the summary says so.
- **Swap selected:** select placed groups in the model before you open Rename&Dup, then tick **Swap selected**. After the copy is made, those placed groups switch to it (the first copy, if you make several). It's greyed out when no placed groups were selected.
- **Duplicate nested groups too** (model groups): each copy gets its own copies of the groups nested directly inside it, named with the **Attached & nested** rules, instead of sharing them with the original. Nested groups show under their model group in the preview. Deeper levels stay shared. A group that isn't placed anywhere can't be read, so its nested groups stay shared and the row says so.
- Group type names must be unique among model groups, and separately among detail groups and attached detail groups.
- **Selected rows** (the duplicate option override) doesn't apply to groups.

### How nested copies work, and what to watch for

Revit's API can't edit what's inside a group, so a copy with its own nested groups is rebuilt: Rename&Dup places the copy, ungroups it, switches each nested group to its new copy, groups everything again and gives the new type the copy's name. Things to watch while using it:

- **The origin can move.** Revit picks the rebuilt group's origin. Placed groups swapped to the copy are moved to make up for it, turned with the group. Mirrored groups haven't been checked.
- **No attached detail groups.** The rebuilt copy doesn't keep them; the summary says when that happened.
- **Type parameters** are copied across where Revit lets them be set.

Each group type is one step inside the batch: if anything fails, that one is rolled back and listed in the summary, and the rest carry on. The API facts behind this are in [capabilities/revit-groups.md](capabilities/revit-groups.md).

## Rule groups and typed names

Most jobs need only one rule set: use the counter to tell copies apart. When some rows need different rules, use rule groups. (These are sets of rename rules, not Revit groups.)

- **Make a rule group:** select rows in the preview (Ctrl or Shift for several) and click **New rule group from selection**. The rows move to the new rule group, which starts with a copy of the current rules. Name it in the box under the list (e.g. Option B).
- **Rule groups list:** appears beside the rules once there's more than one rule group. It shows each group and how many rows it has, and scrolls, so many groups fit. Click a group to edit its rules. Clicking a single row in the preview also picks its group. The preview's **Rule group** column shows which rule group each row uses.
- **Delete** removes the selected rule group; its rows go back to **Main**.
- Each rule group has its own rules on every tab. Views copied with a sheet, and attached and nested groups, follow their parent's rule group unless you put them in one themselves.
- **Main** is remembered between sessions; extra rule groups and typed names last until the window closes.

**Typed names.** For a one-off, click a selected row's name in the preview's **New** column (or double-click it, or press F2) and type over it. The name is still checked for invalid characters and clashes, the Rule group column shows *Typed*, and the name stays even if you change the rules. Clear it (or type the rules' name back) to return to the rules. Sheets can't be typed; put them in a rule group instead.

## Checks

- Names and numbers can't be empty or contain a backslash, colon, braces, square brackets, pipe, semicolon, angle brackets, question mark, backtick or tilde.
- Group type names must be unique within their kind (model, detail, attached detail).
- View names must be unique within their view type (two floor plans can't share a name; a floor plan and a ceiling plan can). Legend names must be unique among legends, and schedule names among schedules. Comparisons ignore capitals.
- **Rename only:** an item can take a name another ticked item is giving up, so names can be swapped. In a workshared model, items owned by someone else are marked *Owned* and skipped.

Status colours follow the house meanings (`flylow_ui.palette.STATE_MEANINGS`): invalid, conflict (a name clash), skipped and owned. *No change* rows are greyed out and left alone.

## Hover help

Every option, rule box and token has a short tooltip. Tooltips appear after about one second, so they don't pop up while the mouse is just passing, and stay up for 20 seconds. The timing is set once for every FlyLowBeTools window in `flylow_ui/theme.py` (`TOOLTIP_DELAY_MS`).

## Keyboard

The hint bottom-left says what the keys do where you are; hover the **?** beside it for the full list.

| Key | Does |
| --- | --- |
| Space | tick or untick the selected items |
| Ctrl or Shift + click | select several rows |
| Up / Down in Copies of each | add or take away one copy |
| Click a selected row's New name, double-click or F2 | type a name in the preview's New column |
| Enter / Esc | keep / cancel the typed name |
| Esc | close the window |
| Ctrl+Z in Revit | undo the whole batch afterwards |

The window reopens at the size and spot where you last closed it (centred if that monitor is gone).

## How it runs

- The window only plans. Nothing changes until you click Duplicate or Rename.
- The batch is one Revit transaction group, so one Ctrl+Z undoes it. Each item gets its own transaction inside it: a failure rolls back that item only and appears in the summary.
- Revit warnings during the batch are dismissed rather than shown as pop-ups. Errors roll the item back.
- Sheets are copied with `ViewSheet.Duplicate`. The views Revit copies onto the new sheet are matched to their originals by view type and viewport position, then renamed with the **Views on sheets** rules.

## Where things are kept

- **Last-used settings** (mode, options, every rule set, counter): pyRevit's config, under `RenameDup`, as JSON. A broken or old value falls back to the default.

## If something goes wrong

- **A row says Skipped:** Revit can't copy that item with the chosen option. Pick another option for that row with **Selected rows**.
- **A copied placed view kept Revit's name:** the summary says which one. Rename it in the Project Browser, or run Rename&Dup again in Rename only mode.
- **The preview says something went wrong:** the details are in the pyRevit log (pyRevit → Settings → Logging).

## Code layout

- `FlyLowBeTools.tab/Views.panel/RenameDup.pushbutton/`
  - `rename_dup/app.py`: entry point. Shows the window, saves the settings, runs the batch and shows the summary.
  - `rename_dup/collect.py`: reads views, sheets and group types into the plain item dicts the engine uses.
  - `rename_dup/execute.py`: duplicates and renames in the model.
  - `rename_dup/ui/`: the window (XAML and code).
- `lib/flylow_rename/`: the rename engine (`rules`, `sheetnum`, `plan`, `settings`, `hints`). Pure Python, tested in `tests/rename_dup/`, and reusable by other tools.
- `lib/flylow_ui/theme.py` and `styles.xaml`: the shared WPF theme (palette brushes, title bar, tooltip timing).
- `dev/make_rename_dup_icon.py`: draws the ribbon icons.

## Later

- Saved presets ("Phasing copies", "Enlarged plans"), first per user, then shared with the office.
- More kinds: family types (duplicate and rename), families (rename only).
- Nested group copies more than one level down.
- Selecting the new items in the Project Browser after a run.
