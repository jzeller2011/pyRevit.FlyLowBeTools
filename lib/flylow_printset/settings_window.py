# -*- coding: utf-8 -*-
"""Print Set settings: master sets and name patterns. IronPython only.

Modal. Closes with .saved True and the edited settings in .data when the
user pressed Save; app.py stores them (storage.save).
"""
import copy
import os

import clr

for _name in ("PresentationCore", "PresentationFramework", "WindowsBase",
              "System.Xaml"):
    clr.AddReference(_name)

from System.Windows.Interop import WindowInteropHelper  # noqa: E402

from pyrevit import forms  # noqa: E402

from flylow_printset import TOOL_NAME, config, disciplines, hints, naming  # noqa: E402


LINK_CHOICES = [
    (u"text", u"Link sheet numbers found in the PDFs (fast; recommended)"),
    (u"referenced", u"Revit's links: export with the sheets they point to "
                    u"(slower)"),
    (u"set", u"Keep links: export with every sheet in the master "
             u"(slower, catches everything)"),
    (u"off", u"Don't keep links: export each sheet on its own (fastest)"),
]


class SettingsWindow(forms.WPFWindow):

    def __init__(self, uiapp, data, schedules, setups, where=u"",
                 owner=None):
        forms.WPFWindow.__init__(self, os.path.join(os.path.dirname(
            os.path.abspath(__file__)), "settings_window.xaml"))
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
        self.data = copy.deepcopy(data)
        self.saved = False
        self.open_revit_pdf = False   # close, then open Revit's Export PDF
        self._current = None
        self._loading = False
        self.ScheduleBox.ItemsSource = sorted(schedules)
        self.SetupBox.ItemsSource = list(setups)
        self.IssuanceBox.Text = self.data["issuance_folder"]
        self.SheetFileBox.Text = self.data["sheet_file"]
        self.IssuePdfBox.Text = self.data["issue_pdf"]
        self.ExcludeBox.Text = self.data["exclude"]
        self.KeepBox.Text = u"{0}".format(self.data["history_keep"])
        self.GroupBox.IsChecked = bool(self.data["group_bookmarks"])
        self.DisciplinesBox.Text = self.data["disciplines"] or \
            disciplines.DEFAULT
        self.DateFormatBox.ItemsSource = [l for _, l in naming.DATE_CHOICES]
        fmts = [f for f, _ in naming.DATE_CHOICES]
        self.DateFormatBox.SelectedIndex = fmts.index(
            self.data.get("date_format")) \
            if self.data.get("date_format") in fmts else 0
        self.LinksBox.ItemsSource = [label for _, label in LINK_CHOICES]
        modes = [m for m, _ in LINK_CHOICES]
        self.LinksBox.SelectedIndex = modes.index(self.data["links"]) \
            if self.data["links"] in modes else 0
        self.TokensText.Text = hints.TOKENS_HELP
        self.StatusText.Text = where
        self.SetList.SelectionChanged += self.on_pick
        self.AddButton.Click += self.on_add
        self.RemoveButton.Click += self.on_remove
        self.FolderButton.Click += self.on_folder
        self.MasterButton.Click += self.on_master
        self.NameBox.LostFocus += self.on_name_typed
        self.SaveButton.Click += self.on_save
        self.CancelButton.Click += lambda s, a: self.Close()
        self.RevitPdfButton.Click += self.on_revit_pdf
        if not self.data["sets"]:
            self.data["sets"].append(config.new_set())
        self._fill_list(0)

    # ----- master set list -------------------------------------------------

    def _fill_list(self, index):
        self._loading = True
        self.SetList.ItemsSource = [s["name"] or u"(unnamed)"
                                    for s in self.data["sets"]]
        self._loading = False
        self._current = None
        if self.data["sets"]:
            self.SetList.SelectedIndex = min(index,
                                             len(self.data["sets"]) - 1)
        self.SetFields.IsEnabled = bool(self.data["sets"])

    def _show(self, s):
        self.NameBox.Text = s["name"]
        self.FolderBox.Text = s["folder"]
        self.PrintFolderBox.Text = s.get("print_folder") or u""
        self.MasterBox.Text = s["master"]
        self.ScheduleBox.SelectedItem = s["schedule"] or None
        self.SetupBox.SelectedItem = s["pdf_setup"] or \
            (self.SetupBox.ItemsSource[0] if self.SetupBox.ItemsSource
             else None)
        self.BookmarksBox.IsChecked = bool(s["bookmarks"])

    def _commit(self):
        s = self._current
        if s is None:
            return
        s["name"] = (self.NameBox.Text or u"").strip()
        s["folder"] = (self.FolderBox.Text or u"").strip().strip(u'"')
        s["print_folder"] = (self.PrintFolderBox.Text or u"").strip() \
            .strip(u"\\/")
        s["master"] = (self.MasterBox.Text or u"").strip().strip(u'"')
        s["schedule"] = self.ScheduleBox.SelectedItem or u""
        setup = self.SetupBox.SelectedItem or u""
        s["pdf_setup"] = u"" if setup.startswith(u"(") else setup
        s["bookmarks"] = bool(self.BookmarksBox.IsChecked)

    def on_pick(self, sender, args):
        if self._loading:
            return
        self._commit()
        i = self.SetList.SelectedIndex
        if 0 <= i < len(self.data["sets"]):
            self._current = self.data["sets"][i]
            self._show(self._current)

    def on_name_typed(self, sender, args):
        i = self.SetList.SelectedIndex
        self._commit()
        self._fill_list(i)

    def on_add(self, sender, args):
        self._commit()
        s = config.new_set(u"New set {0}".format(len(self.data["sets"]) + 1))
        if self.data["sets"]:
            first = self.data["sets"][0]
            s["schedule"], s["pdf_setup"] = first["schedule"], \
                first["pdf_setup"]
        self.data["sets"].append(s)
        self._fill_list(len(self.data["sets"]) - 1)
        self.NameBox.Focus()
        self.NameBox.SelectAll()

    def on_remove(self, sender, args):
        i = self.SetList.SelectedIndex
        if 0 <= i < len(self.data["sets"]):
            self._current = None
            del self.data["sets"][i]
            self._fill_list(max(0, i - 1))

    def on_folder(self, sender, args):
        picked = forms.pick_folder(title=u"Pick the folder for this set's "
                                         u"issuance folders")
        if picked:
            self.FolderBox.Text = picked

    def on_master(self, sender, args):
        from Microsoft.Win32 import SaveFileDialog
        dlg = SaveFileDialog()
        dlg.Title = u"Master PDF for this set"
        dlg.Filter = u"PDF (*.pdf)|*.pdf"
        dlg.OverwritePrompt = False
        current = (self.MasterBox.Text or u"").strip()
        if current:
            dlg.InitialDirectory = os.path.dirname(current)
            dlg.FileName = os.path.basename(current)
        elif (self.FolderBox.Text or u"").strip():
            dlg.InitialDirectory = self.FolderBox.Text.strip()
            dlg.FileName = u"{0} - Current.pdf".format(
                (self.NameBox.Text or u"Master").strip())
        if dlg.ShowDialog(self):
            self.MasterBox.Text = dlg.FileName

    # ----- save ----------------------------------------------------------------

    def on_revit_pdf(self, sender, args):
        """Save, close, and open Revit's Export PDF dialog, where PDF
        setups are made and edited."""
        self.open_revit_pdf = True
        self.on_save(sender, args)
        if not self.saved:
            self.open_revit_pdf = False

    def on_save(self, sender, args):
        self._commit()
        self.data["issuance_folder"] = (self.IssuanceBox.Text or u"").strip()
        self.data["sheet_file"] = (self.SheetFileBox.Text or u"").strip()
        self.data["issue_pdf"] = (self.IssuePdfBox.Text or u"").strip()
        self.data["exclude"] = (self.ExcludeBox.Text or u"").strip()
        self.data["history_keep"] = (self.KeepBox.Text or u"").strip()
        self.data["group_bookmarks"] = bool(self.GroupBox.IsChecked)
        if self.DateFormatBox.SelectedIndex >= 0:
            self.data["date_format"] = naming.DATE_CHOICES[
                self.DateFormatBox.SelectedIndex][0]
        if self.LinksBox.SelectedIndex >= 0:
            self.data["links"] = LINK_CHOICES[self.LinksBox.SelectedIndex][0]
        text = (self.DisciplinesBox.Text or u"").strip()
        self.data["disciplines"] = u"" if text == disciplines.DEFAULT \
            else text
        self.data = config.normalise(self.data)
        problems = config.problems(self.data)
        if problems:
            self.StatusText.Text = u" ".join(problems)
            return
        self.saved = True
        self.Close()
