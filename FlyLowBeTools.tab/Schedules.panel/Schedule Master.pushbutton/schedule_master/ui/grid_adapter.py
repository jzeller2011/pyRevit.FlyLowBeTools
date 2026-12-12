# -*- coding: utf-8 -*-
"""TableModel <-> WPF DataGrid. IronPython only.

The grid binds to a .NET DataTable: column "_r" holds the model's display
row index (one element, or a group when not itemized), "_n" the group size
shown in the row header, "c{i}" the display text of model column i and
"s{i}" its cell state, which per-column cell styles turn into tints (and a
strikethrough for rows marked for deletion). A DataTable is used (rather than
the spike's faster list rows) because it raises change notifications and
supports in-place editing, sorting and filtering without extra plumbing.
This is the only module a future web grid would replace.
"""
import clr
from System import Int32, Object, String, Array
from System.Data import DataTable
from System.Windows import FrameworkElement, Setter, Style, Thickness, Trigger
from System.Windows import (
    DataTrigger, DynamicResourceExtension, EventSetter, FontStyles,
    FontWeights, TextDecorations, Visibility,
)
from System.Windows.Documents import Run, TextElement
from System.Windows.Controls import (
    ComboBox, Control, DataGridCell, DataGridLength, DataGridTemplateColumn,
    DataGridTextColumn, TextBlock, ToolTipEventHandler,
)
from System.Windows.Data import Binding, BindingMode, UpdateSourceTrigger
from System.Windows.Markup import XamlReader
from System.Windows.Media import VisualTreeHelper

from schedule_master import config, qa
from schedule_master import table_model as TM

_NS = (u'xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" '
       u'xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"')

# Display: the cell text, struck through on rows marked for deletion (as
# the text columns' ElementStyle does).
_TEXT_TEMPLATE = u"""<DataTemplate {ns}>
  <TextBlock Text="{{Binding {c}, Mode=OneWay}}" Margin="2,0,2,0">
    <TextBlock.Style><Style TargetType="TextBlock"><Style.Triggers>
      <DataTrigger Binding="{{Binding {s}}}" Value="deleted">
        <Setter Property="TextDecorations" Value="Strikethrough"/>
      </DataTrigger>
    </Style.Triggers></Style></TextBlock.Style>
  </TextBlock>
</DataTemplate>"""

# Display for Yes/No: a checkbox read from the cell text (<varies> shows
# the in-between state). The window handles clicks (ButtonBase.Click
# bubbles to the grid) and the model decides; the box never stores a value
# of its own.
_CHECK_TEMPLATE = u"""<DataTemplate {ns}>
  <CheckBox HorizontalAlignment="Center" VerticalAlignment="Center"
            Focusable="False" IsThreeState="True" Tag="yesno">
    <CheckBox.Style><Style TargetType="CheckBox">
      <Setter Property="IsChecked" Value="{{x:Null}}"/>
      <Style.Triggers>
        <DataTrigger Binding="{{Binding {c}}}" Value="Yes">
          <Setter Property="IsChecked" Value="True"/>
        </DataTrigger>
        <DataTrigger Binding="{{Binding {c}}}" Value="No">
          <Setter Property="IsChecked" Value="False"/>
        </DataTrigger>
        <DataTrigger Binding="{{Binding {s}}}" Value="deleted">
          <Setter Property="Opacity" Value="0.4"/>
        </DataTrigger>
      </Style.Triggers>
    </Style></CheckBox.Style>
  </CheckBox>
</DataTemplate>"""

# Editing: a dropdown you can type in. Its items are filled when editing
# starts (window.on_preparing_edit). One-way: the typed value reaches the
# table only through the model, so a refused value never shows.
_COMBO_TEMPLATE = u"""<DataTemplate {ns}>
  <ComboBox IsEditable="True" IsTextSearchEnabled="True"
            StaysOpenOnEdit="True" Tag="cell-editor"
            Text="{{Binding {c}, Mode=OneWay}}"/>
</DataTemplate>"""


def _template(source, c):
    return XamlReader.Parse(source.format(ns=_NS, c=_col_name(c),
                                          s=_state_name(c)))


