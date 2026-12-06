# -*- coding: utf-8 -*-
"""Standards Manual entry point. IronPython only.

    from flylow_manual.app import run
    run(__revit__, shift_click)

Click: open the viewer (or bring the open one to the front).
Shift-click, or Settings... in the viewer: the settings window.
First run with no folder set: the settings window first.

Settings are per user, in pyRevit's config (section CONFIG_SECTION):
    folder           the manual folder
    skip_named       sub-folders to skip by whole name ("Archive, Old")
    skip_containing  sub-folders to skip by part of the name ("old")
    show_images      "1" / "0"
    window           "left,top,width,height" of the viewer

Loading the manual never blocks Revit: the window opens at once and a
background thread (Loader) does the rest:
1. Read the shared index next to the manual (dev/build_manual_index.py)
   and this user's own copy; the newer one is shown straight away.
2. List the manual's files (minus skipped folders) and re-read Word files
   that are new or changed, pictures into the user's image folder.
   Progress shows in the status bar; Stop reading stops after the
   current file. Changed PDFs can't be read here (pypdf is CPython only).
3. Save the user's index every SAVE_SECONDS and at the end, so stopping
   or closing Revit keeps what's been read; next time carries on.
Nothing is ever written to the manual folder from Revit.
"""
import hashlib
import os
import shutil
import time
import traceback

import clr

for _name in ("PresentationCore", "PresentationFramework", "WindowsBase",
              "System.Xaml"):
    clr.AddReference(_name)     # WPF isn't loaded until a window opens

from System import Action, AppDomain  # noqa: E402
from System.Threading import Thread, ThreadStart  # noqa: E402
from System.Windows import WindowStartupLocation, WindowState  # noqa: E402

from pyrevit import forms, script  # noqa: E402

from flylow_manual import APP_NAME, TOOL_NAME, CONFIG_SECTION, \
    INDEX_FILENAME, images as IMG, index as IX  # noqa: E402

LOG = script.get_logger()
APPDOMAIN_KEY = "FlyLowBeTools.StandardsManual.Viewer"
SAVE_SECONDS = 15        # save the user's index at most this often
REFRESH_EVERY = 20       # show newly read files every N files (UX: tune)


def _alert(text, warn=False, details=None):
    forms.alert(text, title=TOOL_NAME, expanded=details, warn_icon=warn)


# ----- settings --------------------------------------------------------------

def _cfg():
    return script.get_config(CONFIG_SECTION)


def _opt(name, default=u""):
    return _cfg().get_option(name, default) or default


def get_folder():
    return _opt("folder")


def get_show_images():
    return _opt("show_images", u"1") != u"0"


def get_skip():
    return IX.Skip.from_text(_opt("skip_named"), _opt("skip_containing"))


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
    dlg = SettingsWindow(uiapp, get_folder(), get_show_images(), owner,
                         _opt("skip_named"), _opt("skip_containing"))
    dlg.ShowDialog()
    if not dlg.saved:
        return False
    if dlg.rebuild:
        forget_user_index(dlg.folder)
    _save(folder=dlg.folder, show_images=u"1" if dlg.show_images else u"0",
          skip_named=dlg.skip_named, skip_containing=dlg.skip_containing)
    return True


# ----- loading in the background ---------------------------------------------

def cached_index(folder):
    """The newer of the shared and the user's index, or None."""
    best = None
    for path in (user_index_path(folder),
                 os.path.join(folder, INDEX_FILENAME)):
        try:
            cand = IX.load(path)
        except Exception:
            LOG.debug(traceback.format_exc())
            cand = None
        if cand and (best is None or cand["built"] > best["built"]):
            best = cand
    return best


