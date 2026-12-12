# -*- coding: utf-8 -*-
"""The MatList panel. IronPython (Revit) only.

Modeless: it stays open beside the model. Anything that reads the model
goes through an ExternalEvent (app.py hands one in as `rescan`); the
panel itself only shows names, copies them and keeps favourites.

Rows are built once per scan and filtered by hiding them, so typing in
the search box stays quick with hundreds of materials. Images are found
and decoded on a background thread and dropped in when ready.
"""
import os
import threading
import time

import clr
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")
clr.AddReference("WindowsBase")

from System import Action, Uri  # noqa: E402
from System.Windows import (  # noqa: E402
    Clipboard, CornerRadius, FontWeights, GridLength, HorizontalAlignment,
    TextTrimming, TextWrapping, Thickness, VerticalAlignment, Visibility,
    WindowState,
)
from System.Windows.Controls import (  # noqa: E402
    Border, ColumnDefinition, Grid, Image, StackPanel, TextBlock, TextBox,
)
from System.Windows.Input import Cursors, Key, Keyboard, ModifierKeys  # noqa: E402
from System.Windows.Media import Brushes, Color, SolidColorBrush, Stretch  # noqa: E402
from System.Windows.Media.Imaging import (  # noqa: E402
    BitmapCacheOption, BitmapImage,
)

from pyrevit import forms  # noqa: E402

from flylow_matlist import APP_NAME, __version__, hints, lists as L, \
    textures as T  # noqa: E402
from flylow_ui import theme, window_place  # noqa: E402

XAML = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "window.xaml")

STAR_ON = u"★"
STAR_OFF = u"☆"
THUMB = 22           # row swatch size
THUMB_DECODE = 48    # decode a little larger for crisp high-DPI swatches
PREVIEW_DECODE = 480


def _brush(rgb):
    if rgb is None:
        return None
    brush = SolidColorBrush(Color.FromRgb(rgb[0], rgb[1], rgb[2]))
    brush.Freeze()
    return brush


def load_bitmap(path, width):
    try:
        bmp = BitmapImage()
        bmp.BeginInit()
        bmp.CacheOption = BitmapCacheOption.OnLoad   # don't lock the file
        bmp.DecodePixelWidth = width
        bmp.UriSource = Uri(path)
        bmp.EndInit()
        bmp.Freeze()                                 # usable from the UI thread
        return bmp
    except Exception:
        return None


class ImageLoader(object):
    """Background thread: finds each image file (network paths can be
    slow) and decodes it, newest request first."""

    def __init__(self, deliver):
        self.deliver = deliver            # deliver(kind, image_text, path, bmp)
        self.roots = []
        self.lock = threading.Lock()
        self.jobs = []
        self.wake = threading.Event()
        self.alive = True
        self.resolved = {}                # image text -> path or None
        worker = threading.Thread(target=self._run)
        worker.daemon = True
        worker.start()

    def want(self, kind, image_text):
        with self.lock:
            job = (kind, image_text)
            if job in self.jobs:
                self.jobs.remove(job)
            self.jobs.append(job)
        self.wake.set()

    def clear(self):
        with self.lock:
            self.jobs = []

    def stop(self):
        self.alive = False
        self.wake.set()

    def _resolve(self, image_text):
        if image_text not in self.resolved:
            path = T.resolve(image_text, self.roots, os.path.isfile)
            if path and not T.is_image(path):
                path = None
            self.resolved[image_text] = path
        return self.resolved[image_text]

    def _run(self):
        while self.alive:
            self.wake.wait(1.0)
            while self.alive:
                with self.lock:
                    if not self.jobs:
                        self.wake.clear()
                        break
                    kind, image_text = self.jobs.pop()
                try:
                    path = self._resolve(image_text)
                    width = PREVIEW_DECODE if kind == "preview" else THUMB_DECODE
                    bmp = load_bitmap(path, width) if path else None
                except Exception:
                    path, bmp = None, None
                self.deliver(kind, image_text, path, bmp)


