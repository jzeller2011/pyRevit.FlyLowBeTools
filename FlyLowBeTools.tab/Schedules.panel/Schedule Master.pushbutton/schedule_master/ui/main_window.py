# -*- coding: utf-8 -*-
"""The modeless Schedule Master window. IronPython only.

Every Revit call goes through self.bridge; UI handlers never touch the API.
"""
import os
import traceback
from datetime import datetime

from System import Action, TimeSpan
from System.Collections.Generic import List
from System.Windows import (Clipboard, FontWeights, Point, TextWrapping,
                            Thickness, VerticalAlignment, Visibility)
from System.Windows import (DataObject, DragDrop, DragDropEffects,
                            RoutedEventHandler, SystemParameters)
from System.Windows.Controls import (
    Border, Button, Canvas, ListBoxItem, CheckBox, ComboBox, DataGrid, DataGridCell,
    DataGridCellInfo, DataGridEditAction, DataGridEditingUnit, DataGridRow,
    Dock, DockPanel,
    ScrollChangedEventHandler, ScrollViewer, TextBlock, TextBox,
)
from System.Windows.Controls.Primitives import ButtonBase, ToggleButton
from System.Windows.Input import TextCompositionEventArgs
from System.Windows.Documents import Run, TextElement
from System.Windows.Controls.Primitives import DataGridRowHeader
from System.Windows.Input import Cursors, Key, Keyboard, ModifierKeys
from System.Windows.Interop import WindowInteropHelper
from System.Windows.Media import VisualTreeHelper
from System.Windows.Threading import DispatcherPriority, DispatcherTimer

from Autodesk.Revit.DB import ElementId

from pyrevit import forms, script

from flylow_ui import window_place
from schedule_master import builder as B
from schedule_master import clipboard, config, hints, qa
from schedule_master.bridge import Bridge
from schedule_master.doc_watch import DocWatch
from schedule_master.revit_common import make_eid
from schedule_master.revit_reader import (
    eligible_schedules, parse_requests, read_schedule, schedule_element_ids,
)
from schedule_master.table_model import (
    EDITOR_CHECK, EDITOR_LIST, full_rows,
)
from schedule_master.revit_builder import (
    builder_element_ids, list_categories, make_schedule, open_view,
    read_builder,
)
from schedule_master.revit_writer import preflight, save
from schedule_master.ui import theme
from schedule_master.ui.grid_adapter import (
    GridAdapter, editor_text, find_child,
)
from schedule_master.ui.review_dialog import ReviewDialog

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "main_window.xaml")


def _ctrl():
    return (Keyboard.Modifiers & ModifierKeys.Control) == ModifierKeys.Control


def _plural(n, word):
    return u"{0} {1}{2}".format(n, word, u"" if n == 1 else u"s")


def _ask(message, do_label, keep_label, title=None):
    """A question whose buttons name what happens (never Yes/No). True
    when the user picks do_label."""
    return forms.alert(message, title=title,
                       options=[do_label, keep_label]) == do_label


def _load_collapsed():
    try:
        text = script.get_config().get_option(config.SECTIONS_OPTION, u"")
        return set(p for p in (text or u"").split(u",") if p)
    except Exception:
        return set()


def _save_collapsed(names):
    try:
        cfg = script.get_config()
        cfg.set_option(config.SECTIONS_OPTION, u",".join(sorted(names)))
        script.save_config()
    except Exception:
        pass


def _save_last(unique_id):
    """Remember the schedule shown, so the next launch can open on it."""
    if not unique_id:
        return
    try:
        cfg = script.get_config()
        if cfg.get_option(config.LAST_SCHEDULE_OPTION, u"") == unique_id:
            return
        cfg.set_option(config.LAST_SCHEDULE_OPTION, unique_id)
        script.save_config()
    except Exception:
        pass


def _same_view(a, b):
    """True when two models show the same schedule, or the same working
    view (same category and saved name)."""
    if a is None or b is None or a.schedule_id != b.schedule_id:
        return False
    if a.builder is None or b.builder is None:
        return a.builder is None and b.builder is None
    return a.builder.name == b.builder.name


