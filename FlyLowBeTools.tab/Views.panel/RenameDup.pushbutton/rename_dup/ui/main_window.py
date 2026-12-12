# -*- coding: utf-8 -*-
"""The Rename&Dup window. IronPython only.

Modal: the window only plans. When the user clicks Run it closes with
.confirmed set, and app.py makes the changes. All naming logic is in
flylow_rename.plan; this module moves values between the controls, the
settings dict and the preview.
"""
import copy
import os
import traceback

import clr
from System import Action, Boolean, String, TimeSpan
from System.Data import DataTable
from System.Windows import RoutedEventHandler, Visibility
from System.Windows.Controls import DataGridEditAction
from System.Windows.Controls.Primitives import ButtonBase
from System.Windows.Input import Key
from System.Windows.Interop import WindowInteropHelper
from System.Windows.Threading import DispatcherPriority, DispatcherTimer

from pyrevit import forms, script

from flylow_rename import hints, plan, rules as R, settings as S
from flylow_ui import theme, window_place
from rename_dup import APP_NAME, __version__

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "main_window.xaml")

STATUS_TEXT = {
    "ok": u"Ready", "conflict": u"Name clash", "invalid": u"Invalid",
    "skipped": u"Skipped", "owned": u"Owned", "unchanged": u"No change",
}

# Rule-set tab -> radio button name
TABS = (("views", "TabViews"), ("sheet_number", "TabNumber"),
        ("sheet_name", "TabName"), ("sheet_views", "TabPlaced"),
        ("groups", "TabGroupTypes"), ("group_parts", "TabGroupParts"))

# Rule sets whose rules can follow their parent's suffix: rule set ->
# (setting / rule-group key, label for the checkbox)
SAME = {
    "sheet_views": ("sheet_views_same",
                    u"Use the same suffix as the sheet name"),
    "group_parts": ("group_parts_same",
                    u"Use the same suffix as the group type"),
}

VIEW_KINDS = set(["view", "legend", "schedule"])

REFRESH_MS = 120


def _plural(n, word, plural=None):
    return u"{0} {1}".format(n, word if n == 1 else (plural or word + u"s"))


def _like_escape(text):
    """Escape text for a DataView RowFilter LIKE pattern."""
    out = u""
    for ch in text:
        if ch in u"[]*%":
            out += u"[" + ch + u"]"
        elif ch == u"'":
            out += u"''"
        else:
            out += ch
    return out


def _tag(combo):
    item = combo.SelectedItem
    return item.Tag if item is not None else None


def _select_tag(combo, tag):
    for index, item in enumerate(combo.Items):
        if item.Tag == tag:
            combo.SelectedIndex = index
            return


def _int(text, default):
    try:
        return int(u"{0}".format(text).strip())
    except (TypeError, ValueError):
        return default


