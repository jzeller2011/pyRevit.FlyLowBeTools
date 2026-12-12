# Update & Reload

Get the latest FlyLowBeTools from GitHub and make it live, without leaving Revit. It's the first button on the tab, on the **FlyLow** panel, in `FlyLowBeTools.tab/FlyLow.panel/Reload.pushbutton`.

Targets Revit 2025, pyRevit 6.4, IronPython 2.7. Version 1.2.1.

## Use

Click **Update & Reload**. It works with no model open.

1. **Update.** It pulls the latest `main` from GitHub into the folder FlyLowBeTools is installed in, wherever that is (an `O:` drive folder is fine). This is the same thing `pyrevit extensions update FlyLowBeTools` does, using pyRevit's own Git engine, so no Git install or sign-in is needed.
2. **Note.** It tells you what happened:
   - **Updated** from one version to the next, with the list of what's new.
   - **Nothing new:** no note, it just reloads.
   - **Couldn't update** (no network, or the cases below): says why, then reloads anyway.
3. **Reload.** It runs pyRevit's own reload, exactly like pyRevit → **Reload**.

**Shift+click** reloads without checking GitHub.

### The update dot

A dot appears at the top right of the button when GitHub has updates the install folder doesn't, and the tooltip's first line says how many ("● 3 updates waiting on GitHub").

- **When it checks:** about 15 seconds after Revit (or a reload) loads pyRevit, then every 30 minutes, on a background thread. A check only fetches: it never changes a file or pulls on its own, and Revit never waits on it.
- **Clearing it:** click Update & Reload. The reload rebuilds the ribbon with the plain icon, and the next check puts the dot back only if updates are still waiting (for example when the update was skipped because files were edited by hand).
- **Offline or GitHub down:** no dot appears from a failed check, and nothing is shown or logged above debug level. A dot already showing stays until a check succeeds.
- **ZIP installs** never get a dot (there's no Git history to compare).

pyRevit's Reload never pulls from GitHub; it only rereads the files already in the install folder. pyRevit's own Update button didn't pick up an install in a custom folder, which is why this button does the pull itself.

### When it won't update

It only ever moves the install folder forward to GitHub's version. It leaves the folder alone, says so, and just reloads when:

- **Files in the install folder were edited by hand.** Updating would overwrite them. Put them back (or copy your edits somewhere safe and discard them) and click again.
- **The folder has commits of its own** that aren't on GitHub (someone committed in the install folder). Updating would need a merge.
- **It wasn't installed with Git** (for example, copied from a ZIP). Reinstall with `pyrevit extend ui` (see the README).

### About the reload

- **Every pyRevit extension reloads**, not only FlyLowBeTools. The ribbon flickers while the tabs are rebuilt.
- **Memory grows a little with each reload**, because Revit can't unload old Python code. That's fine a few times a session; restart Revit if it starts to feel slow.
- **NoMoreCopy1 keeps working**: its listener restarts by itself, in the on/off state you left it in, and the old one is stopped first so you never get two rename boxes.

## Open windows

A reload clears the code behind any FlyLowBeTools window that stays open, so the window would stop responding, and Schedule Master would lose unsaved edits. If **Valet Lite**, **Schedule Master** or **MatList** is open, the button says so and does nothing (no update either). Close them (save Schedule Master's edits first) and click again.

pyRevit's own Reload button doesn't make this check, so prefer this one while those windows are open.

## Development

- Button: `FlyLowBeTools.tab/FlyLow.panel/Reload.pushbutton/script.py`.
- Update rules (pure Python, tested): `lib/flylow_session/update.py`. `decide()` turns the Git facts into update / up to date / skip.
- Git work (IronPython): `lib/flylow_session/gitsync.py`. Finds the repo with `Repository.Discover` from the button's folder, fetches with `pyrevit.coreutils.git.git_fetch`, compares with `CalculateHistoryDivergence`, checks for edited tracked files with `RetrieveStatus` (untracked files ignored), and fast-forwards with a hard reset to the tracking branch only when `decide()` says it's safe. pyRevit's `git_pull` isn't used, because its merge behaviour isn't documented.
- Update dot: `lib/flylow_session/watcher.py` (IronPython) starts from `startup.py` in its own `try` block. A background thread calls `gitsync.behind_by()` (fetch and count only) and hands the count to a Revit `ExternalEvent`, which finds the button on the FlyLowBeTools tab (`ribbon.get_current_ui()`, never pyRevit's own Reload) and swaps the icon and tooltip. What to show is pure Python in `lib/flylow_session/updatecheck.py`. Each load's watcher puts a stop action in the AppDomain slot `FlyLowBeTools.UpdateReload.stop_watcher`; `startup.py` and the button call `watcher.stop_previous()` so an old watcher never outlives a reload and two fetches never overlap.
- Debug lines (pyRevit → Settings → Logging → debug) show `Update: <folder> ahead=… behind=… dirty=…`, and for the dot `Update check: <folder> behind=…` and `Update check: showing behind=…`.
- Open-window check: `lib/flylow_session/__init__.py`. A tool with a modeless window that should block a reload puts the window in an AppDomain slot while it's open, clears the slot when it closes, and adds the slot to `flylow_session.WINDOWS`. Valet Lite uses `ValetLite.MainWindow`; Schedule Master uses `FlyLowBeTools.ScheduleMaster.MainWindow`; MatList uses `FlyLowBeTools.MatList.window`.
- Panel order: `FlyLowBeTools.tab/bundle.yaml` lists the panels left to right. Add every new panel there (a test checks it).
- Icon: `python3 dev/make_reload_icon.py` redraws `icon.png`, `icon.dark.png` and the dot versions `update.png`, `update.dark.png`.
- Tests: `tests/reload/`.

## Not yet tested in Revit

- The fetch and fast-forward on a real install (Aaron's `O:` folder), and the three notes.
- Shift+click reloading without updating.
- The update dot: the background fetch, the ExternalEvent changing the ribbon (including with no model open), and the button being found by name.
- That pyRevit's `git_fetch` needs no credentials for the public repo (it should: the command-line update works).