class MainWindow(forms.WPFWindow):
    """Grid editor bound to one document."""

    def __init__(self, uiapp, doc, start_schedule_id=None, on_gone=None):
        forms.WPFWindow.__init__(self, XAML)
        self.logger = script.get_logger()
        theme.load_styles(self)
        self.theme_name = theme.revit_theme()
        theme.apply(self, self.theme_name)
        # The Filters heading swaps its tooltip for All areas; keep the
        # XAML one to put back.
        self.filter_tip = self.FilterHeader.ToolTip
        try:
            WindowInteropHelper(self).Owner = uiapp.MainWindowHandle
        except Exception:
            pass

        self.uiapp = uiapp
        self.doc = doc
        self.on_gone = on_gone
        self.model = None
        self.schedules = []
        self.picker_ids = []
        self.busy = False
        self.locked = None
        self.editing = False
        self.clip_cache = None
        self.banner_callback = None
        self.closing_confirmed = False
        self.fill_rect = None     # visible (top, left, bottom, right)
        self.fill_drag = None     # {"source": rect, "target": rect} while dragging
        self.stats = None
        self.quiet_toggles = False  # set while code changes a checkbox
        # What the grid shows on top of the schedule (pane, filters, All
        # areas). Applied options only: a reload sets it once it succeeds.
        self.options = qa.ViewOptions()
        self.pane_items = []
        # Builder mode (builder.py): the window's mode, the user's saved
        # views, the model's categories (read once), what the dropdown
        # lists, and where each mode was left so switching back returns.
        self.mode = B.MODE_SCHEDULES
        self.views = {}
        self.views_error = None
        self.categories = None
        self.picker_kind = "schedules"
        self.schedule_memory = None   # (schedule id, options)
        self.builder_memory = None    # options of the last Builder list
        self.rule_fields = []         # entries behind the Add filter list
        # Side-pane sections the user folded (remembered per user), and
        # whether each section has anything to show.
        self.collapsed = _load_collapsed()
        self.section_items = {}
        # Pane column rows (key -> (row border, checkbox)), a drag in
        # progress, and the field to give focus back to after a move.
        self.pane_rows = {}
        self.pane_drag = None
        self.pane_focus_key = None
        self.ready = False

        self.bridge = Bridge(self.logger)
        self.bridge.start()
        self.watch = DocWatch(uiapp, doc, self.on_stale, self.on_lock,
                              self.on_unlock, self.on_schedule_activated)
        self.watch.subscribe()
        self.adapter = GridAdapter(self.MainGrid, self.on_cell_tooltip)

        self.parse_timer = self._timer(config.PARSE_DELAY_MS, self.on_parse_tick)
        self.filter_timer = self._timer(250, self.on_filter_tick)

        self.MainGrid.SelectedCellsChanged += self.on_selection_changed
        self.MainGrid.AddHandler(ScrollViewer.ScrollChangedEvent,
                                 ScrollChangedEventHandler(self.on_grid_moved))
        self.MainGrid.SizeChanged += self.on_grid_moved
        self.MainGrid.PreparingCellForEdit += self.on_preparing_edit
        # Yes/No checkboxes in cells: their clicks bubble up to the grid.
        self.MainGrid.AddHandler(ButtonBase.ClickEvent,
                                 RoutedEventHandler(self.on_cell_check))
        self.PreviewKeyDown += self.on_window_key
        self.Closing += self.on_closing
        self.Closed += self.on_closed
        self._restore_size()

        self.StatusDoc.Text = doc.Title
        self.HelpMark.ToolTip = hints.shortcut_text()
        self.HintText.Text = hints.hint("none")
        self.update_pending()
        self.ready = True
        self.load_schedule_list(start_schedule_id)

    # ----- small helpers -------------------------------------------------------

    def _timer(self, ms, handler):
        timer = DispatcherTimer()
        timer.Interval = TimeSpan.FromMilliseconds(ms)
        timer.Tick += handler
        return timer

    def _set_check(self, box, value):
        """Set a checkbox from code without running its handler."""
        self.quiet_toggles = True
        try:
            box.IsChecked = bool(value)
        finally:
            self.quiet_toggles = False

    def later(self, func, priority=DispatcherPriority.Background):
        """Run func after the current event (and API context) has finished."""
        def run():
            try:
                func()
            except Exception:
                self.report_error("Unexpected error", traceback.format_exc())
        self.Dispatcher.BeginInvoke(priority, Action(run))

    def status(self, text):
        self.StatusMessage.Text = text or u""

    def report_error(self, title, details):
        self.logger.error(u"{0}\n{1}".format(title, details))
        last = [line for line in details.strip().splitlines() if line][-1:]
        self.show_banner(u"{0}: {1}".format(title, u"".join(last)), warn=True)

    def set_busy(self, busy, message=None):
        self.busy = busy
        self.Cursor = Cursors.Wait if busy else None
        if message is not None:
            self.status(message)
        self.update_buttons()

    def update_buttons(self):
        idle = not self.busy and self.locked is None
        building = self.model is not None and self.model.builder is not None
        self.PickerButton.IsEnabled = idle
        self.ModeSchedules.IsEnabled = idle
        self.ModeBuilder.IsEnabled = idle
        self.WorkspaceButton.IsEnabled = idle
        self.RefreshButton.IsEnabled = idle and self.model is not None
        self.ItemizeBox.IsEnabled = (idle and self.model is not None
                                     and not building)
        self.SaveViewButton.IsEnabled = idle and building
        self.MakeScheduleButton.IsEnabled = idle and building
        self.RuleEditor.IsEnabled = idle and building
        self.SortEditor.IsEnabled = idle and building
        self.SortStack.IsEnabled = idle and building
        self.SchedStack.IsEnabled = idle and self.model is not None
        self.ShowButton.IsEnabled = idle and self.model is not None
        self.DeleteRowsButton.IsEnabled = idle and self.model is not None
        self.ParamStack.IsEnabled = idle and self.model is not None
        self.FilterStack.IsEnabled = idle and self.model is not None
        self.SaveButton.IsEnabled = (idle and self.model is not None
                                     and self.model.pending_count() > 0)
        self.MainGrid.IsReadOnly = not idle

    def check_doc(self):
        """Raise if the bound document can't be used (call in the bridge)."""
        if not self.doc.IsValidObject:
            raise RuntimeError("The document was closed.")
        if self.locked:
            raise RuntimeError("The document isn't active.")

    def show_banner(self, text, warn=False, action=None):
        """Show the banner; action is (label, callback) or None."""
        self.BannerText.Text = text
        self.Banner.Background = self.FindResource(
            "BannerWarn" if warn else "BannerInfo")
        self.banner_callback = action[1] if action else None
        if action:
            self.BannerAction.Content = action[0]
            self.BannerAction.Visibility = Visibility.Visible
        else:
            self.BannerAction.Visibility = Visibility.Collapsed
        self.Banner.Visibility = Visibility.Visible

    def hide_banner(self):
        self.Banner.Visibility = Visibility.Collapsed
        self.banner_callback = None

    def on_banner_action(self, sender, args):
        callback = self.banner_callback
        self.hide_banner()
        if callback:
            callback()

    def on_banner_close(self, sender, args):
        self.hide_banner()

    # ----- window size ---------------------------------------------------------

    def _restore_size(self):
        """Reopen where it was closed (position, size, maximised), if that
        spot is still on a connected monitor; else centred. Before v3.2.0
        only the size was kept: that still applies, centred."""
        try:
            cfg = script.get_config()
            if window_place.restore(self, cfg, config.WINDOW_OPTION,
                                    min_size=config.WINDOW_MIN_SIZE):
                return
            width = float(cfg.get_option("window_width", 0))
            height = float(cfg.get_option("window_height", 0))
            if width > 400 and height > 300:
                self.Width, self.Height = width, height
        except Exception:
            pass

    def _save_size(self):
        try:
            cfg = script.get_config()
            window_place.remember(self, cfg, config.WINDOW_OPTION)
            script.save_config()
        except Exception:
            pass

    # ----- loading -------------------------------------------------------------

    def load_schedule_list(self, then_load=None):
        def work(uiapp):
            self.check_doc()
            return eligible_schedules(self.doc)

        def done(result, error):
            if error:
                self.report_error(u"Couldn't list schedules", str(error))
                return
            self.schedules = result
            if then_load is not None:
                self.load_schedule(then_load)
            else:
                self.EmptyText.Text = (u"Choose a schedule to edit." if result
                                       else u"This project has no editable "
                                            u"schedules.")
                if result and self.mode == B.MODE_SCHEDULES:
                    self.later(lambda: self.open_picker("schedules"))

        self.bridge.submit("list schedules", work, done)

    def load_schedule(self, schedule_id, keep_edits_from=None, after=None,
                      options=None):
        """Read a schedule into the grid. `after` runs once it's shown.
        `options` (qa.ViewOptions) defaults to a plain view for a new
        schedule and to the current options for the same one."""
        if options is None:
            same = (self.model is not None
                    and self.model.schedule_id == schedule_id)
            options = self.options.copy() if same else qa.ViewOptions()
        self.set_busy(True, u"Loading...")

        def work(uiapp):
            self.check_doc()
            if options.builder is not None:
                return read_builder(self.doc, options)
            return read_schedule(self.doc, schedule_id, options)

        def done(result, error):
            self.set_busy(False, u"")
            if error:
                self.report_error(
                    u"Couldn't load the category" if options.builder
                    else u"Couldn't load the schedule", str(error))
                if self.model is not None:
                    self.build_pane()  # put the pane back as it was
                return
            model, stats = result
            self.options = options
            message = u""
            if keep_edits_from is not None:
                kept, conflicts, dropped = model.carry_edits_from(
                    keep_edits_from)
                if kept or conflicts or dropped:
                    message = u"Refreshed. Kept {0}; {1}; {2} no longer apply."\
                        .format(_plural(kept, u"edit"),
                                _plural(conflicts, u"conflict"), dropped)
            self.set_model(model, stats)
            self.status(message)
            if after is not None:
                after()

        self.bridge.submit("read schedule", work, done)

    def set_model(self, model, stats):
        # Same schedule again (refresh): keep the user's Itemize choice.
        # A different schedule starts from its own Revit setting.
        same = _same_view(self.model, model)
        if model.builder is not None:
            model.set_itemized(True)  # one row per element, always
        if same and model.builder is None:
            model.set_itemized(bool(self.ItemizeBox.IsChecked))
        if same:
            # Keep the pane's show/hide ticks.
            shown = dict((col.key, col.shown) for col in self.model.columns)
            for col in model.columns:
                if col.key in shown:
                    col.shown = shown[col.key]
        else:
            self._set_check(self.ItemizeBox, model.itemized)
        _save_last(model.schedule_uid)
        self.model = model
        self.stats = stats
        self.clip_cache = None
        self.fill_rect = None
        self.FillHandle.Visibility = Visibility.Collapsed
        self.adapter.build(model, self._order_keys())
        if self.adapter.template_error:
            self.logger.warning(u"Dropdown cells fell back to plain text:\n"
                                + self.adapter.template_error)
            self.adapter.template_error = None
        ids = set(row.element_id for row in model.rows)
        ids.update(row.type_id for row in model.rows if row.type_id is not None)
        self.watch.loaded_ids = ids
        if model.builder is not None:
            self.PickerText.Text = model.builder.category["name"]
            self.WorkspaceText.Text = model.builder.title()
            self.builder_memory = self.options.copy()
        else:
            self.PickerText.Text = (qa.ALL_AREAS_LABEL if model.all_areas
                                    else model.schedule_name)
        self.build_pane()
        self.show_row_count()
        self.StatusTime.Text = u"Refreshed {0}".format(
            datetime.now().strftime("%H:%M"))
        self.apply_search()
        self.hide_banner()
        if model.missing:
            self.show_banner(
                u"This model doesn't have {0} from the workspace: {1}. "
                u"Save workspace again to drop {2}.".format(
                    u"these parameters" if len(model.missing) > 1
                    else u"this parameter", u", ".join(model.missing),
                    u"them" if len(model.missing) > 1 else u"it"),
                warn=True)
        self.update_pending()
        self.update_hint()
        if stats["rows"] > config.LARGE_SCHEDULE_ROWS:
            self.status(u"Large schedule: scrolling and saving may be slower.")

    def show_row_count(self):
        model, stats = self.model, self.stats
        if model is None or stats is None:
            return
        rows = _plural(stats["rows"], u"row")
        if not model.itemized:
            rows = u"{0} ({1})".format(
                _plural(model.display_count(), u"row"),
                _plural(stats["rows"], u"element"))
        shown = sum(1 for col in model.columns if col.shown)
        out = stats.get("excluded", 0)
        if out:
            rows = u"{0} ({1} not in schedule)".format(rows, out)
        filtered = stats.get("filtered", 0)
        if filtered:
            rows = u"{0} ({1} hidden by filters)".format(rows, filtered)
        if (self.FilterBox.Text or u"").strip():
            rows = u"{0} · {1} match the search".format(
                rows, self.MainGrid.Items.Count)
        self.StatusRows.Text = u"{0} · {1} · read in {2:.1f} s".format(
            rows, _plural(shown, u"column"), stats["ms"] / 1000.0)

    # ----- itemize toggle -------------------------------------------------------

    def on_itemize_changed(self, sender, args):
        if self.quiet_toggles or self.model is None:
            return
        self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
        self.model.set_itemized(bool(self.ItemizeBox.IsChecked))
        self.fill_rect = None
        self.FillHandle.Visibility = Visibility.Collapsed
        self.adapter.build(self.model, self._order_keys())
        self.apply_search()
        self.update_hint()
        self.status(u"" if self.model.itemized else
                    u"Rows grouped as in Revit. Editing a grouped row changes "
                    u"every element in it.")

    # ----- schedule picker -----------------------------------------------------

    def open_picker(self, kind=None):
        if kind is not None:
            self.picker_kind = kind
        self.PickerTitle.Text = {
            "schedules": u"Click a schedule to open it · Esc closes",
            "category": u"Click a category to list its elements · "
                        u"(n) = elements in this model",
            "workspace": (u"Click to open · Del deletes a workspace"
                          if self.views else
                          u"No workspaces yet: pick a category, set it up, "
                          u"then Save workspace"),
        }[self.picker_kind]
        # Drop the list under the button that opened it.
        button = (self.WorkspaceButton if self.picker_kind == "workspace"
                  else self.PickerButton)
        try:
            spot = button.TranslatePoint(Point(0, 0), self.PickerPanel.Parent)
            self.PickerPanel.Margin = Thickness(max(0.0, spot.X), 0, 0, 0)
        except Exception:
            self.PickerPanel.Margin = Thickness(0)
        self.PickerFilterHint.Text = {
            "schedules": u"Search schedules (filters this list)",
            "category": u"Search categories (filters this list)",
            "workspace": u"Search workspaces (filters this list)",
        }[self.picker_kind]
        self.PickerFilter.Text = u""
        self.PickerFilterHint.Visibility = Visibility.Visible
        self.fill_picker()
        self.PickerPanel.Visibility = Visibility.Visible
        self.PickerFilter.Focus()

    def close_picker(self):
        self.PickerPanel.Visibility = Visibility.Collapsed

    def _picker_entries(self):
        """[(id, label)] for the dropdown and the id now shown."""
        model = self.model
        state = model.builder if model is not None else None
        if self.picker_kind == "workspace":
            return (B.workspace_entries(self.views),
                    state.name if state is not None else None)
        if self.picker_kind == "category":
            return (B.category_entries(self.categories),
                    state.category["id"] if state is not None else None)
        current = None
        if model is not None and model.builder is None:
            current = qa.ALL_AREAS if model.all_areas else model.schedule_id
        entries = list(self.schedules)
        # Every area across schemes: offered only from an area schedule.
        if model is not None and model.is_area and model.builder is None:
            entries.insert(0, (qa.ALL_AREAS, qa.ALL_AREAS_LABEL))
        return entries, current

    def fill_picker(self):
        needle = (self.PickerFilter.Text or u"").strip().lower()
        self.PickerList.Items.Clear()
        self.picker_ids = []
        entries, current = self._picker_entries()
        for schedule_id, name in entries:
            if needle and needle not in name.lower():
                continue
            self.PickerList.Items.Add(name)
            self.picker_ids.append(schedule_id)
            if schedule_id == current:
                self.PickerList.SelectedIndex = len(self.picker_ids) - 1
        if self.picker_ids and self.PickerList.SelectedIndex < 0:
            self.PickerList.SelectedIndex = 0
        if self.PickerList.SelectedItem is not None:
            self.PickerList.ScrollIntoView(self.PickerList.SelectedItem)

    def on_picker_open(self, sender, args):
        try:
            if (self.PickerPanel.Visibility == Visibility.Visible
                    and self.picker_kind != "workspace"):
                self.close_picker()
            elif self.mode == B.MODE_BUILDER:
                self.show_category_picker()
            elif not self.schedules:
                self.status(u"Listing schedules...")
                self.load_schedule_list()
            else:
                self.open_picker("schedules")
        except Exception:
            self.report_error(u"Couldn't open the schedule list",
                              traceback.format_exc())

    def on_picker_filter(self, sender, args):
        self.PickerFilterHint.Visibility = self._shown(
            not self.PickerFilter.Text)
        self.fill_picker()

    def on_picker_key(self, sender, args):
        if (args.Key == Key.Delete and sender is self.PickerList
                and self.picker_kind == "workspace"):
            self.delete_saved_view()
            args.Handled = True
        elif args.Key == Key.Enter:
            self.choose_schedule()
            args.Handled = True
        elif args.Key == Key.Escape:
            self.close_picker()
            self.MainGrid.Focus()
            args.Handled = True
        elif args.Key == Key.Down and sender is self.PickerFilter:
            self.PickerList.Focus()

    def on_picker_click(self, sender, args):
        """One click on an entry opens it."""
        node = args.OriginalSource
        while node is not None and not isinstance(node, ListBoxItem):
            if node is self.PickerList:
                return
            try:
                node = VisualTreeHelper.GetParent(node)
            except Exception:
                return
        if node is None:
            return
        index = self.PickerList.ItemContainerGenerator.IndexFromContainer(
            node)
        if index < 0:
            return
        self.PickerList.SelectedIndex = index
        args.Handled = True
        self.later(self.choose_schedule, DispatcherPriority.Input)

    def on_workspace_open(self, sender, args):
        try:
            if (self.PickerPanel.Visibility == Visibility.Visible
                    and self.picker_kind == "workspace"):
                self.close_picker()
                return
            self.load_views()
            self.open_picker("workspace")
        except Exception:
            self.report_error(u"Couldn't open the workspace list",
                              traceback.format_exc())

    def on_grid_mouse_down(self, sender, args):
        if self.PickerPanel.Visibility == Visibility.Visible:
            self.close_picker()

    def choose_schedule(self):
        index = self.PickerList.SelectedIndex
        if index < 0 or index >= len(self.picker_ids):
            return
        if self.picker_kind == "workspace":
            self.choose_workspace(self.picker_ids[index])
            return
        if self.picker_kind == "category":
            self.choose_category(index)
            return
        self.close_picker()
        schedule_id = self.picker_ids[index]
        model = self.model
        if schedule_id == qa.ALL_AREAS:
            if model is None or model.all_areas:
                return
            new = self.options.copy()
            new.all_areas = True
            new.disabled = set()
            self.apply_options(new)
            return
        if (model is not None and model.builder is None
                and schedule_id == model.schedule_id):
            if model.all_areas:  # back from All areas to the schedule
                new = self.options.copy()
                new.all_areas = False
                self.apply_options(new)
            return
        if not self.confirm_discard(u"Switching schedules"):
            return
        self.load_schedule(schedule_id)

    def confirm_discard(self, action):
        if self.model is None or self.model.pending_count() == 0:
            return True
        return _ask(u"{0} discards {1}.".format(
            action, _plural(self.model.pending_count(), u"unsaved edit")),
            u"Discard edits", u"Keep editing")

    # ----- Builder mode ---------------------------------------------------------

    def _set_mode_toggle(self, mode):
        self.quiet_toggles = True
        try:
            self.ModeBuilder.IsChecked = mode == B.MODE_BUILDER
            self.ModeSchedules.IsChecked = mode != B.MODE_BUILDER
        finally:
            self.quiet_toggles = False

    def on_mode_changed(self, sender, args):
        # The XAML's checked button raises this while the window loads,
        # before __init__ has run.
        if not getattr(self, "ready", False) or self.quiet_toggles:
            return
        mode = (B.MODE_BUILDER if self.ModeBuilder.IsChecked
                else B.MODE_SCHEDULES)
        if mode == self.mode:
            return
        try:
            self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
            if (self.busy or self.locked
                    or not self.confirm_discard(u"Switching mode")):
                self._set_mode_toggle(self.mode)
                return
            self.switch_mode(mode)
        except Exception:
            self.report_error(u"Couldn't switch mode", traceback.format_exc())

    def switch_mode(self, mode):
        """Show the other mode, back where it was left."""
        model = self.model
        if model is not None and model.builder is None:
            self.schedule_memory = (model.schedule_id, self.options.copy())
        elif model is not None:
            self.builder_memory = self.options.copy()
        self.close_picker()
        self.set_mode(mode)
        self.clear_model()
        if mode == B.MODE_BUILDER:
            memory = self.builder_memory
            if memory is not None:
                self.load_schedule(memory.builder.token(),
                                   options=memory.copy())
                return
            self.EmptyText.Text = (u"Choose a category to list every element "
                                   u"of it, or open a saved workspace.")
            self.show_category_picker()
            return
        if self.schedule_memory is not None:
            schedule_id, options = self.schedule_memory
            self.load_schedule(schedule_id, options=options.copy())
        elif self.schedules:
            self.EmptyText.Text = u"Choose a schedule to edit."
            self.open_picker("schedules")
        else:
            self.load_schedule_list()

    def set_mode(self, mode):
        """Labels, buttons and pane parts that differ between modes."""
        self.mode = mode
        building = mode == B.MODE_BUILDER
        self._set_mode_toggle(mode)
        self.BuilderButtons.Visibility = self._shown(building)
        self.WorkspaceBar.Visibility = self._shown(building)
        if building:
            # Builder has no schedule, so never a hidden-fields group.
            self.HiddenSection.Visibility = Visibility.Collapsed
        self.ItemizeBox.Visibility = self._shown(not building)
        self.SortSection.Visibility = self._shown(building)
        self.show_section("filters")
        self.show_section("sort")
        self.PickerButton.ToolTip = (
            u"Choose a category: lists every element of it" if building
            else u"Choose a schedule")
        self.SchedHeading.Text = u"COLUMNS" if building else u"IN SCHEDULE"
        if building:
            self.SchedHeader.ToolTip = (
                u"The columns shown, in order. Untick one to move it back "
                u"to Not shown; the arrows (or dragging a header) change "
                u"the order. Save workspace remembers it. Click the heading "
                u"to fold the section.")
            self.OtherHeader.ToolTip = (
                u"Every other parameter of the category. Tick one to add it "
                u"as a column (it moves up to Columns); Save workspace keeps "
                u"it. Click the heading to fold the section.")
        else:
            self.SchedHeader.ToolTip = (
                u"The schedule's visible fields. Untick to hide a column "
                u"here; the schedule keeps it. The arrows (or dragging a "
                u"header) change the order here only. Click the heading "
                u"to fold the section.")
            self.OtherHeader.ToolTip = (
                u"Every other parameter. Tick one to add it as a column. "
                u"Columns you add live only in Schedule Master: they are "
                u"never added to the Revit schedule.")
        self.update_buttons()

    def clear_model(self):
        """Empty the grid and the pane (between modes)."""
        self.model = None
        self.stats = None
        self.options = qa.ViewOptions()
        self.fill_rect = None
        self.FillHandle.Visibility = Visibility.Collapsed
        self.MainGrid.ItemsSource = None
        self.MainGrid.Columns.Clear()
        for stack in (self.SchedStack, self.HiddenStack, self.ParamStack,
                      self.FilterStack, self.SortStack):
            stack.Children.Clear()
        for label in (self.SchedCount, self.HiddenCount, self.ParamCount,
                      self.FilterCount, self.SortCount):
            label.Text = u""
        self.StatusSelection.Text = u""
        self.watch.loaded_ids = set()
        self.PickerText.Text = (u"Choose a category..."
                                if self.mode == B.MODE_BUILDER
                                else u"Choose a schedule...")
        self.WorkspaceText.Text = u"No workspace"
        if self.mode == B.MODE_BUILDER:
            self.HiddenSection.Visibility = Visibility.Collapsed
        self.StatusRows.Text = u""
        self.EmptyText.Text = u""
        self.EmptyText.Visibility = Visibility.Visible
        self.hide_banner()
        self.update_pending()

    def load_views(self):
        """Read the user's saved views. A damaged file is left alone (and
        saving is refused) so it's never overwritten."""
        try:
            self.views = B.load(B.default_path())
            self.views_error = None
        except Exception as exc:
            self.views = {}
            self.views_error = u"{0}".format(exc)
            self.show_banner(u"Couldn't read your workspaces ({0}). Saving "
                             u"workspaces is off until the file is fixed."
                             .format(self.views_error), warn=True)

    def write_views(self):
        if self.views_error:
            self.show_banner(u"Your workspaces file couldn't be read, so "
                             u"it isn't overwritten: {0}".format(
                                 self.views_error), warn=True)
            return False
        try:
            B.save(B.default_path(), self.views)
            return True
        except Exception:
            self.report_error(u"Couldn't save your workspaces",
                              traceback.format_exc())
            return False

    def _open_builder(self, state):
        """Load a category, fresh or from a workspace."""
        if not self.confirm_discard(u"Opening another category or "
                                    u"workspace"):
            return
        self.close_picker()
        self.load_schedule(state.token(),
                           options=qa.ViewOptions(builder=state))

    def show_category_picker(self):
        """Open the Category dropdown; the model's categories are read the
        first time."""
        if self.categories is not None:
            self.open_picker("category")
            return
        self.close_picker()
        self.set_busy(True, u"Listing categories...")

        def work(uiapp):
            self.check_doc()
            return list_categories(self.doc)

        def done(result, error):
            self.set_busy(False, u"")
            if error:
                self.report_error(u"Couldn't list categories", str(error))
                return
            self.categories = result
            self.later(lambda: self.open_picker("category"))

        self.bridge.submit("list categories", work, done)

    def choose_workspace(self, name):
        state = self.views.get(name)
        if state is not None:
            self._open_builder(state.copy())

    def choose_category(self, index):
        category_id = self.picker_ids[index]
        name = next((n for cid, n, _ in self.categories
                     if cid == category_id), u"")
        self._open_builder(B.BuilderState({"id": category_id,
                                           "name": name}))

    def delete_saved_view(self):
        index = self.PickerList.SelectedIndex
        if index < 0 or index >= len(self.picker_ids):
            return
        name = self.picker_ids[index]
        if name not in self.views:
            return
        if not _ask(u"Delete the workspace '{0}'? This can't be undone."
                    .format(name), u"Delete workspace", u"Keep it"):
            return
        self.load_views()
        if name in self.views:
            del self.views[name]
            if not self.write_views():
                return
        model = self.model
        if (model is not None and model.builder is not None
                and model.builder.name == name):
            # Still on screen, just no longer saved.
            model.builder.name = None
            self.options.builder.name = None
            self.WorkspaceText.Text = model.builder.title()
        self.fill_picker()
        self.status(u"Deleted workspace '{0}'.".format(name))

    def on_save_view(self, sender, args):
        model = self.model
        if model is None or model.builder is None or self.busy:
            return
        self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
        state = model.builder
        name = forms.ask_for_string(
            default=state.name or state.category["name"],
            prompt=u"Name this workspace (category, columns and their "
                   u"order, filters and sort). "
                   u"Workspaces are yours: they work in every project and "
                   u"are never stored in the model.",
            title=u"Save workspace")
        name = (name or u"").strip()
        if not name:
            return
        self.load_views()  # pick up views saved from another Revit
        existing = next((n for n in self.views
                         if n.lower() == name.lower()), None)
        if existing is not None and existing != state.name and \
                not _ask(u"A workspace named '{0}' already exists.".format(
                    existing), u"Replace workspace", u"Keep both"):
            return
        if existing is not None:
            del self.views[existing]
        # The window keeps the workspace's columns, order, filters and
        # sort in step as they change, so this saves what's on screen.
        saved = state.copy()
        saved.name = name
        saved.fields = state.present_fields(model.available)
        self.views[name] = saved
        if not self.write_views():
            return
        state.name = name
        state.fields = [dict(f) for f in saved.fields]
        self.WorkspaceText.Text = state.title()
        self.builder_memory = self.options.copy()
        if model.missing:
            model.missing = []
            self.hide_banner()
        self.status(u"Saved workspace '{0}'.".format(name))

    def on_make_schedule(self, sender, args):
        model = self.model
        if model is None or model.builder is None or self.busy:
            return
        self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
        state = model.builder
        fields = [(col.param_id, col.is_type, col.heading)
                  for col in model.columns
                  if col.shown and col.param_id is not None
                  and not col.virtual]
        if not fields:
            self.status(u"Show at least one column first.")
            return
        rules = [dict(info) for info in model.rules
                 if info["on"] and not info["missing"] and "op" in info]
        sorts = [(info["param_id"], info["is_type"], info["name"],
                  info["desc"]) for info in model.sorts
                 if not info["missing"]]
        name = forms.ask_for_string(
            default=state.name or state.category["name"],
            prompt=u"Name the new Revit schedule. It gets the {0} shown, "
                   u"{1} that are on and the sort order.".format(
                       _plural(len(fields), u"column"),
                       _plural(len(rules), u"filter")),
            title=u"Make Revit schedule")
        name = (name or u"").strip()
        if not name:
            return
        category_id = state.category["id"]
        self.set_busy(True, u"Making the schedule...")

        def work(uiapp):
            self.check_doc()
            result = make_schedule(self.doc, category_id, name, fields, rules,
                                   sorts)
            try:
                result["opened"] = open_view(uiapp, self.doc, result["id"])
            except Exception:
                result["opened"] = False
            return result

        def done(result, error):
            self.set_busy(False, u"")
            if error:
                self.report_error(u"Couldn't make the schedule", str(error))
                return
            if self.schedules and not any(
                    sid == result["id"] for sid, _ in self.schedules):
                self.schedules.append((result["id"], result["name"]))
                self.schedules.sort(key=lambda item: item[1].lower())
            text = u"Made the Revit schedule '{0}'{1}.".format(
                result["name"], u" and opened it" if result["opened"]
                else u"")
            if result.get("note"):
                text += u" " + result["note"]
            if result["skipped"]:
                text += u" Left out: " + u"; ".join(result["skipped"][:4])
            self.show_banner(text, warn=bool(result["skipped"]))

        self.bridge.submit("make schedule", work, done)

    # The tool's own filters (Builder mode).

    def fill_rules(self):
        model = self.model
        self.FilterHeader.ToolTip = (
            u"Schedule Master's own filters: they only change which rows show "
            u"here, never the model. Make Revit schedule turns the ones "
            u"that are on into schedule filters.")
        self.show_section("filters", bool(model.rules))
        for info in model.rules:
            row = DockPanel()
            row.LastChildFill = True
            remove = Button()
            remove.Content = u"✕"
            remove.Style = self.FindResource("FlatButton")
            remove.Padding = Thickness(4, 0, 4, 0)
            remove.Margin = Thickness(4, 0, 0, 0)
            remove.ToolTip = u"Remove this filter"
            remove.Click += self._rule_remove_handler(info["index"])
            DockPanel.SetDock(remove, Dock.Right)
            row.Children.Add(remove)
            block = TextBlock()
            block.TextWrapping = TextWrapping.Wrap
            block.Text = info["label"] + (u" (not in this model)"
                                          if info["missing"] else u"")
            box = self._check(block, info["on"] and not info["missing"],
                              self._rule_toggle_handler(info["index"]),
                              u"Untick to show the rows this filter hides.")
            box.IsEnabled = not info["missing"]
            row.Children.Add(box)
            self.FilterStack.Children.Add(row)
        on = sum(1 for i in model.rules if i["on"] and not i["missing"])
        self.FilterCount.Text = qa.pane_count(on, len(model.rules), u"on")
        self.fill_rule_editor()
        self.fill_sorts()

    def fill_rule_editor(self):
        model = self.model
        keep = self.RuleField.Text
        self.rule_fields = sorted(model.available,
                                  key=lambda e: (e["name"].lower(),
                                                 e["is_type"]))
        self.RuleField.Items.Clear()
        for entry in self.rule_fields:
            self.RuleField.Items.Add(B.ref_label(entry))
        self.RuleField.Text = keep
        keep = self.SortField.Text
        self.SortField.Items.Clear()
        for entry in self.rule_fields:
            self.SortField.Items.Add(B.ref_label(entry))
        self.SortField.Text = keep
        if self.RuleOp.Items.Count == 0:
            for _, label in B.OPERATORS:
                self.RuleOp.Items.Add(label)
            self.RuleOp.SelectedIndex = 0

    def _rule_entry(self, combo=None):
        combo = combo or self.RuleField
        index = combo.SelectedIndex
        if 0 <= index < len(self.rule_fields):
            return self.rule_fields[index]
        typed = (combo.Text or u"").strip().lower()
        for entry in self.rule_fields:
            if B.ref_label(entry).lower() == typed:
                return entry
        return None

    def on_rule_op_changed(self, sender, args):
        index = self.RuleOp.SelectedIndex
        no_value = (0 <= index < len(B.OPERATORS)
                    and B.OPERATORS[index][0] in B.NO_VALUE_OPS)
        self.RuleValue.IsEnabled = not no_value

    def on_rule_value_changed(self, sender, args):
        self.RuleValueHint.Visibility = self._shown(not self.RuleValue.Text)

    def on_rule_value_key(self, sender, args):
        if args.Key == Key.Enter:
            args.Handled = True
            self.on_rule_add(None, None)

    def on_rule_add(self, sender, args):
        model = self.model
        if model is None or model.builder is None:
            return
        entry = self._rule_entry()
        if entry is None:
            self.status(u"Pick a parameter to filter on.")
            return
        index = max(0, self.RuleOp.SelectedIndex)
        op = B.OPERATORS[index][0]
        rule = B.make_rule(B.ref_of(entry), op, self.RuleValue.Text)
        new = self.options.copy()
        new.builder.rules.append(rule)
        self.RuleValue.Text = u""
        self.apply_options(new, u"Filter added: {0} (Schedule Master only)."
                           .format(B.rule_label(rule)))

    def _rule_toggle_handler(self, index):
        def handler(sender, args):
            if self.quiet_toggles:
                return
            try:
                new = self.options.copy()
                new.builder.rules[index]["on"] = bool(sender.IsChecked)
                self.apply_options(new)
            except Exception:
                self.report_error(u"Couldn't change the filters",
                                  traceback.format_exc())
        return handler

    def _rule_remove_handler(self, index):
        def handler(sender, args):
            try:
                new = self.options.copy()
                del new.builder.rules[index]
                self.apply_options(new)
            except Exception:
                self.report_error(u"Couldn't remove the filter",
                                  traceback.format_exc())
        return handler

    # Sort order (Builder mode), like Revit's Sorting/Grouping tab.

    def _small_button(self, text, tooltip, handler, enabled=True):
        button = Button()
        button.Content = text
        button.Style = self.FindResource("FlatButton")
        button.Padding = Thickness(4, 0, 4, 0)
        button.Margin = Thickness(2, 0, 0, 0)
        button.ToolTip = tooltip
        button.IsEnabled = enabled
        button.Click += handler
        DockPanel.SetDock(button, Dock.Right)
        return button

    def fill_sorts(self):
        model = self.model
        self.SortStack.Children.Clear()
        sorts = model.sorts or []
        last = len(sorts) - 1
        for pos, info in enumerate(sorts):
            row = DockPanel()
            row.LastChildFill = True
            row.Margin = Thickness(0, 2, 0, 2)
            # Docked right in reverse: ✕ ends up last on the line.
            row.Children.Add(self._small_button(
                u"✕", u"Remove this sort field",
                self._sort_handler("remove", pos)))
            row.Children.Add(self._small_button(
                u"▼", u"Move down (sorts later)",
                self._sort_handler("down", pos), pos < last))
            row.Children.Add(self._small_button(
                u"▲", u"Move up (sorts first)",
                self._sort_handler("up", pos), pos > 0))
            row.Children.Add(self._small_button(
                u"Descending" if info["desc"] else u"Ascending",
                u"Click to sort {0}".format(
                    u"ascending" if info["desc"] else u"descending"),
                self._sort_handler("flip", pos)))
            block = TextBlock()
            block.TextWrapping = TextWrapping.Wrap
            block.VerticalAlignment = VerticalAlignment.Center
            block.Text = u"{0}. {1}{2}".format(
                pos + 1, info["name"],
                u" (not in this model)" if info["missing"] else u"")
            row.Children.Add(block)
            self.SortStack.Children.Add(row)
        self.SortCount.Text = (_plural(len(sorts), u"field") if sorts
                               else u"by first 3 columns")
        self.SortEditorLabel.Text = (u"Then sort by" if sorts
                                     else u"Sort by")
        self.show_section("sort", bool(sorts))

    def on_sort_add(self, sender, args):
        model = self.model
        if model is None or model.builder is None:
            return
        entry = self._rule_entry(self.SortField)
        if entry is None:
            self.status(u"Pick a parameter to sort by.")
            return
        ref = B.ref_of(entry)
        if any(B.same_ref(x["field"], ref) for x in model.builder.sorts):
            self.status(u"Rows already sort by '{0}'.".format(entry["name"]))
            return
        new = self.options.copy()
        new.builder.sorts.append({"field": ref, "desc": False})
        self.SortField.Text = u""
        self.apply_options(new, u"Sorting by '{0}' too.".format(
            entry["name"]))

    def _sort_handler(self, action, pos):
        def handler(sender, args):
            try:
                new = self.options.copy()
                sorts = new.builder.sorts
                if action == "remove":
                    del sorts[pos]
                elif action == "flip":
                    sorts[pos]["desc"] = not sorts[pos]["desc"]
                else:
                    new.builder.sorts = B.move(
                        sorts, pos, -1 if action == "up" else 1)
                self.apply_options(new)
            except Exception:
                self.report_error(u"Couldn't change the sort order",
                                  traceback.format_exc())
        return handler

    # ----- grid editing --------------------------------------------------------

    def _cell_at(self, item, grid_column):
        return self.adapter.row_index(item), self.adapter.column_index(
            grid_column)

    def on_beginning_edit(self, sender, args):
        if self.busy or self.locked or self.model is None:
            args.Cancel = True
            return
        r, c = self._cell_at(args.Row.Item, args.Column)
        reason = self.model.lock_reason(r, c)
        if reason:
            args.Cancel = True
            self.status(u"Locked: " + reason)
            return
        self.editing = True
        self.FillHandle.Visibility = Visibility.Collapsed
        self.HintText.Text = hints.hint("editing")

    def on_cell_edit_ending(self, sender, args):
        self.editing = False
        self.later(self.update_hint, DispatcherPriority.Loaded)
        if args.EditAction != DataGridEditAction.Commit:
            return
        r, c = self._cell_at(args.Row.Item, args.Column)
        text = editor_text(args.EditingElement)
        if text is None:
            return
        if not self.model.accepts(c, text):
            # List-only and Yes/No cells: like Revit, a value that isn't on
            # the list reverts to what was there.
            self.status(self.model.reject_message(c, text))
            self.later(lambda: self.adapter.refresh_keys(
                [(m, c) for m in self.model.members(r)]))
            return

        def apply():
            self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
            self.after_change(self.model.set_text(r, c, text), [(r, c)])

        self.later(apply)

    def on_preparing_edit(self, sender, args):
        """A dropdown cell starts editing: fill its list (the model's list,
        Yes/No, or values already in the column), carry over the key that
        started the edit, and open the list for list-only cells."""
        if self.model is None:
            return
        combo = find_child(args.EditingElement, ComboBox)
        if combo is None:
            return
        try:
            r, c = self._cell_at(args.Row.Item, args.Column)
            items = List[str]()
            for label in self.model.dropdown(c):
                items.Add(label)
            current = self.model.cell_text(r, c)
            combo.ItemsSource = items
            typed = args.EditingEventArgs
            start_text = (typed.Text if isinstance(typed,
                                                   TextCompositionEventArgs)
                          else current)
            combo.Text = u"" if start_text == u"<varies>" else start_text
            strict = self.model.editor(c) in (EDITOR_LIST, EDITOR_CHECK)

            def focus():
                combo.ApplyTemplate()
                box = combo.Template.FindName("PART_EditableTextBox", combo)
                if isinstance(box, TextBox):
                    box.Focus()
                    if isinstance(typed, TextCompositionEventArgs):
                        box.CaretIndex = len(box.Text or u"")
                    else:
                        box.SelectAll()
                else:
                    combo.Focus()
                if strict and not isinstance(typed, TextCompositionEventArgs):
                    combo.IsDropDownOpen = True

            self.later(focus, DispatcherPriority.Loaded)
        except Exception:
            self.logger.error(u"Couldn't prepare the dropdown:\n"
                              + traceback.format_exc())

    def on_cell_check(self, sender, args):
        """Click on a Yes/No checkbox in a cell: flip it through the model
        (locks, grouped rows and undo all apply), then hand the box back to
        its template so it shows the model's value."""
        box = args.OriginalSource
        if not isinstance(box, CheckBox) or getattr(box, "Tag", None) \
                != u"yesno":
            return
        args.Handled = True
        box.ClearValue(ToggleButton.IsCheckedProperty)
        if self.model is None or self.busy or self.locked:
            self.status(u"Editing is paused right now.")
            return
        node = box
        while node is not None and not isinstance(node, DataGridCell):
            node = VisualTreeHelper.GetParent(node)
        if node is None or node.Column is None:
            return
        g = self.adapter.row_index(box.DataContext)
        c = self.adapter.column_index(node.Column)
        reason = self.model.lock_reason(g, c)
        if reason:
            self.status(u"Locked: " + reason)
            return
        self.after_change(self.model.toggle_yesno(g, c),
                          [(m, c) for m in self.model.members(g)])

    def after_change(self, result, extra_keys=()):
        keys = set(result.keys)
        keys.update(extra_keys)
        self.adapter.refresh_keys(keys)
        self.update_pending()
        summary = result.summary()
        if summary:
            self.status(summary)
        if self.model.pending_parses():
            self.parse_timer.Stop()
            self.parse_timer.Start()
        self.later(self.place_fill_handle, DispatcherPriority.Loaded)

    def update_pending(self):
        model = self.model
        if model is None:
            self.PendingText.Text = u""
        else:
            pending = len(model.save_items())
            invalid = model.invalid_count()
            if not pending and not invalid:
                self.PendingText.Text = u"No edits"
            else:
                text = _plural(pending, u"edit") + u" pending"
                if invalid:
                    text += u" · {0} invalid".format(invalid)
                self.PendingText.Text = text
        self.update_buttons()

    def on_grid_key(self, sender, args):
        if self.editing or self.model is None:
            return
        key = args.Key
        handled = True
        if _ctrl() and key == Key.C:
            self.copy_selection()
        elif _ctrl() and key == Key.V:
            self.run_edit(self.paste_clipboard)
        elif _ctrl() and key == Key.D:
            self.run_edit(lambda sel, vr, vc: self.model.fill(sel, vr, vc,
                                                              "down"))
        elif _ctrl() and key == Key.R:
            self.run_edit(lambda sel, vr, vc: self.model.fill(sel, vr, vc,
                                                              "right"))
        elif key == Key.Delete:
            self.run_edit(self.delete_or_clear)
        elif key == Key.Space and not _ctrl() and self._yesno_selected():
            self.run_edit(self.model.toggle_yesno_cells)
        elif _ctrl() and key == Key.Z:
            self.run_edit(lambda sel, vr, vc: self.model.undo())
        elif _ctrl() and key == Key.Y:
            self.run_edit(lambda sel, vr, vc: self.model.redo())
        else:
            handled = False
        if handled:
            args.Handled = True

    def _yesno_selected(self):
        """True when the selection holds a Yes/No cell (Space ticks it);
        otherwise Space types into the cell as usual."""
        selected, _, vis_cols = self.adapter.selection()
        return any(self.model.editor(vis_cols[vc]) == EDITOR_CHECK
                   for _, vc in selected)

    def on_window_key(self, sender, args):
        if args.Key == Key.S and _ctrl():
            args.Handled = True
            self.on_save(None, None)
        elif args.Key == Key.F5:
            args.Handled = True
            self.on_refresh(None, None)

    def run_edit(self, operation):
        if self.busy or self.locked:
            self.status(u"Editing is paused right now.")
            return
        selected, vis_rows, vis_cols = self.adapter.selection()
        result = operation(selected, vis_rows, vis_cols)
        if result is not None:
            self.after_change(result)

    def delete_or_clear(self, selected, vis_rows, vis_cols):
        """Delete key: whole rows are marked for deletion (or restored);
        anything else clears the selected text cells."""
        rows = full_rows(selected, len(vis_cols))
        if rows:
            result = self.model.toggle_delete([vis_rows[vr] for vr in rows])
            self.later(self.update_hint, DispatcherPriority.Loaded)
            return result
        return self.model.clear(selected, vis_rows, vis_cols)

    def update_hint(self, selection=None):
        """Bottom-left keyboard hint for what's selected."""
        if self.model is None:
            self.HintText.Text = hints.hint("none")
            return
        if self.editing:
            self.HintText.Text = hints.hint("editing")
            return
        selected, vis_rows, vis_cols = selection or self.adapter.selection()
        rows = full_rows(selected, len(vis_cols))
        all_deleted = bool(rows) and all(
            r in self.model.deleted
            for vr in rows for r in self.model.members(vis_rows[vr]))
        self.HintText.Text = hints.hint(hints.context(
            False, bool(selected), bool(rows), all_deleted))
        touched = set(vr for vr, _ in selected)
        self.DeleteRowsButton.Content = (
            u"Restore rows" if touched and all(
                r in self.model.deleted for vr in touched
                for r in self.model.members(vis_rows[vr]))
            else u"Delete rows")
        self.StatusSelection.Text = (
            u"{0} selected in {1}".format(_plural(len(selected), u"cell"),
                                          _plural(len(touched), u"row"))
            if selected else u"")

    def copy_selection(self):
        selected, vis_rows, vis_cols = self.adapter.selection()
        if not selected:
            return
        texts, specs = self.model.copy_block(selected, vis_rows, vis_cols)
        text = clipboard.format_tsv(texts)
        try:
            Clipboard.SetText(text)
        except Exception:
            self.status(u"The clipboard is busy; try again.")
            return
        self.clip_cache = (text, specs)
        self.status(u"Copied {0}.".format(_plural(len(selected), u"cell")))

    def paste_clipboard(self, selected, vis_rows, vis_cols):
        try:
            text = Clipboard.GetText() if Clipboard.ContainsText() else u""
        except Exception:
            text = u""
        if not text or not selected:
            return None
        if self.clip_cache is not None and self.clip_cache[0] == text:
            block = self.clip_cache[1]
        else:
            block = [[("text", value) for value in row]
                     for row in clipboard.parse_tsv(text)]
        return self.model.paste(block, selected, vis_rows, vis_cols)

    def on_cell_tooltip(self, sender, args):
        try:
            r = self.adapter.row_index(sender.DataContext)
            c = self.adapter.column_index(sender.Column)
            tip = self.model.tooltip(r, c)
        except Exception:
            tip = None
        if tip:
            sender.ToolTip = tip
        else:
            args.Handled = True

    def on_grid_double_click(self, sender, args):
        node = args.OriginalSource
        while node is not None and not isinstance(node, (DataGridRowHeader,
                                                         DataGrid)):
            try:
                node = VisualTreeHelper.GetParent(node)
            except Exception:
                return
        if not isinstance(node, DataGridRowHeader) or self.model is None:
            return
        self.show_elements([self.adapter.row_index(node.DataContext)])

    def _selected_display_rows(self):
        """Display rows that hold a selected cell, in grid order."""
        selected, vis_rows, _ = self.adapter.selection()
        return [vis_rows[vr] for vr in sorted(set(vr for vr, _ in selected))]

    def on_show_in_revit(self, sender, args):
        if self.model is None:
            return
        rows = self._selected_display_rows()
        if not rows:
            self.status(u"Select a cell or row first, then Show in Revit.")
            return
        self.show_elements(rows)

    def on_delete_rows(self, sender, args):
        if self.model is None:
            return
        self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)

        def mark(selected, vis_rows, vis_cols):
            rows = sorted(set(vr for vr, _ in selected))
            if not rows:
                self.status(u"Select the rows to delete first.")
                return None
            result = self.model.toggle_delete([vis_rows[vr] for vr in rows])
            self.later(self.update_hint, DispatcherPriority.Loaded)
            return result

        self.run_edit(mark)

    def show_elements(self, display_rows):
        """Select and zoom to the elements of these display rows in Revit."""
        model = self.model
        element_ids = [model.rows[r].element_id
                       for g in display_rows for r in model.members(g)
                       if not model.rows[r].gone]
        if not element_ids:
            return

        def work(uiapp):
            uidoc = uiapp.ActiveUIDocument
            if uidoc is None or not uidoc.Document.Equals(self.doc):
                raise RuntimeError("Switch to the document first.")
            ids = List[ElementId]([make_eid(e) for e in element_ids])
            uidoc.Selection.SetElementIds(ids)
            uidoc.ShowElements(ids)

        def done(result, error):
            if error:
                self.status(str(error))
            else:
                self.status(u"Selected {0} in Revit.".format(
                    _plural(len(element_ids), u"element")))

        self.bridge.submit("show element", work, done)

    # ----- fill handle (drag fill) ---------------------------------------------

    def on_selection_changed(self, sender, args):
        if self.fill_drag is not None:
            return
        self.later(self.update_fill_rect, DispatcherPriority.Loaded)

    def on_grid_moved(self, sender, args):
        self.later(self.place_fill_handle, DispatcherPriority.Loaded)

    def update_fill_rect(self):
        """Remember the selection's bounding rectangle, then place the handle."""
        if self.model is None:
            return
        selection = self.adapter.selection()
        self.update_hint(selection)
        selected = selection[0]
        if not selected:
            self.fill_rect = None
        else:
            self.fill_rect = (min(vr for vr, _ in selected),
                              min(vc for _, vc in selected),
                              max(vr for vr, _ in selected),
                              max(vc for _, vc in selected))
        self.place_fill_handle()

    def _display_columns(self):
        """Grid columns on screen, in display order (visible positions vc)."""
        return [col for col in sorted(self.MainGrid.Columns,
                                      key=lambda col: col.DisplayIndex)
                if col.Visibility == Visibility.Visible]

    def _cell_element(self, vr, vc):
        """The DataGridCell at visible (vr, vc), or None if not on screen."""
        grid = self.MainGrid
        if vr < 0 or vr >= grid.Items.Count:
            return None
        columns = self._display_columns()
        if vc < 0 or vc >= len(columns):
            return None
        row = grid.ItemContainerGenerator.ContainerFromIndex(vr)
        if not isinstance(row, DataGridRow):
            return None
        content = columns[vc].GetCellContent(row)
        node = content
        while node is not None and not isinstance(node, DataGridCell):
            node = VisualTreeHelper.GetParent(node)
        return node

    def place_fill_handle(self):
        handle = self.FillHandle
        rect = (self.fill_drag["target"] if self.fill_drag is not None
                else self.fill_rect)
        if (rect is None or self.model is None or self.busy or self.locked
                or self.editing):
            handle.Visibility = Visibility.Collapsed
            return
        cell = self._cell_element(rect[2], rect[3])
        if cell is None or not cell.IsVisible:
            handle.Visibility = Visibility.Collapsed
            return
        corner = cell.TranslatePoint(Point(cell.ActualWidth, cell.ActualHeight),
                                     self.FillLayer)
        if (corner.X < 0 or corner.Y < 0 or corner.X > self.FillLayer.ActualWidth
                or corner.Y > self.FillLayer.ActualHeight):
            handle.Visibility = Visibility.Collapsed
            return
        Canvas.SetLeft(handle, corner.X - 5)
        Canvas.SetTop(handle, corner.Y - 5)
        handle.Visibility = Visibility.Visible

    def _cell_under_mouse(self, args):
        """Visible (vr, vc) under the mouse, or None."""
        grid = self.MainGrid
        element = grid.InputHitTest(args.GetPosition(grid))
        node = element
        cell = None
        while node is not None and not isinstance(node, DataGridRow):
            if cell is None and isinstance(node, DataGridCell):
                cell = node
            try:
                node = VisualTreeHelper.GetParent(node)
            except Exception:
                return None
        if node is None or cell is None:
            return None
        columns = self._display_columns()
        if cell.Column not in columns:
            return None
        return node.GetIndex(), columns.index(cell.Column)

    def on_fill_down(self, sender, args):
        if self.fill_rect is None or self.busy or self.locked:
            return
        self.close_picker()
        self.fill_drag = {"source": self.fill_rect, "target": self.fill_rect}
        self.FillHandle.CaptureMouse()
        args.Handled = True

    def on_fill_move(self, sender, args):
        drag = self.fill_drag
        if drag is None:
            return
        grid = self.MainGrid
        y = args.GetPosition(grid).Y
        viewer = self.adapter_scroll_viewer()
        if viewer is not None:
            if y > grid.ActualHeight - 12:
                viewer.LineDown()
            elif y < 30:
                viewer.LineUp()
        hit = self._cell_under_mouse(args)
        if hit is None:
            return
        vr, vc = hit
        top, left, bottom, right = drag["source"]
        reach = {"down": vr - bottom, "up": top - vr,
                 "right": vc - right, "left": left - vc}
        direction = max(reach, key=lambda k: reach[k])
        if reach[direction] <= 0:
            target = drag["source"]
        elif direction == "down":
            target = (top, left, vr, right)
        elif direction == "up":
            target = (vr, left, bottom, right)
        elif direction == "right":
            target = (top, left, bottom, vc)
        else:
            target = (top, vc, bottom, right)
        if target != drag["target"]:
            drag["target"] = target
            self.select_rect(target)
            self.place_fill_handle()

    def on_fill_up(self, sender, args):
        drag = self.fill_drag
        if drag is None:
            return
        self.FillHandle.ReleaseMouseCapture()
        self.fill_drag = None
        args.Handled = True
        self.fill_rect = drag["target"]
        if drag["target"] != drag["source"]:
            vis_rows = self.adapter.visible_rows()
            vis_cols = self.adapter.visible_cols()
            self.after_change(self.model.fill_drag(drag["source"],
                                                   drag["target"], vis_rows,
                                                   vis_cols, invert=_ctrl()))
        self.place_fill_handle()

    def adapter_scroll_viewer(self):
        node = self.MainGrid
        stack = [node]
        while stack:
            node = stack.pop()
            if isinstance(node, ScrollViewer):
                return node
            for i in range(VisualTreeHelper.GetChildrenCount(node)):
                stack.append(VisualTreeHelper.GetChild(node, i))
        return None

    def select_rect(self, rect):
        """Select the visible rectangle (used to preview a drag fill)."""
        grid = self.MainGrid
        columns = self._display_columns()
        top, left, bottom, right = rect
        grid.SelectedCells.Clear()
        for vr in range(top, bottom + 1):
            item = grid.Items[vr]
            for vc in range(left, right + 1):
                grid.SelectedCells.Add(DataGridCellInfo(item, columns[vc]))

    # ----- parsing typed lengths -----------------------------------------------

    def on_parse_tick(self, sender, args):
        self.parse_timer.Stop()
        if self.model is None:
            return
        requests = [((r, c), self.model.columns[c].spec, text)
                    for r, c, text in self.model.pending_parses()]
        if not requests:
            return
        model = self.model

        def work(uiapp):
            self.check_doc()
            return parse_requests(self.doc, requests)

        def done(result, error):
            if error or model is not self.model:
                return
            self.after_change(model.apply_parse(result))

        self.bridge.submit("parse values", work, done)

    # ----- filter --------------------------------------------------------------

    def on_filter_changed(self, sender, args):
        self.FilterHint.Visibility = (Visibility.Collapsed if self.FilterBox.Text
                                      else Visibility.Visible)
        self.filter_timer.Stop()
        self.filter_timer.Start()

    def on_filter_tick(self, sender, args):
        self.filter_timer.Stop()
        self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
        self.apply_search()

    def apply_search(self):
        """Apply the search box, then say why the grid is empty (and what
        to do) when it is, and update the row count."""
        model = self.model
        if model is None:
            return
        self.adapter.apply_filter(self.FilterBox.Text)
        text = None
        if not model.rows:
            if model.builder is not None and model.category_count:
                text = (u"No elements pass the filters. Untick or remove a "
                        u"filter in the side pane to see them.")
            elif model.builder is not None:
                text = (u"This model has no elements of this category. "
                        u"Choose another category.")
            elif self.stats and self.stats.get("filtered"):
                text = (u"The filters hide every row. Untick a filter in "
                        u"the side pane to see them.")
            else:
                text = u"This schedule has no rows."
        elif self.MainGrid.Items.Count == 0:
            text = (u"No rows contain '{0}'. Clear the search box to see "
                    u"all rows.".format(self.FilterBox.Text.strip()))
        self.EmptyText.Text = text or u""
        self.EmptyText.Visibility = self._shown(text is not None)
        self.show_row_count()

    # ----- QA/QC side pane --------------------------------------------------------

    def build_pane(self):
        """Fill the parameter and filter lists from the current model."""
        model = self.model
        if model is None:
            return
        self.pane_items = qa.pane_items(model.available, model.columns,
                                        order=self._order_keys())
        self.fill_params()
        self.fill_filters()

    # ----- side-pane sections fold ------------------------------------------

    def _section_parts(self, name):
        return {"schedule": (self.SchedChevron, [self.SchedBody]),
                "hidden": (self.HiddenChevron, [self.HiddenBody]),
                "filters": (self.FilterChevron, [self.FilterBody]),
                "sort": (self.SortChevron, [self.SortBody]),
                "other": (self.OtherChevron, [self.OtherBody])}[name]

    def show_section(self, name, has_items=None):
        """Show a section's body when it has items and isn't folded. The
        heading line (with its count) always stays."""
        if has_items is not None:
            self.section_items[name] = bool(has_items)
        has = self.section_items.get(name, False)
        unfolded = name not in self.collapsed
        chevron, bodies = self._section_parts(name)
        chevron.Text = u"▾" if unfolded else u"▸"
        for body in bodies:
            body.Visibility = self._shown(has and unfolded)
        building = self.mode == B.MODE_BUILDER
        if name == "filters":
            self.RuleEditor.Visibility = self._shown(building and unfolded)
        elif name == "sort":
            self.SortEditor.Visibility = self._shown(building and unfolded)
        elif name == "other":
            # Open, the Not shown list fills the rest of the pane; folded
            # or empty, it shrinks to its heading line.
            self.OtherSection.VerticalAlignment = (
                VerticalAlignment.Stretch if has and unfolded
                else VerticalAlignment.Top)

    def on_section_click(self, sender, args):
        name = getattr(sender, "Tag", None)
        if not name:
            return
        if name in self.collapsed:
            self.collapsed.discard(name)
        else:
            self.collapsed.add(name)
        _save_collapsed(self.collapsed)
        self.show_section(name)
        args.Handled = True

    # ----- column order ------------------------------------------------------

    def _order_keys(self):
        """Column keys in the order the grid shows them: the workspace's
        field order in Builder, the dragged order on a schedule."""
        model = self.model
        if model is not None and model.builder is not None:
            return model.builder.field_keys(model.available)
        return list(self.options.order)

    def _grid_order_keys(self):
        """Every column's key, in the grid's display order."""
        model = self.model
        columns = sorted(self.MainGrid.Columns,
                         key=lambda col: col.DisplayIndex)
        keys = []
        for grid_column in columns:
            key = model.columns[self.adapter.column_index(grid_column)].key
            if key and key not in keys:
                keys.append(key)
        return keys

    def set_order(self, keys, message=None):
        """Keep a new column order: in the workspace (Builder) or for this
        schedule while the window is open."""
        model = self.model
        if model is None:
            return
        if model.builder is not None:
            model.builder.reorder_to_keys(keys, model.available)
        else:
            self.options.order = list(keys)
        self.adapter.apply_order(self._order_keys())
        self.fill_rect = None
        self.FillHandle.Visibility = Visibility.Collapsed
        self.pane_items = qa.pane_items(model.available, model.columns,
                                        order=self._order_keys())
        self.later(self.fill_params)
        if message:
            self.status(message)

    def on_column_reordered(self, sender, args):
        if self.model is None:
            return
        try:
            self.set_order(self._grid_order_keys(),
                           u"Column moved. Save workspace keeps the order."
                           if self.model.builder is not None else
                           u"Column moved (in Schedule Master only; the "
                           u"Revit schedule keeps its order).")
        except Exception:
            self.report_error(u"Couldn't move the column",
                              traceback.format_exc())

    def _pane_column_keys(self):
        return [i["key"] for i in self.pane_items
                if i["group"] == qa.GROUP_SCHEDULE]

    def move_pane_column(self, moved, focus_key=None):
        """Apply a new order of the pane's column list to the grid."""
        self.pane_focus_key = focus_key
        self.set_order(qa.reorder_subset(self._grid_order_keys(), moved))

    def _move_handler(self, key, step):
        def handler(sender, args):
            try:
                shown = self._pane_column_keys()
                if key not in shown:
                    return
                self.move_pane_column(B.move(shown, shown.index(key), step),
                                      key)
            except Exception:
                self.report_error(u"Couldn't move the column",
                                  traceback.format_exc())
        return handler

    # Dragging a field in the pane's column list (the grid follows), with
    # arrows on the row under the mouse and Alt+Up / Alt+Down.

    def _column_row(self, item, box, first, last):
        key = item["key"]
        border = Border()
        border.Tag = key
        # A background, so the whole row takes the drag, not just its text.
        border.SetResourceReference(Border.BackgroundProperty, "PaneSection")
        border.AllowDrop = True
        self._mark_drop(border, None)
        row = DockPanel()
        row.LastChildFill = True
        down = self._small_button(u"▼", u"Move this column right "
                                  u"(Alt+Down)",
                                  self._move_handler(key, 1), not last)
        up = self._small_button(u"▲", u"Move this column left (Alt+Up)",
                                self._move_handler(key, -1), not first)
        arrows = (up, down)
        for arrow in arrows:
            arrow.Visibility = Visibility.Hidden
        row.Children.Add(down)
        row.Children.Add(up)
        grip = TextBlock()
        grip.Text = u"≡"
        grip.Margin = Thickness(0, 0, 4, 0)
        grip.VerticalAlignment = VerticalAlignment.Center
        grip.Cursor = Cursors.SizeNS
        grip.ToolTip = u"Drag to move this column (the grid follows)"
        grip.SetResourceReference(TextBlock.ForegroundProperty, "FgMuted")
        DockPanel.SetDock(grip, Dock.Left)
        row.Children.Add(grip)
        row.Children.Add(box)
        border.Child = row

        def show_arrows(flag):
            for arrow in arrows:
                arrow.Visibility = (Visibility.Visible if flag
                                    else Visibility.Hidden)

        border.MouseEnter += lambda s, a: show_arrows(True)
        border.MouseLeave += lambda s, a: show_arrows(
            border.IsKeyboardFocusWithin)
        border.IsKeyboardFocusWithinChanged += lambda s, a: show_arrows(
            border.IsKeyboardFocusWithin or border.IsMouseOver)
        border.PreviewMouseLeftButtonDown += self.on_pane_press
        border.PreviewMouseMove += self.on_pane_drag_move
        border.DragOver += self.on_pane_drag_over
        border.DragLeave += lambda s, a: self._mark_drop(s, None)
        border.Drop += self.on_pane_drop
        border.PreviewKeyDown += self.on_pane_row_key
        self.pane_rows[key] = (border, box)
        return border

    def _mark_drop(self, border, after):
        """Draw where a dragged field would land: a line above the row
        (after=False), below it (True), or none (None). Padding swaps with
        the line so the row never shifts."""
        border.SetResourceReference(Border.BorderBrushProperty, "Accent")
        if after is None:
            border.BorderThickness = Thickness(0)
            border.Padding = Thickness(0, 2, 0, 2)
        elif after:
            border.BorderThickness = Thickness(0, 0, 0, 2)
            border.Padding = Thickness(0, 2, 0, 0)
        else:
            border.BorderThickness = Thickness(0, 2, 0, 0)
            border.Padding = Thickness(0, 0, 0, 2)

    def on_pane_press(self, sender, args):
        if self.busy or self.locked:
            return
        self.pane_drag = {"key": sender.Tag,
                          "start": args.GetPosition(self.SchedStack)}

    def on_pane_drag_move(self, sender, args):
        drag = self.pane_drag
        if drag is None:
            return
        if args.LeftButton.ToString() != "Pressed":
            self.pane_drag = None
            return
        point = args.GetPosition(self.SchedStack)
        if (abs(point.Y - drag["start"].Y)
                < SystemParameters.MinimumVerticalDragDistance):
            return
        self.pane_drag = None
        try:
            DragDrop.DoDragDrop(sender, DataObject("FlyLowColumn",
                                                   drag["key"]),
                                DragDropEffects.Move)
        except Exception:
            self.report_error(u"Couldn't move the column",
                              traceback.format_exc())

    def _drop_after(self, sender, args):
        return args.GetPosition(sender).Y > sender.ActualHeight / 2.0

    def on_pane_drag_over(self, sender, args):
        if not args.Data.GetDataPresent("FlyLowColumn"):
            args.Effects = getattr(DragDropEffects, "None")
        else:
            args.Effects = DragDropEffects.Move
            self._mark_drop(sender, self._drop_after(sender, args))
        args.Handled = True

    def on_pane_drop(self, sender, args):
        self._mark_drop(sender, None)
        if not args.Data.GetDataPresent("FlyLowColumn"):
            return
        args.Handled = True
        key = args.Data.GetData("FlyLowColumn")
        try:
            shown = self._pane_column_keys()
            moved = qa.move_to(shown, key, sender.Tag,
                               self._drop_after(sender, args))
            if moved != shown:
                self.move_pane_column(moved)
        except Exception:
            self.report_error(u"Couldn't move the column",
                              traceback.format_exc())

    def on_pane_row_key(self, sender, args):
        """Alt+Up / Alt+Down move the focused field (Alt turns the key
        into a system key)."""
        if args.Key != Key.System or args.SystemKey not in (Key.Up,
                                                            Key.Down):
            return
        args.Handled = True
        key = sender.Tag
        shown = self._pane_column_keys()
        if key in shown:
            self.move_pane_column(
                B.move(shown, shown.index(key),
                       -1 if args.SystemKey == Key.Up else 1), key)

    def _check(self, content, checked, handler, tooltip=None):
        box = CheckBox()
        box.Content = content
        box.IsChecked = bool(checked)
        box.Margin = Thickness(0, 2, 0, 2)
        if tooltip:
            box.ToolTip = tooltip
        box.Checked += handler
        box.Unchecked += handler
        return box

    def fill_params(self):
        """The three parameter groups: in schedule, hidden, not shown (the
        search box filters the not-shown list). Rebuilt after a reload, so
        the not-shown list keeps its scroll position."""
        offset = self.ParamScroll.VerticalOffset
        stacks = {qa.GROUP_SCHEDULE: self.SchedStack,
                  qa.GROUP_HIDDEN: self.HiddenStack,
                  qa.GROUP_OTHER: self.ParamStack}
        for stack in stacks.values():
            stack.Children.Clear()
        needle = self.ParamSearch.Text
        self.pane_rows = {}
        schedule_items = []
        last_schedule = next((i for i in reversed(self.pane_items)
                              if i["group"] == qa.GROUP_SCHEDULE), None)
        for item in self.pane_items:
            if item["group"] == qa.GROUP_OTHER and not qa.matches(item,
                                                                  needle):
                continue
            block = TextBlock()
            block.TextWrapping = TextWrapping.Wrap
            block.Inlines.Add(Run(item["name"]))
            if item["tag"]:
                # Muted tags; "type" in bold uppercase, matching the grid
                # header's TYPE badge (editing it changes every instance).
                parts = item["tag"].split(u" · ")
                for i, part in enumerate(parts):
                    is_type = part == u"type"
                    tag = Run((u"  " if i == 0 else u" · ")
                              + (u"TYPE" if is_type else part))
                    tag.FontSize = 9 if is_type else 10
                    if is_type:
                        tag.FontWeight = FontWeights.SemiBold
                    tag.SetResourceReference(TextElement.ForegroundProperty,
                                             "FgMuted")
                    block.Inlines.Add(tag)
            box = self._check(block, item["checked"],
                              self._param_handler(item))
            if item["group"] == qa.GROUP_OTHER and not item["checked"]:
                # Available, not yet a column: dimmer than the schedule's
                # own fields, so the groups read apart at a glance.
                box.SetResourceReference(CheckBox.ForegroundProperty,
                                         "FgMuted")
            if item["group"] == qa.GROUP_SCHEDULE:
                # The column menu: drag a field (the grid follows, as when
                # dragging a header), arrows on the row under the mouse,
                # Alt+Up / Alt+Down from the keyboard.
                first = not schedule_items
                schedule_items.append(item)
                stacks[item["group"]].Children.Add(self._column_row(
                    item, box, first, item is last_schedule))
                continue
            stacks[item["group"]].Children.Add(box)
        self.show_pane_counts()
        groups = set(i["group"] for i in self.pane_items)
        self.HiddenSection.Visibility = self._shown(
            qa.GROUP_HIDDEN in groups and self.mode != B.MODE_BUILDER)
        self.show_section("hidden", qa.GROUP_HIDDEN in groups)
        self.show_section("schedule", qa.GROUP_SCHEDULE in groups)
        self.show_section("other", qa.GROUP_OTHER in groups)
        focus = self.pane_rows.get(self.pane_focus_key)
        self.pane_focus_key = None
        if focus is not None:
            self.later(focus[1].Focus, DispatcherPriority.Loaded)
        self.later(lambda: self.ParamScroll.ScrollToVerticalOffset(offset),
                   DispatcherPriority.Loaded)

    @staticmethod
    def _shown(flag):
        return Visibility.Visible if flag else Visibility.Collapsed

    def show_pane_counts(self):
        for group, label in ((qa.GROUP_SCHEDULE, self.SchedCount),
                             (qa.GROUP_HIDDEN, self.HiddenCount),
                             (qa.GROUP_OTHER, self.ParamCount)):
            items = [i for i in self.pane_items if i["group"] == group]
            label.Text = qa.pane_count(
                sum(1 for i in items if i["checked"]), len(items), u"shown")

    def _param_handler(self, item):
        def handler(sender, args):
            if self.quiet_toggles:
                return
            try:
                self.on_param_toggled(item, bool(sender.IsChecked))
            except Exception:
                self.report_error(u"Couldn't change the columns",
                                  traceback.format_exc())
        return handler

    def on_param_toggled(self, item, checked):
        model = self.model
        if model is None:
            return
        self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
        item["checked"] = checked
        if model.builder is not None:
            self.toggle_builder_field(item, checked)
            return
        if item["column"] is not None:
            # Already read: showing or hiding it is instant. Rebuild the
            # list so labels that depend on the tick ("tool only") follow.
            self.adapter.set_column_shown(item["column"], checked)
            self.after_columns_changed()
            return
        if not checked:
            return
        field = next((f for f in model.available
                      if f["key"] == item["key"]), None)
        if field is None:
            return
        new = self.options.copy()
        new.add_extra(field["key"], field["param_id"], field["is_type"],
                      field["name"])
        self.apply_options(new, u"Added '{0}' (in Schedule Master only)."
                           .format(field["name"]))

    def after_columns_changed(self):
        model = self.model
        self.fill_rect = None
        self.FillHandle.Visibility = Visibility.Collapsed
        self.pane_items = qa.pane_items(model.available, model.columns,
                                        order=self._order_keys())
        self.later(self.fill_params)
        self.show_row_count()

    def toggle_builder_field(self, item, checked):
        """Builder: ticking a parameter in Not shown adds it to the
        workspace's columns (it moves up to Columns, at the end); unticking
        one in Columns takes it out again (back to Not shown). A column
        already read (for a filter or a sort) changes in place; any other
        is read with a reload."""
        model = self.model
        state = model.builder
        field = next((f for f in model.available
                      if f["key"] == item["key"]), None)
        c = item["column"]
        column = model.columns[c] if c is not None else None
        if field is None and column is None:
            return
        ref = (B.ref_of(field) if field is not None else
               {"name": column.heading, "is_type": bool(column.is_type),
                "bip": column.param_id if (column.param_id or 0) < 0
                else None, "guid": None})
        name = field["name"] if field is not None else column.heading
        in_columns = item["group"] == qa.GROUP_SCHEDULE
        if in_columns and not checked:
            state.remove_field(ref)
            column.extra = True   # still read if a filter or sort uses it
            self.adapter.set_column_shown(c, False)
            self.adapter.refresh_header(c)
            self.after_columns_changed()
            self.status(u"Moved '{0}' back to Not shown.".format(name))
            return
        if in_columns:
            # A column the workspace keeps hidden (shown: false).
            index = state.field_index(ref)
            if index is not None:
                state.fields[index]["shown"] = True
            self.adapter.set_column_shown(c, True)
            self.after_columns_changed()
            return
        if not checked:
            return
        if column is not None:
            state.add_field(ref)
            column.extra = False
            self.adapter.set_column_shown(c, True)
            self.adapter.refresh_header(c)
            self.adapter.apply_order(self._order_keys())
            self.after_columns_changed()
            self.status(u"Added '{0}' to the columns. Save workspace keeps "
                        u"it.".format(name))
            return
        new = self.options.copy()
        new.builder.add_field(ref)
        self.apply_options(new, u"Added '{0}' to the columns. Save "
                           u"workspace keeps it.".format(name))

    def on_param_search(self, sender, args):
        self.ParamSearchHint.Visibility = (Visibility.Collapsed
                                           if self.ParamSearch.Text
                                           else Visibility.Visible)
        self.fill_params()
        self.later(self.ParamScroll.ScrollToTop, DispatcherPriority.Loaded)

    def fill_filters(self):
        model = self.model
        self.FilterStack.Children.Clear()
        if model.builder is not None:
            self.fill_rules()
            return
        # No filters: the group collapses to its heading line ("FILTERS
        # none"), with the reason on the heading's tooltip.
        if model.all_areas:
            self.show_section("filters", False)
            self.FilterCount.Text = u"not used"
            self.FilterHeader.ToolTip = (
                u"All areas lists every area in every scheme, so no "
                u"schedule filters apply. The In schedule column shows "
                u"which ones this schedule lists.")
            return
        self.FilterHeader.ToolTip = self.filter_tip
        if not model.filters:
            self.show_section("filters", False)
            self.FilterCount.Text = qa.pane_count(0, 0, u"on")
            return
        self.show_section("filters", True)
        for f in model.filters:
            block = TextBlock()
            block.Text = f["label"]
            block.TextWrapping = TextWrapping.Wrap
            box = self._check(
                block, f["index"] not in model.disabled,
                self._filter_handler(f["index"]),
                u"Untick to also show the elements this filter leaves out. "
                u"The Revit schedule keeps the filter.")
            self.FilterStack.Children.Add(box)
        on = len(model.filters) - len(model.disabled)
        self.FilterCount.Text = qa.pane_count(on, len(model.filters), u"on")

    def _filter_handler(self, index):
        def handler(sender, args):
            if self.quiet_toggles:
                return
            try:
                self.on_filter_toggled(index, bool(sender.IsChecked))
            except Exception:
                self.report_error(u"Couldn't change the filters",
                                  traceback.format_exc())
        return handler

    def on_filter_toggled(self, index, on):
        if self.model is None:
            return
        new = self.options.copy()
        if on:
            new.disabled.discard(index)
        else:
            new.disabled.add(index)
        self.apply_options(new)

    def apply_options(self, new, message=None):
        """Reload the current schedule with new view options, keeping
        unsaved edits. Asks first when rows (and edits on them) can drop
        out."""
        model = self.model
        if model is None or self.busy or self.locked:
            self.build_pane()
            return
        self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
        if (new.hides_rows_of(self.options) and model.pending_count() > 0
                and not _ask(
                    u"Rows this hides drop out of the grid, and any unsaved "
                    u"edits on them are discarded. Save first to keep them.",
                    u"Hide rows and discard", u"Keep them")):
            self.build_pane()  # put the ticks back
            return
        after = (lambda: self.status(message)) if message else None
        self.later(lambda: self.load_schedule(model.schedule_id,
                                              keep_edits_from=model,
                                              after=after, options=new),
                   DispatcherPriority.ContextIdle)

    # ----- refresh -------------------------------------------------------------

    def on_refresh(self, sender, args):
        if self.busy or self.locked or self.model is None:
            return
        self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
        old = self.model
        self.later(lambda: self.load_schedule(old.schedule_id,
                                              keep_edits_from=old,
                                              options=self.options.copy()),
                   DispatcherPriority.ContextIdle)

    # ----- save ----------------------------------------------------------------

    def on_save(self, sender, args):
        if self.busy or self.locked or self.model is None:
            return
        self.MainGrid.CommitEdit(DataGridEditingUnit.Cell, True)
        self.MainGrid.CommitEdit(DataGridEditingUnit.Row, True)
        # Let a just-committed cell edit reach the model first.
        self.later(self.start_save, DispatcherPriority.ContextIdle)

    def start_save(self):
        items = self.model.save_items()
        deletes = self.model.delete_items()
        if not items and not deletes:
            invalid = self.model.invalid_count()
            self.status(u"Nothing to save." + (
                u" Fix or clear {0} first.".format(
                    _plural(invalid, u"invalid cell")) if invalid else u""))
            return
        self.set_busy(True, u"Checking edits against the model...")

        def work(uiapp):
            self.check_doc()
            return preflight(self.doc, items, deletes)

        def done(result, error):
            self.set_busy(False, u"")
            if error:
                self.report_error(u"Couldn't check the edits", str(error))
                return
            self.later(lambda: self.review(items, result, deletes))

        self.bridge.submit("preflight", work, done)

    def review(self, items, report, deletes=()):
        dialog = ReviewDialog(self, items, report, self.model.invalid_count(),
                              self.theme_name, deletes)
        dialog.ShowDialog()
        if not dialog.confirmed:
            self.status(u"Save cancelled.")
            return
        keep_mine = dialog.keep_mine
        model = self.model
        self.set_busy(True, u"Saving...")

        def work(uiapp):
            self.check_doc()
            outcome = save(self.doc, items, keep_mine, deletes)
            if model.builder is not None:
                outcome["present"] = builder_element_ids(
                    self.doc, model.builder.category["id"])
            else:
                outcome["present"] = schedule_element_ids(self.doc,
                                                          model.schedule_id)
            return outcome

        def done(outcome, error):
            self.set_busy(False, u"")
            if error:
                self.report_error(u"Save failed; nothing was written",
                                  str(error))
                return
            self.apply_outcome(model, outcome)

        self.bridge.submit("save", work, done)

    def apply_outcome(self, model, outcome):
        results = outcome["results"]
        conflicts = dict((key, r["conflict_text"]) for key, r in results.items()
                         if "conflict_text" in r)
        others = dict((key, r) for key, r in results.items()
                      if key not in conflicts)
        keys = set(model.apply_save_results(others, outcome["present"]).keys)
        keys.update(model.mark_conflicts(conflicts).keys)
        if model is self.model:
            self.adapter.refresh_keys(keys)
            self.update_pending()

        counts = {"saved": 0, "warning": 0, "skipped": 0, "failed": 0,
                  "deleted": 0}
        warnings = []
        for r in results.values():
            counts[r["status"]] = counts.get(r["status"], 0) + 1
            if r["status"] == "warning" and r.get("reason"):
                warnings.append(r["reason"])
        parts = []
        if counts["saved"] + counts["warning"] or not counts["deleted"]:
            parts.append(u"Saved {0}.".format(counts["saved"]
                                              + counts["warning"]))
        if counts["deleted"]:
            parts.append(u"Deleted {0}.".format(
                _plural(counts["deleted"], u"element")))
        if counts["skipped"]:
            parts.append(u"Skipped {0} (hover the orange cells for why)."
                         .format(counts["skipped"]))
        if counts["failed"]:
            parts.append(u"Failed {0}.".format(counts["failed"]))
        if warnings:
            parts.append(u"Revit warnings: {0}".format(u"; ".join(
                sorted(set(warnings))[:3])))
        if outcome.get("borrowed", 0) > config.SYNC_NUDGE_THRESHOLD:
            parts.append(u"{0} elements are now borrowed: Synchronize with "
                         u"Central when you can.".format(outcome["borrowed"]))
        warn = bool(counts["skipped"] or counts["failed"] or warnings)
        text = u" ".join(parts)
        if outcome.get("deleted") and model is self.model:
            # Reload so deleted rows (and anything Revit deleted with them)
            # drop out; unsaved edits and marks carry over.
            self.load_schedule(model.schedule_id, keep_edits_from=model,
                               after=lambda: self.show_banner(text, warn=warn))
            return
        self.show_banner(text, warn=warn)

    # ----- document watch ------------------------------------------------------

    def on_stale(self, text):
        if self.busy or self.model is None:
            return
        self.show_banner(text, action=(u"Refresh", lambda: self.on_refresh(
            None, None)))

    def on_lock(self, reason):
        if self.locked == "closed":
            return
        self.locked = reason
        self.MainGrid.CancelEdit()
        if reason == "closed":
            self.show_banner(u"The document was closed. Close this window.",
                             warn=True)
        else:
            self.show_banner(u"Another document is active. Switch back to "
                             u"{0} to keep editing.".format(self.doc.Title),
                             warn=True)
        self.update_buttons()

    def on_unlock(self):
        if self.locked == "inactive":
            self.locked = None
            self.hide_banner()
            self.update_buttons()

    def on_schedule_activated(self, schedule_id, name):
        """Revit made a schedule active. Only the dropdown changes what the
        editor shows, so this just keeps the dropdown's list complete (a
        schedule made after the window opened)."""
        if self.schedules and not any(sid == schedule_id
                                      for sid, _ in self.schedules):
            self.schedules.append((schedule_id, name))
            self.schedules.sort(key=lambda item: item[1].lower())

    # ----- closing -------------------------------------------------------------

    def on_closing(self, sender, args):
        if self.closing_confirmed or self.locked == "closed":
            return
        if self.model is not None and self.model.pending_count() > 0:
            if not _ask(u"Closing discards {0}.".format(
                    _plural(self.model.pending_count(), u"unsaved edit")),
                    u"Close and discard", u"Keep editing"):
                args.Cancel = True
                return
        self.closing_confirmed = True

    def on_closed(self, sender, args):
        self._save_size()
        self.parse_timer.Stop()
        self.filter_timer.Stop()
        watch, bridge = self.watch, self.bridge
        bridge.submit("clean up", lambda uiapp: watch.unsubscribe(),
                      lambda result, error: bridge.dispose())
        if self.on_gone:
            self.on_gone()
