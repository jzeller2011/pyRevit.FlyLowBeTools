# -*- coding: utf-8 -*-
"""Standards Manual entry point. IronPython only.

    from flylow_manual.app import run
    run(__revit__, shift_click)

Click: open the viewer (or bring the open one to the front).
Shift-click, or Settings... in the viewer: the settings window.
First run with no folder set: the settings window first.

Settings are per user, in pyRevit's config (section CONFIG_SECTION):
    folder        the manual folder
    show_images   "1" / "0"
    window        "left,top,width,height" of the viewer

Loading the manual:
1. The shared index next to the manual (built by
   dev/build_manual_index.py) and this user's own copy are both read;
   the newer one wins.
2. Word files that changed since are re-read here (pictures into the
   user's image folder); changed PDFs can't be (pypdf is CPython only),
   so the status line says to rebuild the shared index.
"""
import hashlib
import os
import shutil
import traceback

import clr

for _name in ("PresentationCore", "PresentationFramework", "WindowsBase",
              "System.Xaml"):
    clr.AddReference(_name)     # WPF isn't loaded until a window opens

from System import AppDomain  # noqa: E402
from System.Windows import WindowStartupLocation, WindowState

from pyrevit import forms, script

from flylow_manual import APP_NAME, TOOL_NAME, CONFIG_SECTION, \
    INDEX_FILENAME, images as IMG, index as IX

LOG = script.get_logger()
APPDOMAIN_KEY = "FlyLowBeTools.StandardsManual.Viewer"


def _alert(text, warn=False, details=None):
    forms.alert(text, title=TOOL_NAME, expanded=details, warn_icon=warn)


# ----- settings --------------------------------------------------------------

def _cfg():
    return script.get_config(CONFIG_SECTION)


def get_folder():
    return _cfg().get_option("folder", u"") or u""


def get_show_images():
    return (_cfg().get_option("show_images", u"1") or u"1") != u"0"


def _save(**values):
    cfg = _cfg()
    for k, v in values.items():
        setattr(cfg, k, v)
    try:
        script.save_config()
    except Exception:
        LOG.debug(traceback.format_exc())


def user_index_path(folder):
    key = hashlib.md5(folder.lower().encode("utf-8")).hexdigest()[:10]
    return os.path.join(os.environ.get("APPDATA", u""), u"pyRevit",
                        APP_NAME, u"manual_index_{0}.json".format(key))


def forget_user_index(folder):
    path = user_index_path(folder)
    for p in (path, IMG.images_dir(path)):
        try:
            if os.path.isdir(p):
                shutil.rmtree(p)
            elif os.path.isfile(p):
                os.remove(p)
        except Exception:
            LOG.debug(traceback.format_exc())


def open_settings(uiapp, owner=None):
    """Show the settings window; True when something was saved."""
    from flylow_manual.settings_window import SettingsWindow
    dlg = SettingsWindow(uiapp, get_folder(), get_show_images(), owner)
    dlg.ShowDialog()
    if not dlg.saved:
        return False
    if dlg.rebuild:
        forget_user_index(dlg.folder)
    _save(folder=dlg.folder, show_images=u"1" if dlg.show_images else u"0")
    return True


# ----- index -----------------------------------------------------------------

def load_index(folder):
    """(index, status text or None). Never raises: problems go in the
    status."""
    shared = os.path.join(folder, INDEX_FILENAME)
    mine = user_index_path(folder)
    idx = None
    for path in (mine, shared):
        try:
            cand = IX.load(path)
        except Exception:
            LOG.debug(traceback.format_exc())
            cand = None
        if cand and (idx is None or cand["built"] > idx["built"]):
            idx = cand
    stale = IX.stale(idx, folder) if idx else IX.list_sources(folder)
    if not stale:
        return idx, None
    new, problems = IX.build(folder, idx, can_read_pdf=False,
                             images_root=IMG.images_dir(mine))
    try:
        IX.save(new, mine)
    except Exception:
        LOG.debug(traceback.format_exc())
    status = None
    if problems:
        status = (u"{0} PDF file(s) changed and need the shared index "
                  u"rebuilt: {1}".format(len(problems),
                                         u", ".join(r for r, _ in
                                                    problems[:3])))
    return new, status


# ----- viewer ----------------------------------------------------------------

def _existing():
    try:
        w = AppDomain.CurrentDomain.GetData(APPDOMAIN_KEY)
        if w is not None and not w.closed:
            return w
    except Exception:
        pass
    return None


def _restore_geometry(win):
    raw = _cfg().get_option("window", u"") or u""
    try:
        left, top, w, h = [float(x) for x in raw.split(u",")]
    except ValueError:
        return
    # GUESS: same on-screen check as Valet Lite would be better; keep simple
    if w >= 500 and h >= 300:
        win.WindowStartupLocation = WindowStartupLocation.Manual
        win.Left, win.Top, win.Width, win.Height = left, top, w, h


def _remember_geometry(win):
    try:
        if win.WindowState == WindowState.Normal:
            _save(window=u"{0},{1},{2},{3}".format(
                int(win.Left), int(win.Top), int(win.Width),
                int(win.Height)))
    except Exception:
        pass
    try:
        AppDomain.CurrentDomain.SetData(APPDOMAIN_KEY, None)
    except Exception:
        pass


def _reload(win):
    folder = get_folder()
    idx, status = load_index(folder)
    win.set_index(idx, folder, status, get_show_images())


def run(uiapp, shift_click=False):
    from flylow_manual.viewer_window import ViewerWindow
    existing = _existing()
    if shift_click:
        if open_settings(uiapp, existing) and existing is not None:
            _reload(existing)
        return
    if existing is not None:
        if existing.WindowState == WindowState.Minimized:
            existing.WindowState = WindowState.Normal
        existing.Activate()
        return
    if not os.path.isdir(get_folder()):
        if not open_settings(uiapp):
            return
    folder = get_folder()
    try:
        idx, status = load_index(folder)
    except Exception:
        _alert(u"The manual couldn't be read.", True,
               traceback.format_exc())
        return

    def settings(win):
        if open_settings(uiapp, win):
            _reload(win)

    win = ViewerWindow(uiapp, idx, folder, settings, _reload, status,
                       get_show_images())
    _restore_geometry(win)
    win.Closing += lambda s, a: _remember_geometry(win)
    AppDomain.CurrentDomain.SetData(APPDOMAIN_KEY, win)
    win.show()          # modeless