def find_child(node, kind):
    """First descendant of `node` (itself included) of a .NET type."""
    if node is None:
        return None
    if isinstance(node, kind):
        return node
    try:
        count = VisualTreeHelper.GetChildrenCount(node)
    except Exception:
        return None
    for i in range(count):
        found = find_child(VisualTreeHelper.GetChild(node, i), kind)
        if found is not None:
            return found
    return None


def editor_text(element):
    """Text in a cell's editing element: a TextBox (text columns) or the
    dropdown inside a template column's ContentPresenter."""
    text = getattr(element, "Text", None)
    if text is not None:
        return text
    combo = find_child(element, ComboBox)
    return combo.Text if combo is not None else None


def _col_name(c):
    return "c{0}".format(c)


def _state_name(c):
    return "s{0}".format(c)


def _escape_like(text):
    """Escape text for a DataView LIKE pattern."""
    text = text.replace(u"'", u"''")
    return u"".join(u"[" + ch + u"]" if ch in u"[]*%" else ch for ch in text)


class GridAdapter(object):
    """Owns the DataTable behind the grid and keeps it in step with a model."""

    def __init__(self, grid, tooltip_handler):
        self.grid = grid
        self.tooltip_handler = tooltip_handler
        self.model = None
        self.table = None
        self.datarows = []
        self.template_error = None  # why a dropdown column fell back

    # ----- build -------------------------------------------------------------

    def _cell_style(self, c, locked_column):
        base = self.grid.FindResource("BaseCell")
        style = Style(clr.GetClrType(DataGridCell), base)
        for state, brush_key in config.STATE_BRUSHES.items():
            trigger = DataTrigger()
            trigger.Binding = Binding(_state_name(c))
            trigger.Value = state
            trigger.Setters.Add(Setter(Control.BackgroundProperty,
                                       DynamicResourceExtension(brush_key)))
            # "left" (not in the schedule) stays editable, so it keeps the
            # normal text colour; only the tint marks it.
            if state in ("locked", "deleted"):
                trigger.Setters.Add(Setter(Control.ForegroundProperty,
                                           DynamicResourceExtension("FgLocked")))
            if state == "invalid":
                trigger.Setters.Add(Setter(
                    Control.BorderBrushProperty,
                    DynamicResourceExtension("InvalidBorder")))
            style.Triggers.Add(trigger)
        if locked_column:
            style.Setters.Add(Setter(Control.ForegroundProperty,
                                     DynamicResourceExtension("FgLocked")))
        # Selection wins over state tints so the user can see what's selected.
        selected = Trigger()
        selected.Property = DataGridCell.IsSelectedProperty
        selected.Value = True
        selected.Setters.Add(Setter(Control.BackgroundProperty,
                                    DynamicResourceExtension("Selection")))
        style.Triggers.Add(selected)
        # Tooltips are computed on demand from the model.
        style.Setters.Add(Setter(FrameworkElement.ToolTipProperty, u" "))
        style.Setters.Add(EventSetter(FrameworkElement.ToolTipOpeningEvent,
                                      ToolTipEventHandler(self.tooltip_handler)))
        return style

    def _text_style(self, c):
        """Strike through the text of rows marked for deletion."""
        style = Style(clr.GetClrType(TextBlock))
        trigger = DataTrigger()
        trigger.Binding = Binding(_state_name(c))
        trigger.Value = u"deleted"
        trigger.Setters.Add(Setter(TextBlock.TextDecorationsProperty,
                                   TextDecorations.Strikethrough))
        style.Triggers.Add(trigger)
        return style

    def build(self, model, order=None):
        """Create the DataTable and grid columns for a model. `order`:
        column keys in display order (qa.display_order)."""
        self.model = model
        table = DataTable()
        table.Columns.Add("_r", clr.GetClrType(Int32))
        table.Columns.Add("_n", clr.GetClrType(String))
        for c in range(len(model.columns)):
            table.Columns.Add(_col_name(c), clr.GetClrType(String))
        for c in range(len(model.columns)):
            table.Columns.Add(_state_name(c), clr.GetClrType(String))

        n = len(model.columns)
        self.datarows = []
        table.BeginLoadData()
        grouped = False
        for g in range(model.display_count()):
            size = len(model.members(g))
            grouped = grouped or size > 1
            values = [g, u"{0}".format(size) if size > 1 else u""]
            values.extend(model.cell_text(g, c) for c in range(n))
            values.extend(model.cell_state(g, c) for c in range(n))
            row = table.NewRow()
            row.ItemArray = Array[Object](values)
            table.Rows.Add(row)
            self.datarows.append(row)
        table.EndLoadData()
        table.AcceptChanges()

        grid = self.grid
        grid.ItemsSource = None
        grid.Columns.Clear()
        for c, column in enumerate(model.columns):
            grid_column = self._make_column(model, c)
            grid_column.Header = self._header(column)
            grid_column.Visibility = (Visibility.Visible if column.shown
                                      else Visibility.Collapsed)
            grid_column.SortMemberPath = _col_name(c)
            longest = max([len(column.heading)] + [
                len(model.cell(r, c).text) for r in range(min(200, len(model.rows)))])
            width = longest * config.COLUMN_CHAR_WIDTH + 18
            grid_column.Width = DataGridLength(max(config.COLUMN_MIN_WIDTH,
                                                   min(config.COLUMN_MAX_WIDTH,
                                                       width)))
            grid_column.IsReadOnly = bool(column.lock_reason)
            grid_column.CellStyle = self._cell_style(c, bool(column.lock_reason))
            if isinstance(grid_column, DataGridTextColumn):
                grid_column.ElementStyle = self._text_style(c)
            grid.Columns.Add(grid_column)
        # The row header shows how many elements a grouped row holds.
        grid.RowHeaderWidth = 34 if grouped else 18
        self.table = table
        grid.ItemsSource = table.DefaultView
        self.apply_order(order)

    def apply_order(self, order):
        """Show the columns in the order of `order` (column keys); columns
        not named follow in model order. Model indexes never change, only
        where each column sits on screen."""
        if self.model is None:
            return
        by_index = dict((self.column_index(col), col)
                        for col in self.grid.Columns)
        for position, c in enumerate(qa.display_order(self.model.columns,
                                                      order)):
            column = by_index.get(c)
            if column is not None and column.DisplayIndex != position:
                column.DisplayIndex = position

    def refresh_header(self, c):
        """Redraw model column c's header (after it joins or leaves the
        workspace's columns)."""
        for grid_column in self.grid.Columns:
            if self.column_index(grid_column) == c:
                grid_column.Header = self._header(self.model.columns[c])

    def _make_column(self, model, c):
        """A grid column whose editor matches Revit's schedule: a dropdown
        for list-only and text columns, a checkbox for Yes/No, plain typing
        for numbers and lengths (and for locked columns)."""
        editor = model.editor(c)
        if editor in (TM.EDITOR_LIST, TM.EDITOR_SUGGEST, TM.EDITOR_CHECK):
            try:
                column = DataGridTemplateColumn()
                column.CellTemplate = _template(
                    _CHECK_TEMPLATE if editor == TM.EDITOR_CHECK
                    else _TEXT_TEMPLATE, c)
                column.CellEditingTemplate = _template(_COMBO_TEMPLATE, c)
                return column
            except Exception:
                # Fall back to a plain text column; the window logs why.
                import traceback
                self.template_error = traceback.format_exc()
        column = DataGridTextColumn()
        binding = Binding(_col_name(c))
        binding.Mode = BindingMode.TwoWay
        binding.UpdateSourceTrigger = UpdateSourceTrigger.LostFocus
        column.Binding = binding
        return column

    @staticmethod
    def _header(column):
        """Column header. Columns that aren't in the Revit schedule are in
        italics, with a tooltip saying so. Type parameters carry a small
        bold TYPE badge in the muted text colour (no new hue: every colour
        already means something): editing one changes every instance of
        that type."""
        block = TextBlock()
        block.Inlines.Add(Run(column.heading))
        tips = []
        if column.virtual:
            tips.append(column.lock_reason)
            block.FontStyle = FontStyles.Italic
        elif column.extra:
            tips.append(u"Added in Schedule Master only. It is never added "
                        u"to the Revit schedule.")
            block.FontStyle = FontStyles.Italic
        elif column.hidden_field:
            tips.append(u"A hidden field of the Revit schedule.")
            block.FontStyle = FontStyles.Italic
        if column.is_type and not column.virtual:
            badge = Run(u"  TYPE")
            badge.FontSize = 9
            badge.FontStyle = FontStyles.Normal
            badge.FontWeight = FontWeights.SemiBold
            badge.SetResourceReference(TextElement.ForegroundProperty,
                                       "FgMuted")
            block.Inlines.Add(badge)
            tips.append(u"Type parameter: editing it changes every instance "
                        u"of that type in the model, not just this row.")
        tips = [t for t in tips if t]
        if tips:
            block.ToolTip = u"\n".join(tips)
        return block

    def set_column_shown(self, c, shown):
        """Show or hide model column c (parameter pane tick)."""
        self.model.columns[c].shown = bool(shown)
        for grid_column in self.grid.Columns:
            if self.column_index(grid_column) == c:
                grid_column.Visibility = (Visibility.Visible if shown
                                          else Visibility.Collapsed)

    # ----- sync --------------------------------------------------------------

    def refresh_keys(self, keys):
        """Write model text and state for element keys (r, c) into the
        table, through the display rows that show them."""
        self._refresh_display(self.model.display_keys(keys))

    def _refresh_display(self, keys):
        model = self.model
        for g, c in keys:
            row = self.datarows[g]
            text = model.cell_text(g, c)
            state = model.cell_state(g, c)
            if row[_col_name(c)] != text:
                row[_col_name(c)] = text
            if row[_state_name(c)] != state:
                row[_state_name(c)] = state

    def refresh_all(self):
        n = len(self.model.columns)
        self._refresh_display([(g, c) for g in range(self.model.display_count())
                               for c in range(n)])

    # ----- coordinates -------------------------------------------------------

    @staticmethod
    def column_index(grid_column):
        """Model column index of a grid column."""
        return int(grid_column.SortMemberPath[1:])

    @staticmethod
    def row_index(item):
        """Display row index of a grid item (DataRowView)."""
        return int(item["_r"])

    def visible_rows(self):
        return [int(item["_r"]) for item in self.grid.Items]

    def visible_cols(self):
        columns = sorted(self.grid.Columns, key=lambda col: col.DisplayIndex)
        return [self.column_index(col) for col in columns
                if col.Visibility.ToString() == "Visible"]

    def selection(self):
        """(selected visible cells, vis_rows, vis_cols)."""
        vis_rows = self.visible_rows()
        vis_cols = self.visible_cols()
        row_pos = dict((r, vr) for vr, r in enumerate(vis_rows))
        col_pos = dict((c, vc) for vc, c in enumerate(vis_cols))
        selected = []
        for info in self.grid.SelectedCells:
            if info.Column is None or info.Item is None:
                continue
            try:
                r = self.row_index(info.Item)
            except Exception:
                continue
            c = self.column_index(info.Column)
            if r in row_pos and c in col_pos:
                selected.append((row_pos[r], col_pos[c]))
        if not selected:
            current = self.grid.CurrentCell
            if current.Column is not None and current.Item is not None:
                try:
                    r = self.row_index(current.Item)
                    c = self.column_index(current.Column)
                    if r in row_pos and c in col_pos:
                        selected.append((row_pos[r], col_pos[c]))
                except Exception:
                    pass
        return selected, vis_rows, vis_cols

    # ----- filter ------------------------------------------------------------

    def apply_filter(self, text):
        """Show only rows where any column contains `text`."""
        if self.table is None:
            return
        text = (text or u"").strip()
        if not text:
            self.table.DefaultView.RowFilter = u""
            return
        pattern = _escape_like(text)
        clauses = [u"[{0}] LIKE '%{1}%'".format(_col_name(c), pattern)
                   for c in range(len(self.model.columns))]
        self.table.DefaultView.RowFilter = u" OR ".join(clauses)