class Row(object):
    """One name in one list."""

    def __init__(self, window, material, section, in_model=True):
        self.window = window
        self.material = material          # scan record, or a stub for a
        self.name = material["name"]      # favourite not in this model
        self.section = section
        self.in_model = in_model
        self.lower = self.name.lower()

        self.border = Border()
        self.border.Padding = Thickness(4, 2, 6, 2)
        self.border.Background = Brushes.Transparent   # whole row clickable
        self.border.Cursor = Cursors.Hand
        grid = Grid()
        for width in (22, THUMB + 8):
            col = ColumnDefinition()
            col.Width = GridLength(width)
            grid.ColumnDefinitions.Add(col)
        grid.ColumnDefinitions.Add(ColumnDefinition())

        self.star = TextBlock()
        self.star.FontFamily = window.symbol_font
        self.star.FontSize = 14
        self.star.VerticalAlignment = VerticalAlignment.Center
        self.star.HorizontalAlignment = HorizontalAlignment.Center
        self.star.ToolTip = u"Star or unstar (Ctrl+D). Favourites are saved " \
                            u"by name and show in every model."
        self.star.MouseLeftButtonUp += self._on_star
        Grid.SetColumn(self.star, 0)

        self.swatch = Border()
        self.swatch.Width = self.swatch.Height = THUMB
        self.swatch.CornerRadius = CornerRadius(2)
        self.swatch.BorderThickness = Thickness(1)
        self.swatch.SetResourceReference(Border.BorderBrushProperty, "Border")
        self.swatch.Background = _brush(material.get("color"))
        self.swatch.HorizontalAlignment = HorizontalAlignment.Left
        self.image = Image()
        self.image.Stretch = Stretch.UniformToFill
        self.swatch.Child = self.image
        Grid.SetColumn(self.swatch, 1)

        self.label = TextBlock()
        self.label.Text = self.name
        self.label.TextTrimming = TextTrimming.CharacterEllipsis
        self.label.VerticalAlignment = VerticalAlignment.Center
        if not in_model:
            self.label.SetResourceReference(TextBlock.ForegroundProperty,
                                            "FgMuted")
            self.border.ToolTip = hints.NOT_IN_MODEL
        else:
            self.border.ToolTip = self.name
        Grid.SetColumn(self.label, 2)

        grid.Children.Add(self.star)
        grid.Children.Add(self.swatch)
        grid.Children.Add(self.label)
        self.border.Child = grid
        self.border.MouseEnter += self._on_enter
        self.border.MouseLeave += self._on_leave
        self.border.MouseLeftButtonUp += self._on_click
        self.highlighted = False
        self.set_star(False)

    @property
    def visible(self):
        return self.border.Visibility == Visibility.Visible

    def show(self, on):
        self.border.Visibility = Visibility.Visible if on else Visibility.Collapsed

    def set_star(self, on):
        self.star.Text = STAR_ON if on else STAR_OFF
        self.star.SetResourceReference(TextBlock.ForegroundProperty,
                                       "Fg" if on else "FgMuted")

    def set_image(self, bmp):
        self.image.Source = bmp

    def set_highlight(self, on):
        self.highlighted = on
        self._paint(False)

    def _paint(self, hover):
        if self.highlighted:
            self.border.SetResourceReference(Border.BackgroundProperty,
                                             "Selection")
        elif hover:
            self.border.SetResourceReference(Border.BackgroundProperty,
                                             "ButtonHover")
        else:
            # Transparent, not cleared: a row with no background ignores
            # clicks on its empty space.
            self.border.ClearValue(Border.BackgroundProperty)
            self.border.Background = Brushes.Transparent

    def _on_enter(self, sender, args):
        self._paint(True)

    def _on_leave(self, sender, args):
        self._paint(False)

    def _on_star(self, sender, args):
        args.Handled = True
        self.window.highlight(self)
        self.window.toggle_favorite(self.name)

    def _on_click(self, sender, args):
        if args.Handled:
            return
        self.window.highlight(self)
        self.window.copy(self.name)


