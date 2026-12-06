# -*- coding: utf-8 -*-
"""Standards Manual settings. IronPython only.

Opened from Settings... in the viewer, from Shift-click on the button,
and on first run when no folder is set (the Valet Lite pattern).
Modal: closes with .saved True when the user pressed Save, and leaves
the values in .folder, .show_images, .skip_named, .skip_containing and
.rebuild for app.py to store.
"""
import os
import time

import clr

for _name in ("PresentationCore", "PresentationFramework", "WindowsBase",
              "System.Xaml"):
    clr.AddReference(_name)     # WPF isn't loaded until a window opens

from System.Windows.Interop import WindowInteropHelper  # noqa: E402

from pyrevit import forms

from flylow_manual import TOOL_NAME, INDEX_FILENAME, index as IX

COUNT_LIMIT = 1000        # stop counting files after this many
COUNT_SECONDS = 3.0       # ... or after this long
MANY_FILES = 200          # GUESS: more than a manual usually has

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "settings_window.xaml")


class SettingsWindow(forms.WPFWindow):

    def __init__(self, uiapp, folder, show_images, owner=None,
                 skip_named=u"", skip_containing=u""):
        forms.WPFWindow.__init__(self, XAML)
        try:
            from flylow_ui import theme
            theme.load_styles(self)
            theme.apply(self, theme.revit_theme())
        except Exception:
            pass
        try:
            if owner is not None:
                self.Owner = owner
            else:
                WindowInteropHelper(self).Owner = uiapp.MainWindowHandle
        except Exception:
            pass
        self.Title = u"{0} - Settings".format(TOOL_NAME)
        self.saved = False
        self.rebuild = False
        self.FolderBox.Text = folder or u""
        self.ImagesBox.IsChecked = bool(show_images)
        self.NamedBox.Text = skip_named or u""
        self.ContainingBox.Text = skip_containing or u""
        self.FolderBox.LostFocus += self.on_folder_typed
        self.CountButton.Click += self.on_folder_typed
        self.BrowseButton.Click += self.on_browse
        self.RebuildButton.Click += self.on_rebuild
        self.SaveButton.Click += self.on_save
        self.CancelButton.Click += self.on_cancel
        self._describe()

    # ----- values ---------------------------------------------------------

    @property
    def folder(self):
        return (self.FolderBox.Text or u"").strip().strip(u'"')

    @property
    def show_images(self):
        return bool(self.ImagesBox.IsChecked)

    @property
    def skip_named(self):
        return (self.NamedBox.Text or u"").strip()

    @property
    def skip_containing(self):
        return (self.ContainingBox.Text or u"").strip()

    def _describe(self):
        """What's in the folder, so a wrong pick shows straight away."""
        folder = self.folder
        if not folder:
            self.FoundText.Text = u"No folder chosen yet."
            return
        if not os.path.isdir(folder):
            self.FoundText.Text = u"This folder can't be found."
            return
        # Capped (files and seconds) so a huge network folder can't hang
        # Revit here; the full count happens in the background later.
        start = time.time()
        skip = IX.Skip.from_text(self.skip_named, self.skip_containing)
        try:
            files = IX.list_sources(
                folder, skip, limit=COUNT_LIMIT,
                should_stop=lambda: time.time() - start > COUNT_SECONDS)
        except Exception as exc:
            self.FoundText.Text = u"This folder can't be read: {0}".format(exc)
            return
        cut = len(files) > COUNT_LIMIT or \
            time.time() - start > COUNT_SECONDS
        words = sum(1 for f in files if f.lower().endswith(u".docx"))
        pdfs = len(files) - words
        more = u"at least " if cut else u""
        text = u"Found {0}{1} Word file{2} and {0}{3} PDF{4}.".format(
            more, words, u"" if words == 1 else u"s", pdfs,
            u"" if pdfs == 1 else u"s")
        if cut or len(files) > MANY_FILES:
            text += (u" That's a lot for one manual: check for old versions"
                     u" or archives and skip those folders.")
        shared = os.path.join(folder, INDEX_FILENAME)
        if os.path.isfile(shared):
            try:
                built = (IX.load(shared) or {}).get("built", u"")[:10]
            except Exception:
                built = u""
            text += u" Shared index built {0}.".format(built or u"(unreadable)")
        elif pdfs:
            text += (u" No shared index yet, so PDFs won't show until one is "
                     u"built (dev/build_manual_index.py).")
        self.FoundText.Text = text

    # ----- events ---------------------------------------------------------

    def on_folder_typed(self, sender, args):
        self._describe()

    def on_browse(self, sender, args):
        picked = forms.pick_folder(title=u"Pick the manual folder")
        if picked:
            self.FolderBox.Text = picked
            self._describe()

    def on_rebuild(self, sender, args):
        self.rebuild = True
        self.StatusText.Text = (u"The manual will be re-read when you "
                                u"press Save.")

    def on_save(self, sender, args):
        if not os.path.isdir(self.folder):
            self.StatusText.Text = u"Pick a folder that exists first."
            return
        self.saved = True
        self.Close()

    def on_cancel(self, sender, args):
        self.Close()
