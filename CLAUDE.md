# FlyLowBeTools: notes for Claude

In-house pyRevit extension for Revit 2025, pyRevit 6.4, IronPython 2.7 (no f-strings or type hints; pure-Python modules stay 2/3 compatible so pytest runs under CPython 3). Aaron gives design direction; Claude writes the code to industry best practice. The repo root is the extension (`pyrevit extend ui` installs it straight from GitHub): pyRevit loads `FlyLowBeTools.tab/`, `lib/` and `startup.py`; `docs/`, `tests/` and `dev/` sit beside them and are ignored. See README.md for layout, install and versioning.

## UI rules: apply to every tool

Full standard: [docs/ui-standards.md](docs/ui-standards.md). It applies to every pyRevit tool, new and existing. The non-negotiables:

- **Colours come from `flylow_ui.palette`** (`lib/flylow_ui/palette.py`). Never hard-code a hex value in a tool.
- **Magenta only in two places:** ribbon icons and the "Fly Low, Be Cool" tagline. Dark theme `#FF5CD6`, light theme `#B5158F`. Nowhere else.
- **Ribbon icons:** monochrome magenta line art, transparent background, 96 × 96 px, as `icon.png` (light) and `icon.dark.png` (dark).
- **Windows:** neutral, follow Revit's light/dark theme (dark default), Schedule Master's palette and state-colour meanings.
- **Keyboard hints:** any tool with keyboard shortcuts shows a context hint bottom-left plus a "?" listing every shortcut (see docs/ui-standards.md §5).
- **Tagline:** small magenta text "Fly Low, Be Cool" in the bottom-right corner of every main window (not dialogs). Uses the `Tagline` brush.

## UX rules: apply to every tool

Full standard: [docs/ux-standards.md](docs/ux-standards.md) (how tools behave, checked against NN/g, Microsoft and Autodesk guidance). Follow it on every build and check it on every change. The non-negotiables:

- **Revit's words:** call Revit things by Revit's names, and never reuse a Revit word (view, schedule, filter) for something else.
- **Nothing hidden:** every action works with a visible single click. Double-click, right-click, hover and shortcuts are only extras.
- **Honest boxes:** a search box only filters and says so; creating something is a visible button or row.
- **Grid habits:** click a header to sort, a column menu as well as drag, visible signs when filters or hidden columns are on, layout remembered per user.
- **Windows:** Esc closes, Enter runs the default, Close (not Cancel) on windows that stay open beside Revit.
- **Feedback:** status after each action, progress for long runs, and no blank grids (say why it's empty and what to do).
- **Mistakes:** each write is one Revit undo step; confirm only big or permanent actions, with buttons that name the outcome; errors say what, where and how to fix.

When work touches an existing tool that doesn't meet these rules yet, bring it in line as part of that work (and list any gap left over in docs/ui-standards.md or docs/ux-standards.md).

## Workflow

- **Verify before designing.** Before proposing a tool design, read [docs/capabilities/](docs/capabilities/README.md) for every program involved, look up anything missing in official docs and add it there with a source. Mark each capability claim in a proposal as Verified (with link), Inferred or Untested. Never present general knowledge as fact.
- New tool = pushbutton folder under a panel, a page in `docs/`, tests in `tests/<tool>/`.
- Shared code goes in `lib/` (on every bundle's path). Give packages a unique prefix (`flylow_`) so they never clash with pyRevit's own libraries.
- Work on a branch, open a pull request, merge to `main`.
- Coding session handoffs go in `docs/handoffs/` as `YYYY.MM.DD Handoff - <Topic>.md`. A session with no coding (planning, office rollout, Revit standards, Drive organisation) writes its handoff in Aaron's Drive instead: `02_Programming/20_FlyLowBeTools/90_Handoffs`. Specs, test captures and rollout material also live in that Drive folder; code and docs stay here.
- Run `python3 -m pytest` before committing.