class Section(object):
    """A collapsible list: a header line and its rows."""

    def __init__(self, window, key):
        self.window = window
        self.key = key
        self.title = L.SECTION_TITLES[key]
        self.expanded = window.expanded.get(key, L.START_EXPANDED[key])
        self.rows = []
        self.root = StackPanel()
        self.header = Border()
        self.header.Padding = Thickness(6, 5, 6, 5)
        self.header.Cursor = Cursors.Hand
        self.header.SetResourceReference(Border.BackgroundProperty, "Header")
        self.header.ToolTip = u"Click to show or hide this list."
        self.header_text = TextBlock()
        self.header_text.FontWeight = FontWeights.SemiBold
        self.header.Child = self.header_text
        self.header.MouseLeftButtonUp += self._on_header
        self.body = StackPanel()
        self.empty = TextBlock()
        self.empty.Margin = Thickness(30, 4, 6, 6)
        self.empty.SetResourceReference(TextBlock.ForegroundProperty, "FgMuted")
        self.empty.FontSize = 11
        self.empty.TextWrapping = TextWrapping.Wrap
        self.root.Children.Add(self.header)
        self.root.Children.Add(self.body)
        self.root.Children.Add(self.empty)

    def set_rows(self, rows):
        self.body.Children.Clear()
        self.rows = rows
        for row in rows:
            self.body.Children.Add(row.border)

    def refresh(self, words):
        shown = 0
        for row in self.rows:
            ok = L.matches(row.name, words)
            row.show(ok)
            shown += 1 if ok else 0
        searching = bool(words)
        arrow = u"▾ " if self.expanded else u"▸ "
        self.header_text.Text = arrow + hints.header(
            self.title, shown, len(self.rows), searching)
        self.body.Visibility = (Visibility.Visible if self.expanded
                                else Visibility.Collapsed)
        if self.expanded and not shown:
            self.empty.Text = hints.empty_text(self.key, searching,
                                               bool(self.rows))
            self.empty.Visibility = Visibility.Visible
        else:
            self.empty.Visibility = Visibility.Collapsed

    def visible_rows(self):
        if not self.expanded:
            return []
        return [r for r in self.rows if r.visible]

    def _on_header(self, sender, args):
        self.expanded = not self.expanded
        self.window.save_expanded()
        self.window.apply_search()


