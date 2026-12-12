# pyRevit

How pyRevit loads and runs our tools. We use pyRevit 6.4 with Revit 2025; the docs linked are the "latest" edition at docs.pyrevitlabs.io. The older pyrevit1.readthedocs.io site describes pyRevit 4.5 (2018), so don't rely on it. Status and source rules: see [README.md](README.md).

## 1. Bundles (folders that become buttons)

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| A `.pushbutton` folder holds a script that runs fresh every time the button is clicked. | Verified | [pyRevit: Command bundles](https://docs.pyrevitlabs.io/latest/build-extensions/bundles/command-bundles/) (Official) | 2026-11-30 |
| Other command bundles: `.content` (places a Revit family), `.urlbutton` (opens a link set by `hyperlink:` in bundle.yaml). | Verified | Same page (Official) | 2026-11-30 |
| A `.tab` holds only `.panel` bundles. A `.panel` holds any other bundle. `.stack` holds up to 3 buttons. `.pulldown`, `.splitbutton` and `.splitpushbutton` group buttons. | Verified | [pyRevit: UI bundles](https://docs.pyrevitlabs.io/latest/build-extensions/bundles/ui-bundles/) (Official) | 2026-11-30 |
| A `.smartbutton` runs a `__selfinit__` function when pyRevit loads (for example to set its icon or state); returning False hides the button. NoMoreCopy1 uses one. | Verified | [pyRevit: Advanced bundles](https://docs.pyrevitlabs.io/latest/build-extensions/bundles/advanced-bundles/) (Official; read via a summary, so re-check details) | 2026-11-30 |

## 2. bundle.yaml

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| Keys include `title`, `tooltip`, `author`/`authors`, `help_url`, `highlight` ("new" or "updated"), `context`, `layout`, `min_revit_version`, `max_revit_version`, `is_beta`. | Verified | [pyRevit: Bundle metadata](https://docs.pyrevitlabs.io/build-extensions/bundles/metadata/) (Official) | 2026-11-30 |
| The old `_layout` file is replaced by `layout:` in bundle.yaml. | Verified | [pyRevit: Bundle layout](https://docs.pyrevitlabs.io/latest/build-extensions/bundles/layout/) (Official) | 2026-11-30 |
| Engine options go under `engine:`: `clean`, `full_frame`, `persistent`. The same can be set in the script as `__cleanengine__`, `__fullframeengine__`, `__persistentengine__`. | Verified | [pyRevit: IronPython](https://docs.pyrevitlabs.io/latest/build-extensions/scripting/ironpython/) (Official) | 2026-11-30 |
| `persistent` keeps a script's variables alive after it finishes, which event handlers and non-modal (modeless) windows need. By default pyRevit clears them. | Verified | Same page (Official) | 2026-11-30 |
| `clean` gives a script a fresh engine. Normally engines are reused between runs, so imported modules stay loaded. | Verified | Same page (Official) | 2026-11-30 |

## 3. Python engines

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| IronPython 2.7.12 is the default engine. | Verified | [pyRevit: CPython](https://docs.pyrevitlabs.io/latest/build-extensions/scripting/cpython/) (Official) | 2026-11-30 |
| The CPython engine runs Python 3.12.3 through pythonnet. Use it for packages like numpy or for Python 3 syntax. | Verified | Same page (Official) | 2026-11-30 |
| CPython limits: one interpreter per Revit session; no named indexers (use `get_Parameter(...)`); some pyRevit forms aren't ported. | Verified | Same page (Official) | 2026-11-30 |
| A script picks CPython with a `#! python3` first line. | Untested | Not on the pages read. We use IronPython throughout, so this hasn't mattered. | 2026-11-30 |

## 4. Extensions, lib and startup

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `pyrevit extend ui <name> <repo_url> --branch=<branch>` installs an extension from git. Without `--branch` it uses `master`. The default destination is usually `%appdata%/pyRevit/Extensions`. | Verified | [pyRevit CLI: extensions](https://docs.pyrevitlabs.io/latest/cli/extensions/) (Official) | 2026-11-30 |
| `pyrevit extensions update <name>` updates one; `pyrevit extensions paths add "<folder>"` adds a custom extension folder. | Verified | Same page (Official) | 2026-11-30 |
| For a private repo, `--token` is the preferred sign-in. | Verified | Same page (Official) | 2026-11-30 |
| Custom extension directories can also be added in pyRevit Settings, pointing at the folder that contains the `.extension` folder. | Verified | [pyRevit: Install extensions](https://docs.pyrevitlabs.io/latest/get-started/install-extensions/) (Official) | 2026-11-30 |
| A bundle's `lib/` folder holds modules its script imports. A parent bundle's `lib/` is also on the path for its child bundles. | Verified | [pyRevit: lib and bin](https://docs.pyrevitlabs.io/latest/build-extensions/bundles/lib-and-bin/) (Official) | 2026-11-30 |
| The extension root's `lib/` is on every bundle's path (our `flylow_*` packages rely on this). | Inferred | From the parent-lib rule above; works in practice for every FlyLowBeTools tool | 2026-11-30 |
| A `startup.py` in the extension root runs once when pyRevit starts and on every reload. | Verified | [pyRevit: Startup script](https://docs.pyrevitlabs.io/latest/build-extensions/extensions/startup-script/) (Official) | 2026-11-30 |

## 5. Helper modules

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `revit.Transaction(name)` wraps a Revit transaction as a `with` block: starts, commits, and rolls back if an error is raised. If one is already open it makes a sub-transaction. | Verified | [pyRevit: revit.db.transaction](https://docs.pyrevitlabs.io/latest/reference/pyrevit/revit/db/transaction/) (Official) | 2026-11-30 |
| `revit.TransactionGroup`, `DryTransaction` (a test run that leaves the model untouched) and a `carryout` decorator also exist. | Verified | Same page (Official) | 2026-11-30 |
| `script.get_config()` / `save_config()` store per-tool settings; `script.get_output()` gives the output window; `script.get_logger()` a logger. | Verified | [pyRevit: script module](https://docs.pyrevitlabs.io/reference/pyrevit/script/) (Official) | 2026-11-30 |

## 6. Modeless windows

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| A window left open while Revit is used must make model changes through a Revit `ExternalEvent`, not directly. | Inferred | Revit API rule for modeless dialogs; pyRevit's docs don't cover it. Valet Lite does this and Aaron confirmed it works in Revit (v2.2.0, 2026-10-21). | 2026-11-30 |
| UI must be created on Revit's main (STA) thread. | Verified | [pyRevit: Architecture](https://docs.pyrevitlabs.io/latest/architecture/) (Official) | 2026-11-30 |
| `forms.alert(msg, options=[...])` shows each option as a command link (no OK/Yes/No buttons) and returns the chosen option's text, or None if closed. Schedule Master uses it so questions name their outcome. | Verified | [pyRevit source, forms `alert`](https://github.com/pyrevitlabs/pyRevit/blob/master/pyrevitlib/pyrevit/forms/_ipy.py) (Official source, master branch) | 2026-12-10 |

## 7. Changing a button at runtime and background work

| Claim | Status | Source | Checked |
| --- | --- | --- | --- |
| `pyrevit.coreutils.ribbon.get_current_ui().get_pyrevit_tabs()` lists the tabs pyRevit built; `find_child(name)` finds a button by its name (the bundle folder name) or its ribbon title. `script.get_button()` uses the same calls. | Verified | [pyRevit source: script.py `get_button`](https://github.com/pyrevitlabs/pyRevit/blob/master/pyrevitlib/pyrevit/script.py), [ribbon.py `find_child`](https://github.com/pyrevitlabs/pyRevit/blob/master/pyrevitlib/pyrevit/coreutils/ribbon.py) (Official source code) | 2026-12-03 |
| A found button's `set_icon(path, icon_size=ICON_LARGE)` swaps its icon; `get_rvtapi_object()` returns the Revit `RibbonItem`, whose `ToolTip` can be set. | Verified | [pyRevit source: ribbon.py `_PyRevitRibbonButton`](https://github.com/pyrevitlabs/pyRevit/blob/master/pyrevitlib/pyrevit/coreutils/ribbon.py) (Official source code) | 2026-12-03 |
| `pyrevit.coreutils.git.git_fetch(repo_info)` fetches the current branch's remote with LibGit2Sharp and changes no files. | Verified | [pyRevit source: git.py `git_fetch`](https://github.com/pyrevitlabs/pyRevit/blob/master/pyrevitlib/pyrevit/coreutils/git.py) (Official source code) | 2026-12-03 |
| Revit runs an `IExternalEventHandler.Execute` at the next idle cycle after `Raise()`, and only when no command or edit mode is active. | Verified | [Revit API 2026: ExternalEvent.Raise](https://help.autodesk.com/cloudhelp/2026/ENU/Revit-API-MainReference/files/html/13bf4411-c400-dcd2-458c-7f09357d9ecb.htm), [Revit API guide: External Events](https://help.autodesk.com/cloudhelp/2018/ENU/Revit-API/Revit_API_Developers_Guide/Advanced_Topics/External_Events.html) (Official) | 2026-12-03 |
| `ExternalEvent.Raise()` may be called from a background (non-Revit) thread; that is how worker threads hand results to the main thread. | Inferred | Common practice; the official pages show Raise from a modeless dialog but don't say which threads may call it. Update & Reload's watcher relies on it. | 2026-12-03 |
| External events run with no model open (zero-doc state). | Untested | Not stated in the pages read. | 2026-12-03 |

## Open questions

1. How does a script choose CPython in pyRevit 6.4 (shebang or bundle.yaml key)?
2. Find an official source for the extension-root `lib/` rule and the ExternalEvent rule.