class Loader(object):
    """Reads the manual on a background thread and reports to the window
    through its Dispatcher. Every step is wrapped: an exception escaping
    a background thread would take Revit down with it."""

    def __init__(self, win, folder, skip):
        self.win = win
        self.folder = folder
        self.skip = skip
        self.stopping = False
        self._last_save = 0.0
        self._read = 0                   # files read so far
        self._seen = 0                   # changed files reached so far
        self.thread = None

    def start(self):
        self.win.on_stop_cb = self.stop
        self.win.set_busy(True)
        self.thread = Thread(ThreadStart(self._run))
        self.thread.IsBackground = True     # never keeps Revit open
        self.thread.Start()

    def stop(self):
        self.stopping = True

    # -- on the UI thread --

    def _post(self, fn):
        def safe():
            try:
                if not self.win.closed:
                    fn()
            except Exception:
                LOG.debug(traceback.format_exc())
        try:
            self.win.Dispatcher.BeginInvoke(Action(safe))
        except Exception:
            pass

    def _show(self, index, status=None):
        images = get_show_images()
        self._post(lambda: self.win.set_index(index, self.folder, status,
                                              images))

    def _status(self, text):
        self._post(lambda: self.win.set_status(text))

    def _done(self):
        self._post(lambda: self.win.set_busy(False))

    # -- on the background thread --

    def _stop_now(self):
        return self.stopping or self.win.closed

    def _run(self):
        try:
            self._work()
        except Exception:
            LOG.debug(traceback.format_exc())
            self._status(u"Reading the manual failed. Turn on pyRevit's "
                         u"debug mode and open it again to see why.")
        finally:
            self._done()

    def _work(self):
        mine = user_index_path(self.folder)
        self._status(u"Opening the manual...")
        idx = cached_index(self.folder)
        if idx:
            self._show(idx, u"Checking the manual for changes...")
        else:
            self._status(u"Listing the manual's files (first time)...")
        sources = IX.list_sources(self.folder, self.skip,
                                  should_stop=self._stop_now)
        if self._stop_now():
            return self._finish(idx, None, stopped=True)
        changed = IX.stale(idx, self.folder, self.skip, sources) \
            if idx else sources
        if not changed:
            return self._finish(idx, None)
        total = len(changed)
        todo = set(changed)

        def progress(n, count, rel):
            if rel not in todo:
                return                   # unchanged: reused, no reading
            self._seen += 1
            self._status(u"Reading {0} of {1} changed file(s): {2}".format(
                self._seen, total, rel))

        def on_doc(so_far):
            self._read += 1
            now = time.time()
            if now - self._last_save > SAVE_SECONDS:
                self._save_index(so_far, mine)
                self._last_save = now
            if self._read == 1 and not idx or \
                    self._read % REFRESH_EVERY == 0:
                self._show(so_far, None)

        new, problems = IX.build(
            self.folder, idx, can_read_pdf=False, progress=progress,
            images_root=IMG.images_dir(mine), skip=self.skip,
            should_stop=self._stop_now, on_doc=on_doc, sources=sources)
        self._save_index(new, mine)
        self._finish(new, problems, stopped=new.get("partial"))

    def _save_index(self, index, path):
        try:
            IX.save(index, path)
        except Exception:
            LOG.debug(traceback.format_exc())

    def _finish(self, index, problems, stopped=False):
        notes = []
        if stopped:
            notes.append(u"Stopped. What's been read is kept; Refresh "
                         u"reads the rest.")
        pdfs = [r for r, _ in (problems or [])
                if r.lower().endswith(u".pdf")]
        others = [r for r, _ in (problems or [])
                  if not r.lower().endswith(u".pdf")]
        if pdfs:
            notes.append(u"{0} PDF(s) changed and need the shared index "
                         u"rebuilt.".format(len(pdfs)))
        if others:
            notes.append(u"{0} file(s) couldn't be read: {1}".format(
                len(others), u", ".join(others[:3])))
        self._show(index or {"docs": []}, u" ".join(notes) or None)


# ----- viewer ----------------------------------------------------------------

def _existing():
    """The viewer that's open now, or None. The slot lives as long as
    Revit, across pyRevit reloads, so it can hold a window from an older
    run that never opened or was left behind: only a window that's on
    screen (IsLoaded and visible) counts, anything else is cleared."""
    try:
        w = AppDomain.CurrentDomain.GetData(APPDOMAIN_KEY)
    except Exception:
        return None
    if w is None:
        return None
    try:
        if w.IsLoaded and w.IsVisible and not getattr(w, "closed", False):
            return w
    except Exception:
        pass
    try:
        AppDomain.CurrentDomain.SetData(APPDOMAIN_KEY, None)
    except Exception:
        pass
    return None


def _restore_geometry(win):
    raw = _opt("window")
    try:
        left, top, w, h = [float(x) for x in raw.split(u",")]
    except ValueError:
        return
    if w >= 500 and h >= 300:
        win.WindowStartupLocation = WindowStartupLocation.Manual
        win.Left, win.Top, win.Width, win.Height = left, top, w, h


def _on_closing(win):
    loader = getattr(win, "loader", None)
    if loader is not None:
        loader.stop()               # the thread stops after its file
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


def _load(win):
    """(Re)load the manual into win in the background."""
    old = getattr(win, "loader", None)
    if old is not None:
        old.stop()
    folder = get_folder()
    win.folder = folder
    win.show_images = get_show_images()
    win.loader = Loader(win, folder, get_skip())
    win.loader.start()


def run(uiapp, shift_click=False):
    from flylow_manual.viewer_window import ViewerWindow
    existing = _existing()
    if shift_click:
        if open_settings(uiapp, existing) and existing is not None:
            _load(existing)
        return
    if existing is not None:
        try:
            if existing.WindowState == WindowState.Minimized:
                existing.WindowState = WindowState.Normal
            existing.Activate()
            return
        except Exception:
            LOG.debug(traceback.format_exc())   # open a fresh one instead
    if not os.path.isdir(get_folder()):
        if not open_settings(uiapp):
            return

    def settings(win):
        if open_settings(uiapp, win):
            _load(win)

    win = ViewerWindow(uiapp, None, get_folder(), settings, _load,
                       u"Opening the manual...", get_show_images())
    win.loader = None
    _restore_geometry(win)
    win.Closing += lambda s, a: _on_closing(win)
    win.show()          # modeless
    AppDomain.CurrentDomain.SetData(APPDOMAIN_KEY, win)   # once it's shown
    _load(win)