class MatListWindow(forms.WPFWindow):

    def __init__(self, cfg, save_cfg, rescan):
        """cfg: pyRevit config section; save_cfg(): writes it; rescan():
        asks Revit (through an ExternalEvent) to scan the active model and
        call load() with the result."""
        forms.WPFWindow.__init__(self, XAML, handle_esc=False)
        theme.load_styles(self)
        theme.apply(self, theme.revit_theme())
        from System.Windows.Media import FontFamily
        self.symbol_font = FontFamily(u"Segoe UI Symbol")
        self.Title = u"{0}  v{1}".format(APP_NAME, __version__)
        self.cfg = cfg
        self.save_cfg = save_cfg
        self.rescan = rescan
        self.closed = False
        self.data = None
        self.favorites = L.load_favorites(cfg.get_option("favorites", u""))
        self.expanded = L.load_expanded(cfg.get_option("expanded", u""))
        self.rows_by_text = {}        # image text -> [Row]
        self.thumbs = {}              # image text -> bitmap (or None)
        self.current = None
        self.preview_text = None
        self.sections = [Section(self, key) for key in L.SECTIONS]
        for section in self.sections:
            self.SectionsPanel.Children.Add(section.root)
        self.loader = ImageLoader(self._deliver)

        self.SearchPlaceholder.Text = hints.SEARCH_PLACEHOLDER
        self.HelpMark.ToolTip = hints.shortcuts_text()
        self.SearchBox.TextChanged += self._on_search
        self.RefreshButton.Click += self._on_refresh
        self.PreviewKeyDown += self._on_key
        self.PreviewTextInput += self._on_text
        self.Closed += self._on_closed
        self.Activated += self._on_activated
        window_place.restore(self, cfg, "window", min_size=(260, 360))
        self._show_preview(None)
        self.apply_search()

    def save_expanded(self):
        """Remember which lists are open (UX standards §3)."""
        state = dict((s.key, s.expanded) for s in self.sections)
        self.cfg.set_option("expanded", L.dump_expanded(state))
        self.save_cfg()

    # ----- data ---------------------------------------------------------------

    def load(self, data, roots):
        """Show a scan (revit.scan) of the active model."""
        if self.closed:
            return
        self.data = data
        self.loader.clear()
        self.loader.roots = roots
        self.loader.resolved = {}
        self.thumbs = {}
        self.rows_by_text = {}
        self._build_rows()
        self.StatusText.Text = hints.scanned(
            data["title"], len(self.sections[1].rows),
            len(self.sections[2].rows), data["approximate"])
        self.apply_search()

    def _build_rows(self):
        data = self.data or {"materials": [], "used": set()}
        by_name = dict((m["name"], m) for m in data["materials"])
        used, unused = L.split_materials(list(by_name), data["used"])
        favs = set(self.favorites)
        old = self.current.name if self.current else None
        self.current = None
        rows = {L.FAVORITES: [], L.USED: [], L.UNUSED: []}
        for name, here in L.favorite_rows(self.favorites, by_name):
            material = by_name.get(name) or {"name": name}
            rows[L.FAVORITES].append(Row(self, material, L.FAVORITES, here))
        for key, names in ((L.USED, used), (L.UNUSED, unused)):
            for name in names:
                rows[key].append(Row(self, by_name[name], key))
        for section in self.sections:
            section.set_rows(rows[section.key])
            for row in section.rows:
                row.set_star(row.name in favs)
                text = row.material.get("image")
                if text:
                    self.rows_by_text.setdefault(text, []).append(row)
        # Thumbnails: favourites and used first, unused last.
        for section in reversed(self.sections):
            for row in reversed(section.rows):
                text = row.material.get("image")
                if not text:
                    continue
                if text in self.thumbs:
                    row.set_image(self.thumbs[text])
                else:
                    self.loader.want("thumb", text)
        if old:
            for section in self.sections:
                for row in section.visible_rows():
                    if row.name == old:
                        self.highlight(row)
                        return

    # ----- search and navigation ------------------------------------------------

    def apply_search(self):
        words = L.query_words(self.SearchBox.Text)
        for section in self.sections:
            section.refresh(words)
        self.SearchPlaceholder.Visibility = (
            Visibility.Collapsed if self.SearchBox.Text else Visibility.Visible)
        self.HintText.Text = hints.hint(bool(words))
        visible = self._visible_rows()
        if self.current is not None and self.current not in visible:
            self.highlight(None)
        if self.current is None and words and visible:
            self.highlight(visible[0])

    def _visible_rows(self):
        out = []
        for section in self.sections:
            out.extend(section.visible_rows())
        return out

    def highlight(self, row):
        if self.current is not None:
            self.current.set_highlight(False)
        self.current = row
        if row is not None:
            row.set_highlight(True)
            try:
                row.border.BringIntoView()
            except Exception:
                pass
        self._show_preview(row)

    def _move(self, step):
        rows = self._visible_rows()
        if not rows:
            return
        if self.current in rows:
            i = rows.index(self.current) + step
            i = max(0, min(len(rows) - 1, i))
        else:
            i = 0 if step > 0 else len(rows) - 1
        self.highlight(rows[i])

    # ----- actions --------------------------------------------------------------

    def copy(self, name):
        for attempt in range(5):
            try:
                Clipboard.SetText(name)
                self.StatusText.Text = hints.copied(name)
                return True
            except Exception:
                time.sleep(0.05)   # another app has the clipboard open
        self.StatusText.Text = u"Couldn't reach the clipboard. Try again."
        return False

    def toggle_favorite(self, name):
        self.favorites = L.toggle(self.favorites, name)
        self.cfg.set_option("favorites", L.dump_favorites(self.favorites))
        self.save_cfg()
        keep = self.current.name if self.current else None
        self._build_rows()   # Favorites list changes; stars update everywhere
        self.apply_search()
        if keep and self.current is None:
            for row in self._visible_rows():
                if row.name == keep:
                    self.highlight(row)
                    break

    # ----- preview and images ---------------------------------------------------

    def _show_preview(self, row):
        self.PreviewImage.Source = None
        self.preview_text = None
        if row is None:
            self.PreviewSwatch.ClearValue(Border.BackgroundProperty)
            self.PreviewName.Text = u""
            self.PreviewNote.Text = u"Highlight a name to see its image."
            return
        material = row.material
        self.PreviewName.Text = row.name
        brush = _brush(material.get("color"))
        if brush is not None:
            self.PreviewSwatch.Background = brush
        else:
            self.PreviewSwatch.ClearValue(Border.BackgroundProperty)
        text = material.get("image")
        if not row.in_model:
            self.PreviewNote.Text = hints.NOT_IN_MODEL
            return
        if not text:
            self.PreviewNote.Text = hints.preview_note(False, False, u"")
            return
        self.preview_text = text
        self.PreviewNote.Text = T.file_name(text)
        self.loader.want("preview", text)

    def _deliver(self, kind, text, path, bmp):
        """From the loader thread: hand the result to the UI thread."""
        if self.closed:
            return

        def apply():
            if self.closed:
                return
            if kind == "thumb":
                self.thumbs[text] = bmp
                for row in self.rows_by_text.get(text, []):
                    row.set_image(bmp)
            elif text == self.preview_text:
                self.PreviewImage.Source = bmp
                self.PreviewNote.Text = hints.preview_note(
                    True, bmp is not None, T.file_name(text))
        try:
            self.Dispatcher.BeginInvoke(Action(apply))
        except Exception:
            pass

    # ----- events ---------------------------------------------------------------

    def _on_search(self, sender, args):
        self.apply_search()

    def _on_refresh(self, sender, args):
        self.StatusText.Text = u"Scanning…"
        self.rescan()

    def _on_text(self, sender, args):
        """Typing anywhere in the panel goes to the search box."""
        text = args.Text
        if not text or ord(text[0]) < 32:
            return
        if isinstance(Keyboard.FocusedElement, TextBox):
            return
        self.SearchBox.Focus()
        self.SearchBox.Text = (self.SearchBox.Text or u"") + text
        self.SearchBox.CaretIndex = len(self.SearchBox.Text)
        args.Handled = True

    def _on_key(self, sender, args):
        key = args.Key
        ctrl = (Keyboard.Modifiers & ModifierKeys.Control) == ModifierKeys.Control
        if key == Key.Down:
            self._move(1)
        elif key == Key.Up:
            self._move(-1)
        elif key == Key.Enter:
            if self.current is not None:
                self.copy(self.current.name)
        elif key == Key.C and ctrl:
            if self.SearchBox.IsKeyboardFocusWithin and self.SearchBox.SelectionLength:
                return            # copying text out of the search box
            if self.current is None:
                return
            self.copy(self.current.name)
        elif key == Key.D and ctrl:
            if self.current is None:
                return
            self.toggle_favorite(self.current.name)
        elif key == Key.Escape:
            if self.SearchBox.Text:
                self.SearchBox.Text = u""
            else:
                self.Close()      # Esc closes (UX standards §4)
        elif key == Key.F5:
            self._on_refresh(None, None)
        else:
            return
        args.Handled = True

    def _on_activated(self, sender, args):
        # Back from Revit: if another model is now active, the lists are
        # for the wrong model, so rescan (app.py checks the title first).
        self.rescan(only_if_other_model=True)

    def bring_up(self):
        if self.WindowState == WindowState.Minimized:
            self.WindowState = WindowState.Normal
        try:
            theme.apply(self, theme.revit_theme())
        except Exception:
            pass
        self.Activate()
        self.SearchBox.Focus()

    def _on_closed(self, sender, args):
        self.closed = True
        self.loader.stop()
        window_place.remember(self, self.cfg, "window")
        self.save_cfg()
