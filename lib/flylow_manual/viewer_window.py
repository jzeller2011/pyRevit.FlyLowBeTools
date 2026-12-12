# -*- coding: utf-8 -*-
"""The Standards Manual window. IronPython only (WPF via pyRevit).

Modeless: it stays open beside Revit while you work. It never touches the
Revit API (it only reads files), so no ExternalEvent is needed.

Left: Contents tree, swapped for a results list while a search is typed.
Right: the selected section and everything under it, with search terms
highlighted and pictures drawn where they sit in the text (click one to
open it full size).

UNTESTED in Revit. Points to try with Jim are marked UX:.
"""
import os

import clr

for _name in ("PresentationCore", "PresentationFramework", "WindowsBase",
              "System.Xaml"):
    clr.AddReference(_name)     # WPF isn't loaded until a window opens

from System import TimeSpan, Uri, UriKind  # noqa: E402
from System.Windows import FontStyles, FontWeights, GridLength, \
    HorizontalAlignment, \
    Thickness, TextTrimming, TextWrapping, Visibility, Clipboard
from System.Windows.Controls import ListBoxItem, StackPanel, TextBlock, \
    TreeViewItem, ComboBoxItem, Image
from System.Windows.Documents import BlockUIContainer, FlowDocument, \
    Paragraph, Run, Table, TableCell, TableColumn, TableRow, TableRowGroup
from System.Windows.Input import Cursors, Key, ModifierKeys, Keyboard
from System.Windows.Interop import WindowInteropHelper
from System.Windows.Media import Stretch
from System.Windows.Media.Imaging import BitmapCacheOption, BitmapImage
from System.Windows.Threading import DispatcherTimer

from pyrevit import forms

from flylow_manual import TOOL_NAME, APP_NAME, __version__, model, \
    images as IMG, search as S, textfmt

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "viewer_window.xaml")
MAX_RENDER = 400          # sections drawn at once on the right (UX: tune)
MAX_IMAGE_PX = 900        # widest a picture is drawn (UX: tune)
INDENT_PX = 18            # one indent step (UX: tune)
LINE_GAP = 3              # space under each line, px
INFO_LABEL_PX = 120       # label column of the info card


def lead_width(lead):
    """Column width for a lead: "A." and "1." narrow, "A100" wider."""
    n = len(lead)
    return 28.0 if n <= 3 else min(30.0 + n * 8.0, 130.0)
HEADING_SIZES = {0: 20, 1: 17, 2: 15, 3: 13.5}