class MainWindow(forms.WPFWindow):
    """Pick items, set options and rules, check the preview, Run."""

    def __init__(self, uiapp, collector, settings, selected_ids, cfg=None):
        forms.WPFWindow.__init__(self, XAML)
        self.cfg = cfg
        self.logger = script.get_logger()
        theme.load_styles(self)
        theme.apply(self, theme.revit_theme())
        try:
            WindowInteropHelper(self).Owner = uiapp.MainWindowHandle
        except Exception:
            pass
        self.Title = u"{0}  v{1}".format(APP_NAME, __version__)

        self.collector = collector
        self.settings = S.copy_of(settings)
        self.overrides = {}
        self.fix = False
        self.loading = True
        self.confirmed = False
        self.rows = []
        self.items = []
        self.active_rules = "views"
        self.last_box = self.PatternBox
        # Rule groups for this session. Group 0 (Main) lives in
        # self.settings and is remembered; extra groups are not.
        self.groups = []          # [{"name", "rules", "sheet_views_same",
        #                             "group_parts_same"}]
        self.assign = {}          # preview row key -> group number
        self.manual = {}          # preview row key -> name typed by hand
        self.active_group = 0
        self.editing = False

        self._build_items_table(selected_ids)
        self._build_preview_table()
        self._write_controls()
        self._wire()

        self.timer = DispatcherTimer()
        self.timer.Interval = TimeSpan.FromMilliseconds(REFRESH_MS)
        self.timer.Tick += self.on_timer

        self.loading = False
        self.refresh()
        if cfg is not None:
            # Reopen at the last size and spot (UX standards §4).
            window_place.restore(self, cfg, "window", min_size=(980, 600))
            self.Closing += self.on_closing

    # ----- setup -------------------------------------------------------------

    def _build_items_table(self, selected_ids):
        table = DataTable()
        table.Columns.Add("Checked", clr.GetClrType(Boolean))
        for name in ("Name", "Type", "Kind", "Id"):
            table.Columns.Add(name, clr.GetClrType(String))
        selected = set(selected_ids)
        for item in self.collector.items:
            table.Rows.Add(item["id"] in selected, item["display"],
                           item["type_label"], item["kind"],
                           u"{0}".format(item["id"]))
        self.items_table = table
        self.ItemsGrid.ItemsSource = table.DefaultView
        self.TickedOnly.IsChecked = bool(selected)
        self._apply_filter()

    def _build_preview_table(self):
        table = DataTable()
        for name in ("Key", "Kind", "Original", "New", "Group", "Option",
                     "Status", "StatusText", "Message"):
            table.Columns.Add(name, clr.GetClrType(String))
        self.preview_table = table
        self.PreviewGrid.ItemsSource = table.DefaultView

    def _wire(self):
        self.ModeDuplicate.Checked += self.on_changed
        self.ModeRename.Checked += self.on_changed
        self.CopiesBox.TextChanged += self.on_changed
        self.CopiesBox.PreviewKeyDown += self.on_copies_key
        self.CopiesUp.Click += self.on_copies_up
        self.CopiesDown.Click += self.on_copies_down
        for name in ("ViewDup", "ViewDetail", "ViewDep", "SheetEmpty",
                     "SheetDetail"):
            getattr(self, name).Checked += self.on_changed
        self.SheetViews.SelectionChanged += self.on_changed
        for name in ("GroupSwap", "GroupNested"):
            box = getattr(self, name)
            box.Checked += self.on_changed
            box.Unchecked += self.on_changed
        for _, name in TABS:
            getattr(self, name).Checked += self.on_tab
        for name in ("PrefixBox", "SuffixBox", "FindBox", "ReplaceBox",
                     "PatternBox"):
            box = getattr(self, name)
            box.TextChanged += self.on_rule_changed
            box.GotKeyboardFocus += self.on_box_focus
        for name in ("MatchCase", "FullRename", "StripCopy", "RegexBox"):
            box = getattr(self, name)
            box.Checked += self.on_rule_changed
            box.Unchecked += self.on_rule_changed
        self.CaseBox.SelectionChanged += self.on_rule_changed
        self.NumberMode.SelectionChanged += self.on_changed
        self.PlacedSame.Checked += self.on_changed
        self.PlacedSame.Unchecked += self.on_changed
        for name in ("CounterStart", "CounterStep", "CounterPad",
                     "CounterList"):
            getattr(self, name).TextChanged += self.on_changed
        self.CounterStyle.SelectionChanged += self.on_changed
        self.GroupList.SelectionChanged += self.on_group_pick
        self.GroupName.TextChanged += self.on_group_name
        self.DeleteGroupButton.Click += self.on_delete_group
        self.NewGroupButton.Click += self.on_new_group
        self.PreviewGrid.SelectionChanged += self.on_preview_select
        self.PreviewGrid.BeginningEdit += self.on_begin_edit
        self.PreviewGrid.CellEditEnding += self.on_end_edit
        self.TokenPicker.SelectionChanged += self.on_token
        self.AdvancedButton.Click += self.on_advanced

        self.FilterBox.TextChanged += self.on_filter
        self.KindFilter.SelectionChanged += self.on_filter
        self.TickedOnly.Checked += self.on_filter
        self.TickedOnly.Unchecked += self.on_filter
        self.TickAllButton.Click += self.on_tick_all
        self.UntickAllButton.Click += self.on_untick_all
        self.ItemsGrid.AddHandler(ButtonBase.ClickEvent,
                                  RoutedEventHandler(self.on_item_click))
        self.ItemsGrid.PreviewKeyDown += self.on_items_key

        self.OverrideBox.SelectionChanged += self.on_override
        self.FixButton.Click += self.on_fix
        self.RunButton.Click += self.on_run
        self.CancelButton.Click += self.on_cancel
        self.PreviewGotKeyboardFocus += self.on_focus
        self.ShortcutHelp.ToolTip = hints.shortcut_list()
        self._update_hint()

    # ----- settings <-> controls ----------------------------------------------

    def _write_controls(self):
        s = self.settings
        (self.ModeRename if s["mode"] == "rename"
         else self.ModeDuplicate).IsChecked = True
        self.CopiesBox.Text = u"{0}".format(s["copies"])
        {"duplicate": self.ViewDup, "detailing": self.ViewDetail,
         "dependent": self.ViewDep}[s["view_option"]].IsChecked = True
        (self.SheetDetail if s["sheet_detailing"]
         else self.SheetEmpty).IsChecked = True
        _select_tag(self.SheetViews, s["sheet_views"])
        _select_tag(self.NumberMode, s["number_mode"])
        self.PlacedSame.IsChecked = s["sheet_views_same"]
        self.GroupSwap.IsChecked = s["group_swap"]
        self.GroupNested.IsChecked = s["group_nested"]
        self.CounterStart.Text = u"{0}".format(s["counter"]["start"])
        self.CounterStep.Text = u"{0}".format(s["counter"]["step"])
        self.CounterPad.Text = u"{0}".format(s["counter"]["pad"])
        _select_tag(self.CounterStyle, s["counter"]["style"])
        self.CounterList.Text = s["counter"]["list"]
        self.TabViews.IsChecked = True
        self.GroupName.Text = u"Main"
        self.GroupName.IsEnabled = False
        self.DeleteGroupButton.IsEnabled = False
        self._write_rules(s["rules"]["views"])

    def _write_rules(self, rules):
        was = self.loading
        self.loading = True
        self.PrefixBox.Text = rules["prefix"]
        self.SuffixBox.Text = rules["suffix"]
        self.FindBox.Text = rules["find"]
        self.ReplaceBox.Text = rules["replace"]
        self.MatchCase.IsChecked = rules["match_case"]
        self.RegexBox.IsChecked = rules["regex"]
        self.FullRename.IsChecked = rules["full"]
        self.PatternBox.Text = rules["pattern"]
        _select_tag(self.CaseBox, rules["case"])
        self.StripCopy.IsChecked = rules["strip_copy"]
        self.loading = was

    def _read_rules(self):
        return R.make_rules(
            prefix=self.PrefixBox.Text, suffix=self.SuffixBox.Text,
            find=self.FindBox.Text, replace=self.ReplaceBox.Text,
            match_case=bool(self.MatchCase.IsChecked),
            regex=bool(self.RegexBox.IsChecked),
            full=bool(self.FullRename.IsChecked),
            pattern=self.PatternBox.Text,
            case=_tag(self.CaseBox) or "keep",
            strip_copy=bool(self.StripCopy.IsChecked))

    def _read_int(self, box, default, low, high):
        value = _int(box.Text, None)
        if value is None or not low <= value <= high:
            box.BorderBrush = self.FindResource("InvalidBorder")
            return default
        box.BorderBrush = self.FindResource("Border")
        return value

    def _read_controls(self):
        s = self.settings
        s["mode"] = "rename" if self.ModeRename.IsChecked else "duplicate"
        s["copies"] = self._read_int(self.CopiesBox, 1, 1, plan.MAX_COPIES)
        s["view_option"] = ("detailing" if self.ViewDetail.IsChecked else
                            "dependent" if self.ViewDep.IsChecked else
                            "duplicate")
        s["sheet_views"] = _tag(self.SheetViews) or "none"
        s["sheet_detailing"] = bool(self.SheetDetail.IsChecked)
        s["number_mode"] = _tag(self.NumberMode) or "letter"
        s["group_swap"] = bool(self.GroupSwap.IsChecked)
        s["group_nested"] = bool(self.GroupNested.IsChecked)
        s["counter"] = {
            "start": self._read_int(self.CounterStart, 1, -999999, 999999),
            "step": self._read_int(self.CounterStep, 1, -9999, 9999),
            "pad": self._read_int(self.CounterPad, 1, 1, 6),
            "style": _tag(self.CounterStyle) or "number",
            "list": self.CounterList.Text or u"",
        }
        self._store_fields()

    # ----- rule groups --------------------------------------------------------

    def _group(self, index=None):
        """The rule group dict for index (default: the active group).
        Group 0 is a view onto self.settings."""
        index = self.active_group if index is None else index
        if index == 0:
            return plan.main_group(self.settings)
        return self.groups[index - 1]

    def _same(self, group=None):
        """True if the active rule set follows its parent's suffix."""
        if self.active_rules not in SAME:
            return False
        group = group or self._group()
        return group.get(SAME[self.active_rules][0], True)

    def _set_same(self, value):
        if self.active_rules not in SAME:
            return
        key = SAME[self.active_rules][0]
        if self.active_group == 0:
            self.settings[key] = value
        else:
            self.groups[self.active_group - 1][key] = value

    def _store_fields(self):
        """Save the rule boxes into the active group's active rule set."""
        same = bool(self.PlacedSame.IsChecked)
        self._set_same(same)
        if not (self.active_rules in SAME and same):
            self._group()["rules"][self.active_rules] = self._read_rules()

    def _switch_group(self, index, store=True):
        if store:
            self._store_fields()
        self.active_group = index
        group = self._group()
        was = self.loading
        self.loading = True
        self.PlacedSame.IsChecked = self._same(group)
        self.GroupName.Text = group["name"] if index else u"Main"
        self.GroupName.IsEnabled = index > 0
        self.DeleteGroupButton.IsEnabled = index > 0
        self.loading = was
        self._write_rules(group["rules"][self.active_rules])

    def _update_groups(self, rows):
        self._show(self.GroupsPanel, bool(self.groups))
        if not self.groups:
            return
        counts = {}
        for row in rows:
            counts[row["rule_group"]] = counts.get(row["rule_group"], 0) + 1
        labels = []
        for index in range(len(self.groups) + 1):
            name = u"Main" if index == 0 else self.groups[index - 1]["name"]
            labels.append(u"{0}  \u00B7  {1}".format(
                name, _plural(counts.get(index, 0), u"row")))
        was = self.loading
        self.loading = True
        if [u"{0}".format(i) for i in self.GroupList.Items] != labels:
            self.GroupList.Items.Clear()
            for label in labels:
                self.GroupList.Items.Add(label)
        self.GroupList.SelectedIndex = self.active_group
        self.loading = was

    def _group_label(self, row):
        if row.get("manual"):
            return u"Typed"
        if not self.groups:
            return u""
        if row["rule_group"] == 0:
            return u"Main"
        return self.groups[row["rule_group"] - 1]["name"]

    # ----- items list ---------------------------------------------------------

    def _apply_filter(self):
        parts = []
        text = (self.FilterBox.Text or u"").strip()
        self.FilterHint.Visibility = (Visibility.Collapsed if text
                                      else Visibility.Visible)
        if text:
            parts.append(u"Name LIKE '%{0}%'".format(_like_escape(text)))
        kind = _tag(self.KindFilter)
        if kind and kind != "all":
            parts.append(u"Kind = '{0}'".format(kind))
        if self.TickedOnly.IsChecked:
            parts.append(u"Checked = true")
        self.items_table.DefaultView.RowFilter = u" AND ".join(parts)

    def _ticked(self):
        items = []
        for row in self.items_table.Rows:
            if row["Checked"]:
                items.append(self.collector.by_id[int(row["Id"])])
        return items

    def _prepare(self, items):
        """Read the details the plan needs, only for ticked items."""
        s = self.settings
        want_placed = (s["mode"] == "duplicate"
                       and s["sheet_views"] != "none")
        for item in items:
            self.collector.details(item)
            if item["kind"] == "sheet":
                item["placed"] = (self.collector.placed(item)
                                  if want_placed else [])
            rename = s["mode"] == "rename"
            item["owned"] = self.collector.owner(item) if rename else None
            if item["kind"] in plan.GROUP_KINDS:
                self.collector.group_parts(item)
                for part in item["attached"]:
                    self.collector.details(part)
                    part["owned"] = (self.collector.owner(part) if rename
                                     else None)
        return items

    def _set_checked(self, rows, value):
        for row in rows:
            row["Checked"] = value
        self.fix = False
        self.schedule()

    # ----- refresh ------------------------------------------------------------

    def schedule(self):
        """Refresh the preview shortly (typing doesn't rebuild per key)."""
        if self.loading:
            return
        self.timer.Stop()
        self.timer.Start()

    def on_timer(self, sender, args):
        if self.editing:
            return      # try again next tick; a rebuild would end the edit
        self.timer.Stop()
        self.refresh()

    def refresh(self):
        try:
            self._refresh()
        except Exception:
            self.logger.error(traceback.format_exc())
            self.SummaryText.Text = (u"Something went wrong building the "
                                     u"preview; see the pyRevit log.")
            self.RunButton.IsEnabled = False

    def _refresh(self):
        self._read_controls()
        s = self.settings
        items = self._prepare(self._ticked())
        self.items = items
        kinds = set(i["kind"] for i in items)
        duplicate = s["mode"] == "duplicate"
        has_views = bool(kinds & VIEW_KINDS)
        has_sheets = "sheet" in kinds
        groups = [i for i in items if i["kind"] in plan.GROUP_KINDS]
        models = [i for i in groups if i["kind"] == "model_group"]

        self._show(self.CopiesPanel, duplicate)
        self._show(self.OptionsSection, duplicate)
        self._show(self.OptionsHint, not items)
        self._show(self.ViewOptions, has_views)
        self._show(self.SheetOptions, has_sheets)
        views_copied = s["sheet_views"] != "none"
        self.SheetEmpty.IsEnabled = not views_copied
        if views_copied and self.SheetEmpty.IsChecked:
            self.SheetDetail.IsChecked = True
        self._show(self.GroupOptions, bool(groups))
        self._show(self.GroupNested, bool(models))
        can_swap = any(i.get("swap") for i in groups)
        self.GroupSwap.IsEnabled = can_swap
        self.GroupSwap.ToolTip = (
            u"Switch the groups you selected in the model before opening "
            u"Rename&Dup to the new type (the first copy, if you make "
            u"several)." if can_swap else
            u"Select placed groups in the model before opening Rename&Dup "
            u"to swap them to the new type.")
        self._show(self.OverridePanel, duplicate and has_views)
        parts = any(i.get("attached") for i in models) or (
            duplicate and s["group_nested"]
            and any(i.get("nested") for i in models))
        self._update_tabs(has_views or not items, has_sheets,
                          has_sheets and duplicate and views_copied,
                          bool(groups), parts)

        self._show(self.CounterPadPanel, s["counter"]["style"] == "number")
        self._show(self.CounterListPanel, s["counter"]["style"] == "list")
        self._show(self.NewGroupButton, bool(items))

        rows = plan.build(items, s, self.collector.existing(),
                          self.overrides, fix=self.fix, groups=self.groups,
                          assign=self.assign, manual=self.manual)
        self.rows = rows
        self._update_groups(rows)
        self._fill_preview(rows, items)
        self._update_summary(rows, duplicate)
        self.ItemsCount.Text = u"{0} ticked of {1}".format(
            len(items), len(self.collector.items))

    def _show(self, element, visible):
        element.Visibility = (Visibility.Visible if visible
                              else Visibility.Collapsed)

    def _update_tabs(self, views, sheets, placed, groups, parts):
        shown = {"views": views, "sheet_number": sheets,
                 "sheet_name": sheets, "sheet_views": placed,
                 "groups": groups, "group_parts": parts}
        for key, name in TABS:
            self._show(getattr(self, name), shown[key])
        if not shown[self.active_rules]:
            for key, name in TABS:
                if shown[key]:
                    getattr(self, name).IsChecked = True   # -> on_tab
                    break
        on_number = self.active_rules == "sheet_number"
        on_same = self.active_rules in SAME
        self._show(self.NumberModePanel, on_number)
        self._show(self.PlacedSamePanel, on_same)
        if on_same:
            self.PlacedSame.Content = SAME[self.active_rules][1]
        same = self._same()
        self.RuleFields.IsEnabled = not same
        if same:
            follow = (plan.group_sheet_view_rules
                      if self.active_rules == "sheet_views"
                      else plan.group_part_rules)
            self._write_rules(follow(self._group()))

    def _fill_preview(self, rows, items):
        labels = {}
        for item in items:
            labels[item["id"]] = item["type_label"]
            for key in ("placed", "attached", "nested"):
                for child in item.get(key) or ():
                    labels[child["id"]] = child["type_label"]
        selected = set(r["Key"] for r in self.PreviewGrid.SelectedItems)
        was = self.loading
        self.loading = True     # selection changes below aren't the user's
        table = self.preview_table
        table.BeginLoadData()
        table.Rows.Clear()
        for row in rows:
            kind = labels.get(row["id"], u"")
            if row["parent"]:
                kind = u"↳ " + kind
            table.Rows.Add(row["key"], kind, row["old"], row["new"],
                           self._group_label(row), row["option"],
                           row["status"],
                           STATUS_TEXT.get(row["status"], row["status"]),
                           row["message"])
        table.EndLoadData()
        if selected:
            for view_row in table.DefaultView:
                if view_row["Key"] in selected:
                    self.PreviewGrid.SelectedItems.Add(view_row)
        self.loading = was
        self._show(self.PreviewEmpty, not rows)
        self._update_note()

    def _update_note(self):
        """Under the preview: why the selected row is flagged, so the
        reason never needs a hover (UX standards §2), else how to type
        a name."""
        message = u""
        keys = self._selected_keys() if self.rows else []
        if len(keys) == 1:
            row = self._row(keys[0])
            if row is not None:
                message = row["message"] or u""
        self.PreviewNote.Text = hints.preview_note(message)

    def _update_summary(self, rows, duplicate):
        counts = plan.summary(rows)
        top_ok = len([r for r in rows
                      if r["status"] == "ok" and not r["parent"]])
        parts = []
        if counts["ok"]:
            parts.append(u"{0} to {1}".format(
                top_ok, u"create" if duplicate else u"rename"))
            children = [r for r in rows if r["status"] == "ok"
                        and r["parent"]]
            placed = len([r for r in children if r["kind"] in VIEW_KINDS])
            if placed:
                parts.append(_plural(placed, u"placed view") + u" renamed")
            with_groups = len(children) - placed
            if with_groups:
                parts.append(u"{0} with their groups".format(
                    _plural(with_groups, u"attached or nested group",
                            u"attached or nested groups")))
        for status, word in (("conflict", u"name clash"),
                             ("invalid", u"invalid name"),
                             ("skipped", u"skipped"),
                             ("owned", u"owned by others"),
                             ("unchanged", u"unchanged")):
            if counts[status]:
                if status in ("conflict", "invalid"):
                    parts.append(_plural(counts[status], word,
                                         word + (u"es" if status ==
                                                 "conflict" else u"s")))
                else:
                    parts.append(u"{0} {1}".format(counts[status], word))
        if not rows:
            parts = [u"Nothing ticked"]
        elif counts["conflict"] or counts["invalid"]:
            parts.append(u"fix these to run (click a row to see why)")
        self.SummaryText.Text = u"  ·  ".join(parts)
        self._show(self.FixButton, counts["conflict"] > 0)
        verb = u"Duplicate" if duplicate else u"Rename"
        self.RunButton.Content = (u"{0} ({1})".format(verb, top_ok)
                                  if top_ok else verb)
        self.RunButton.IsEnabled = counts["runnable"]

    # ----- events -------------------------------------------------------------

    def _step_copies(self, delta):
        # Setting Text fires TextChanged, which refreshes the preview.
        self.CopiesBox.Text = u"{0}".format(
            plan.step_copies(self.CopiesBox.Text, delta))
        self.CopiesBox.CaretIndex = len(self.CopiesBox.Text)

    def on_copies_up(self, sender, args):
        self._step_copies(1)

    def on_copies_down(self, sender, args):
        self._step_copies(-1)

    def on_copies_key(self, sender, args):
        if args.Key == Key.Up:
            self._step_copies(1)
            args.Handled = True
        elif args.Key == Key.Down:
            self._step_copies(-1)
            args.Handled = True

    def on_changed(self, sender, args):
        if not self.loading:
            self.fix = False
            self.schedule()

    def on_rule_changed(self, sender, args):
        self.on_changed(sender, args)

    def on_tab(self, sender, args):
        if self.loading and sender is not self.TabViews:
            return
        new = dict((name, key) for key, name in TABS)[sender.Name]
        if new == self.active_rules:
            return
        if not self.loading:
            self._store_fields()
        self.active_rules = new
        was = self.loading
        self.loading = True
        self.PlacedSame.IsChecked = self._same()
        self.loading = was
        self._write_rules(self._group()["rules"][new])
        self.schedule()

    def on_box_focus(self, sender, args):
        self.last_box = sender

    def on_token(self, sender, args):
        token = _tag(self.TokenPicker)
        self._show(self.TokenHint, token is None)
        if token is None or self.loading:
            return
        box = self.last_box
        if box is self.PatternBox and not self.FullRename.IsChecked:
            self.FullRename.IsChecked = True
        caret = box.CaretIndex
        box.Text = box.Text[:caret] + token + box.Text[caret:]
        # {param:} -> put the cursor before the closing brace
        box.CaretIndex = caret + len(token) - (1 if token.endswith(
            u":}") else 0)

        def reset():
            self.TokenPicker.SelectedIndex = -1
            box.Focus()
        self.Dispatcher.BeginInvoke(DispatcherPriority.Background,
                                    Action(reset))

    def on_advanced(self, sender, args):
        hidden = self.AdvancedPanel.Visibility != Visibility.Visible
        self._show(self.AdvancedPanel, hidden)
        self.AdvancedButton.Content = (u"Advanced ▾" if hidden
                                       else u"Advanced ▸")

    def on_filter(self, sender, args):
        if not self.loading:
            self._apply_filter()

    def on_item_click(self, sender, args):
        self.fix = False
        self.schedule()

    def on_items_key(self, sender, args):
        if args.Key != Key.Space:
            return
        rows = [r.Row for r in self.ItemsGrid.SelectedItems]
        if not rows:
            return
        value = not all(r["Checked"] for r in rows)
        self._set_checked(rows, value)
        args.Handled = True

    def on_tick_all(self, sender, args):
        self._set_checked([r.Row for r in list(self.items_table.DefaultView)],
                          True)

    def on_untick_all(self, sender, args):
        self._set_checked([r.Row for r in list(self.items_table.DefaultView)],
                          False)

    def on_override(self, sender, args):
        option = _tag(self.OverrideBox)
        if option is None or self.loading:
            return
        by_key = dict((r["key"], r) for r in self.rows)
        for view_row in self.PreviewGrid.SelectedItems:
            row = by_key.get(view_row["Key"])
            if row is None or row["parent"] or row["kind"] not in VIEW_KINDS:
                continue
            if option:
                self.overrides[row["key"]] = option
            else:
                self.overrides.pop(row["key"], None)

        def reset():
            was = self.loading
            self.loading = True
            self.OverrideBox.SelectedIndex = -1
            self.loading = was
        self.Dispatcher.BeginInvoke(DispatcherPriority.Background,
                                    Action(reset))
        self.schedule()

    def _selected_keys(self):
        return [r["Key"] for r in self.PreviewGrid.SelectedItems]

    def _row(self, key):
        for row in self.rows:
            if row["key"] == key:
                return row
        return None

    def on_new_group(self, sender, args):
        keys = self._selected_keys()
        if not keys:
            self.SummaryText.Text = (u"Select rows in the preview first "
                                     u"(Ctrl or Shift for several).")
            return
        self._store_fields()
        current = self._group()
        self.groups.append({
            "name": u"Group {0}".format(len(self.groups) + 2),
            "rules": copy.deepcopy(current["rules"]),
            "sheet_views_same": current["sheet_views_same"],
            "group_parts_same": current.get("group_parts_same", True),
        })
        index = len(self.groups)
        for key in keys:
            self.assign[key] = index
        self.fix = False
        self._switch_group(index, store=False)
        self.refresh()
        self.GroupName.Focus()
        self.GroupName.SelectAll()

    def on_delete_group(self, sender, args):
        index = self.active_group
        if index == 0:
            return
        del self.groups[index - 1]
        assign = {}
        for key, value in self.assign.items():
            if value < index:
                assign[key] = value
            elif value > index:
                assign[key] = value - 1
        self.assign = assign
        self.fix = False
        self._switch_group(0, store=False)
        self.refresh()

    def on_group_pick(self, sender, args):
        index = self.GroupList.SelectedIndex
        if self.loading or index < 0 or index == self.active_group:
            return
        self._switch_group(index)
        self.schedule()

    def on_group_name(self, sender, args):
        if self.loading or self.active_group == 0:
            return
        self.groups[self.active_group - 1]["name"] = (
            self.GroupName.Text.strip() or u"Group {0}".format(
                self.active_group + 1))
        self.schedule()

    def on_preview_select(self, sender, args):
        """Clicking one preview row shows its group's rules."""
        if self.loading or self.editing:
            return
        self._update_note()
        keys = self._selected_keys()
        if len(keys) != 1 or not self.groups:
            return
        row = self._row(keys[0])
        if row is not None and row["rule_group"] != self.active_group:
            self._switch_group(row["rule_group"])
            self.schedule()

    def on_begin_edit(self, sender, args):
        row = self._row(args.Row.Item["Key"])
        if row is None or row["kind"] == "sheet" \
                or row["status"] in ("skipped", "owned"):
            args.Cancel = True
            if row is not None and row["kind"] == "sheet":
                self.SummaryText.Text = (u"Sheet numbers and names come from "
                                         u"the rules. To give some sheets "
                                         u"their own, put them in a group.")
            return
        self.editing = True
        self._update_hint()

    def on_end_edit(self, sender, args):
        self.editing = False
        self._update_hint()
        if args.EditAction != DataGridEditAction.Commit:
            return
        key = args.Row.Item["Key"]
        row = self._row(key)
        text = (args.EditingElement.Text or u"").strip()
        if row is None:
            return
        if not text or text == row["rule_name"]:
            self.manual.pop(key, None)
        else:
            self.manual[key] = text
        self.fix = False
        self.schedule()

    def on_fix(self, sender, args):
        self.fix = True
        self.refresh()

    def on_run(self, sender, args):
        self.timer.Stop()
        self.refresh()      # make sure the plan matches the controls
        if not plan.summary(self.rows)["runnable"]:
            return
        self.confirmed = True
        self.Close()

    def on_cancel(self, sender, args):
        self.Close()

    def on_closing(self, sender, args):
        window_place.remember(self, self.cfg, "window")    # app.py saves

    # ----- keyboard hint ------------------------------------------------------

    def _update_hint(self):
        if self.editing:
            context = "editing"
        elif self.ItemsGrid.IsKeyboardFocusWithin:
            context = "items"
        elif self.PreviewGrid.IsKeyboardFocusWithin:
            context = "preview"
        elif self.CopiesBox.IsKeyboardFocusWithin:
            context = "copies"
        else:
            context = None
        self.HintText.Text = hints.hint(context)

    def on_focus(self, sender, args):
        # Runs before focus moves: update once the new element has it.
        self.Dispatcher.BeginInvoke(DispatcherPriority.Background,
                                    Action(self._update_hint))