class ViewerWindow(forms.WPFWindow):

    def __init__(self, uiapp, index, folder, on_settings, on_refresh,
                 status=u"", show_images=True):
        forms.WPFWindow.__init__(self, XAML)
        try:                                   # same look as Tab Layouts
            from flylow_ui import theme
            theme.load_styles(self)
            theme.apply(self, theme.revit_theme())
        except Exception:
            pass
        try:
            WindowInteropHelper(self).Owner = uiapp.MainWindowHandle
        except Exception:
            pass
        self.Title = u"{0}  ({1} v{2})".format(TOOL_NAME, APP_NAME,
                                               __version__)
        self.on_settings_cb = on_settings
        self.on_refresh_cb = on_refresh
        self.show_images = show_images
        self.closed = False
        self.terms = []
        self.current = None          # (doc_no, node)
        self.index = {"docs": []}
        self._quiet = False          # set while code refills the filter
        self.on_stop_cb = None       # set by app.py while reading

        self._timer = DispatcherTimer()
        self._timer.Interval = TimeSpan.FromMilliseconds(250)
        self._timer.Tick += self.on_search_tick

        self.SearchBox.TextChanged += self.on_search_changed
        self.SearchBox.KeyDown += self.on_search_key
        self.DocFilter.SelectionChanged += self.on_filter
        self.OutlineTree.SelectedItemChanged += self.on_tree_select
        self.ResultList.SelectionChanged += self.on_result_select
        self.OpenButton.Click += self.on_open
        self.CopyButton.Click += self.on_copy
        self.RefreshButton.Click += self.on_refresh
        self.SettingsButton.Click += self.on_settings
        self.StopButton.Click += self.on_stop
        self.PreviewKeyDown += self.on_window_key
        self.Closed += self.on_closed

        self.set_index(index, folder, status)

    # ----- data ---------------------------------------------------------

    def set_index(self, index, folder, status=u"", show_images=None):
        """Show a (new) index. Called again while the manual is read in
        the background, so it keeps the document filter and the section
        being read when they still exist."""
        if show_images is not None:
            self.show_images = show_images
        old_filter = self._filter_file()
        old_current = self._current_key()
        self.index = index or {"docs": []}
        self.folder = folder
        self.rows = S.entries(self.index)
        self._quiet = True
        try:
            self.DocFilter.Items.Clear()
            self.DocFilter.Items.Add(self._combo(u"All documents", None))
            pick = 0
            for n, doc in enumerate(self.index["docs"]):
                self.DocFilter.Items.Add(self._combo(doc["tree"]["t"], n))
                if doc["file"] == old_filter:
                    pick = n + 1
            self.DocFilter.SelectedIndex = pick
        finally:
            self._quiet = False
        self.current = self._find(old_current)
        self.set_status(status)
        self._fill_tree()
        self._run_search()
        if self.current is None:
            self.Reader.Document = FlowDocument()
            self.Breadcrumb.Text = u""

    def set_status(self, status=None):
        self.StatusText.Text = status or self._status()

    def set_busy(self, busy):
        """While the manual is being read: Stop shows, Refresh doesn't."""
        self.StopButton.Visibility = Visibility.Visible if busy \
            else Visibility.Collapsed
        self.RefreshButton.IsEnabled = not busy

    def _filter_file(self):
        n = self._doc_filter()
        docs = self.index["docs"]
        return docs[n]["file"] if n is not None and n < len(docs) else None

    def _current_key(self):
        """(file, titles from the root) of the section being shown."""
        if not self.current:
            return None
        doc = self.index["docs"][self.current[0]]
        for path, node in model.walk(doc["tree"]):
            if node is self.current[1]:
                return doc["file"], path
        return None

    def _find(self, key):
        if not key:
            return None
        for n, doc in enumerate(self.index["docs"]):
            if doc["file"] != key[0]:
                continue
            for path, node in model.walk(doc["tree"]):
                if path == key[1]:
                    return (n, node)
        return None

    def _status(self):
        docs = self.index["docs"]
        heads = sum(model.count(d["tree"]) - 1 for d in docs)
        return u"{0} documents, {1} headings  ·  {2}".format(
            len(docs), heads, self.folder or u"no folder chosen")

    def _doc_filter(self):
        item = self.DocFilter.SelectedItem
        return item.Tag if item is not None else None

    @staticmethod
    def _combo(text, tag):
        item = ComboBoxItem()
        item.Content = text
        item.Tag = tag
        return item

    # ----- contents tree ------------------------------------------------

    def _fill_tree(self):
        self.OutlineTree.Items.Clear()
        only = self._doc_filter()
        for n, doc in enumerate(self.index["docs"]):
            if only is not None and n != only:
                continue
            item = self._tree_item(n, doc["tree"])
            item.IsExpanded = only is not None
            self.OutlineTree.Items.Add(item)

    def _tree_item(self, doc_no, node):
        item = TreeViewItem()
        item.Header = node["t"]
        item.Tag = (doc_no, node)
        item.ToolTip = node["t"]
        if node["l"] == 0:
            item.FontWeight = FontWeights.SemiBold
        # UX: building every node up front is simplest; switch to lazy
        # children (on Expanded) if a big manual opens slowly.
        for child in node.get("c", []):
            item.Items.Add(self._tree_item(doc_no, child))
        return item

    def on_tree_select(self, sender, args):
        item = self.OutlineTree.SelectedItem
        if item is not None:
            self.show_section(item.Tag[0], item.Tag[1])

    # ----- search -------------------------------------------------------

    def on_search_changed(self, sender, args):
        self.SearchHint.Visibility = Visibility.Collapsed \
            if self.SearchBox.Text else Visibility.Visible
        self._timer.Stop()
        self._timer.Start()          # debounce typing

    def on_search_tick(self, sender, args):
        self._timer.Stop()
        self._run_search()

    def on_search_key(self, sender, args):
        if args.Key == Key.Escape and self.SearchBox.Text:
            self.SearchBox.Text = u""
            args.Handled = True
        elif args.Key == Key.Down and self.ResultList.Items.Count:
            self.ResultList.SelectedIndex = 0
            self.ResultList.Focus()
            args.Handled = True

    def on_window_key(self, sender, args):
        if args.Key == Key.F and \
                Keyboard.Modifiers == ModifierKeys.Control:
            self.SearchBox.Focus()
            self.SearchBox.SelectAll()
            args.Handled = True

    def on_filter(self, sender, args):
        if self._quiet:
            return
        self._fill_tree()
        self._run_search()

    def _run_search(self):
        query = self.SearchBox.Text or u""
        self.terms = S.terms(query)
        searching = bool(self.terms)
        self.OutlineTree.Visibility = Visibility.Collapsed if searching \
            else Visibility.Visible
        self.ResultList.Visibility = Visibility.Visible if searching \
            else Visibility.Collapsed
        if not searching:
            self.LeftHeading.Text = u"Contents"
            if self.current:
                self.show_section(*self.current)
            return
        only = self._doc_filter()
        rows = self.rows if only is None else \
            [r for r in self.rows if r[0] == only]
        hits = S.search(rows, query)
        self.LeftHeading.Text = u"{0} result{1}".format(
            len(hits) if len(hits) < 200 else u"200+",
            u"" if len(hits) == 1 else u"s")
        self.ResultList.Items.Clear()
        if not hits:                 # UX §5: never a blank list
            empty = ListBoxItem()
            empty.IsEnabled = False
            empty.Content = (u"No sections match. Try fewer words, or pick "
                             u"All documents above." if only is not None
                             else u"No sections match. Try fewer or shorter "
                             u"words.") if self.rows else \
                u"The manual hasn't been read yet. Refresh reads it."
            self.ResultList.Items.Add(empty)
        for score, doc_no, path, node, snip in hits:
            self.ResultList.Items.Add(self._result_item(doc_no, path, node,
                                                        snip))

    def _result_item(self, doc_no, path, node, snip):
        panel = StackPanel()
        title = TextBlock()
        title.Text = node["t"]
        title.FontWeight = FontWeights.SemiBold
        title.TextWrapping = TextWrapping.Wrap
        where = TextBlock()
        where.Text = u" › ".join(path[:-1])
        where.Opacity = 0.7
        where.TextTrimming = TextTrimming.CharacterEllipsis
        body = TextBlock()
        body.Text = snip
        body.TextWrapping = TextWrapping.Wrap
        body.Margin = Thickness(0, 2, 0, 6)
        for tb in (title, where, body):
            panel.Children.Add(tb)
        item = ListBoxItem()
        item.Content = panel
        item.Tag = (doc_no, node)
        return item

    def on_result_select(self, sender, args):
        item = self.ResultList.SelectedItem
        if item is not None and isinstance(getattr(item, "Tag", None),
                                           tuple):
            self.show_section(item.Tag[0], item.Tag[1])

    # ----- reader -------------------------------------------------------

    def show_section(self, doc_no, node):
        """Draw node and everything under it on the right."""
        self.current = (doc_no, node)
        doc = self.index["docs"][doc_no]
        self.Breadcrumb.Text = self._crumb(doc, node)
        fd = FlowDocument()
        fd.PagePadding = Thickness(8)
        fd.FontFamily = self.FontFamily
        fd.FontSize = 13
        drawn = 0
        self._lead_px = lead_width(u"0000")
        for _, sub in model.walk(node):
            if drawn >= MAX_RENDER:
                fd.Blocks.Add(self._para(
                    u"… more below. Pick a lower heading to read on.",
                    italic=True))
                break
            fd.Blocks.Add(self._heading(sub))
            if sub.get("m"):
                fd.Blocks.Add(self._info_card(sub["m"]))
            for line in (sub.get("x") or u"").split(u"\n"):
                pic = IMG.parse(line)
                if pic:
                    if self.show_images:
                        block = self._picture(doc, *pic)
                        if block is not None:
                            fd.Blocks.Add(block)
                else:
                    fd.Blocks.Add(self._line(line))
            drawn += 1
        self.Reader.Document = fd
        self.OpenButton.IsEnabled = bool(self.folder)

    def _crumb(self, doc, node):
        for path, n in model.walk(doc["tree"]):
            if n is node:
                return u" › ".join(path)
        return doc["tree"]["t"]

    def _heading(self, node):
        p = self._para(node["t"])
        p.FontSize = HEADING_SIZES.get(node["l"], 13)
        p.FontWeight = FontWeights.SemiBold
        p.Margin = Thickness(0, 12 if node["l"] else 0, 0, 4)
        if node.get("p"):
            p.ToolTip = u"Page {0}".format(node["p"])
        return p

    # ----- layout of one stored line (see textfmt.py) -------------------

    def _line(self, line):
        """A gap, an indented paragraph, or a lead + text pair lined up
        in two columns ("A100 | Building Plans", "1. | The floor...")."""
        if not line.strip(textfmt.INDENT + u" \t"):
            gap = Paragraph()
            gap.Margin = Thickness(0)
            gap.FontSize = 6           # UX: gap size
            return gap
        indent, lead, rest = textfmt.split(line)
        left = indent * INDENT_PX
        if lead is None:
            p = self._para(rest.replace(u"\t", u"    "))
            p.Margin = Thickness(left, 0, 0, LINE_GAP)
            return p
        table = Table()
        table.CellSpacing = 0
        table.Margin = Thickness(left, 0, 0, LINE_GAP)
        col = TableColumn()
        if lead:
            self._lead_px = lead_width(lead)
        col.Width = GridLength(self._lead_px)   # u"": the line above's
        table.Columns.Add(col)
        table.Columns.Add(TableColumn())
        group = TableRowGroup()
        row = TableRow()
        for text in (lead, rest.replace(u"\t", u"    ")):
            para = self._para(text)
            para.Margin = Thickness(0)
            row.Cells.Add(TableCell(para))
        group.Rows.Add(row)
        table.RowGroups.Add(group)
        return table

    def _info_card(self, meta):
        """The document's header block (procedure for, approved by,
        date...) as a shaded two-column card."""
        table = Table()
        table.CellSpacing = 0
        table.Background = self.TryFindResource("Header")
        table.BorderBrush = self.TryFindResource("Border")
        table.BorderThickness = Thickness(1)
        table.Margin = Thickness(0, 2, 0, 12)
        table.Padding = Thickness(8, 6, 8, 4)
        col = TableColumn()
        col.Width = GridLength(INFO_LABEL_PX)
        table.Columns.Add(col)
        table.Columns.Add(TableColumn())
        group = TableRowGroup()
        for label, value in meta:
            row = TableRow()
            key = self._para(label)
            key.Foreground = self.TryFindResource("FgMuted")
            key.FontWeight = FontWeights.SemiBold
            key.Margin = Thickness(0, 0, 8, 3)
            val = self._para(value)
            val.Margin = Thickness(0, 0, 0, 3)
            row.Cells.Add(TableCell(key))
            row.Cells.Add(TableCell(val))
            group.Rows.Add(row)
        table.RowGroups.Add(group)
        return table

    def _para(self, text, italic=False):
        p = Paragraph()
        p.Margin = Thickness(0, 0, 0, 6)
        last = 0
        for a, b in S.spans(text, self.terms):
            if a > last:
                p.Inlines.Add(Run(text[last:a]))
            hit = Run(text[a:b])
            # palette "Selection" brush (no hard-coded colours, ui-standards)
            hit.Background = self.TryFindResource("Selection")
            hit.FontWeight = FontWeights.SemiBold
            p.Inlines.Add(hit)
            last = b
        if last < len(text):
            p.Inlines.Add(Run(text[last:]))
        if italic:
            p.FontStyle = FontStyles.Italic
            p.Opacity = 0.7
        return p

    # ----- pictures -----------------------------------------------------

    def _picture(self, doc, rel, width):
        """A block showing one picture, or a one-line note if it can't be
        shown. Pictures load into memory (OnLoad) so the files aren't
        locked while the window is open."""
        root = doc.get("images")
        path = os.path.join(root, *rel.split(u"/")) if root else None
        if not path or not os.path.isfile(path):
            return self._para(u"[picture missing: {0}]".format(rel),
                              italic=True)
        try:
            show = metafile_png(path)
            bmp = BitmapImage()
            bmp.BeginInit()
            bmp.CacheOption = BitmapCacheOption.OnLoad
            bmp.UriSource = Uri(show, UriKind.Absolute)
            w = min(width or MAX_IMAGE_PX, MAX_IMAGE_PX)
            if width:              # Word's display size; else natural size
                bmp.DecodePixelWidth = int(w)
            bmp.EndInit()
            img = Image()
            img.Source = bmp
            img.Stretch = Stretch.Uniform
            img.MaxWidth = w
            img.HorizontalAlignment = HorizontalAlignment.Left
            img.Cursor = Cursors.Hand
            img.ToolTip = u"Click to open full size"
            img.Tag = show
            img.MouseLeftButtonUp += self.on_picture_click
            block = BlockUIContainer(img)
            block.Margin = Thickness(0, 4, 0, 10)
            return block
        except Exception as exc:
            return self._para(u"[picture can't be shown: {0}]".format(exc),
                              italic=True)

    def on_picture_click(self, sender, args):
        try:
            os.startfile(sender.Tag)
        except Exception:
            pass

    # ----- buttons ------------------------------------------------------

    def on_copy(self, sender, args):
        if not self.current:
            return
        lines = []
        for _, sub in model.walk(self.current[1]):
            lines.append(sub["t"])
            for label, value in sub.get("m") or []:
                lines.append(u"{0}: {1}".format(label, value))
            text = textfmt.for_copy(sub.get("x"))
            if text:
                lines.append(text)
            lines.append(u"")
        Clipboard.SetText(u"\n".join(lines).strip())

    def on_open(self, sender, args):
        """GUESS: opens the file in its default app. Jumping to the page
        (PDF) or heading (Word) needs app-specific command lines; next
        step if the button gets used."""
        if not self.current or not self.folder:
            return
        rel = self.index["docs"][self.current[0]]["file"]
        path = os.path.join(self.folder, rel)
        try:
            os.startfile(path)
        except Exception as exc:
            forms.alert(u"Couldn't open {0}.".format(path),
                        expanded=u"{0}".format(exc), warn_icon=True)

    def on_refresh(self, sender, args):
        self.on_refresh_cb(self)

    def on_settings(self, sender, args):
        self.on_settings_cb(self)

    def on_stop(self, sender, args):
        if self.on_stop_cb:
            self.on_stop_cb()
        self.StatusText.Text = u"Stopping after this file..."

    def on_closed(self, sender, args):
        self.closed = True


def metafile_png(path):
    """EMF/WMF pictures as a PNG beside them (made once), since WPF can't
    draw metafiles. Other formats come back unchanged. UNTESTED: uses
    System.Drawing (GDI+), which Revit loads."""
    if os.path.splitext(path)[1].lower() not in IMG.METAFILE:
        return path
    png = path + u".png"
    if os.path.isfile(png) and os.path.getmtime(png) >= os.path.getmtime(path):
        return png
    import clr
    clr.AddReference("System.Drawing")
    from System.Drawing import Bitmap, Color, Graphics
    from System.Drawing.Imaging import ImageFormat, Metafile
    mf = Metafile(path)
    try:
        # draw at 2x the metafile's own size so line work stays crisp
        w = max(1, int(mf.Width * 96.0 / mf.HorizontalResolution * 2))
        h = max(1, int(mf.Height * 96.0 / mf.VerticalResolution * 2))
        bmp = Bitmap(w, h)
        try:
            g = Graphics.FromImage(bmp)
            g.Clear(Color.White)
            g.DrawImage(mf, 0, 0, w, h)
            g.Dispose()
            bmp.Save(png, ImageFormat.Png)
        finally:
            bmp.Dispose()
    finally:
        mf.Dispose()
    return png
