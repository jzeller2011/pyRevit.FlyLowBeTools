# -*- coding: utf-8 -*-
"""Valet Lite: an in-house family browser for Revit. Search your office
family libraries with thumbnails, then load only the types you need, place
them, or drag them straight into a view.

Click: open the browser (or bring it to the front if it is already open).
"This model" (the toggle by the search box, or the "/" key): browse the
families already loaded in the active model instead, and place them.
Shift-click: settings (library folders, skipped folders, indexes, theme).

The button's hover tooltip, author and version text live in bundle.yaml next
to this file. When you bump VERSION below, bump it there too.

pyRevit pushbutton script (IronPython 2.7, the pyRevit default) plus two
pure-Python helpers, unit-tested: valet_folders.py (folder-skipping rules)
and valet_model.py ("This model" mode: "/" key, type labels, key hints).
Nothing is installed. Per-library indexes and thumbnails are cached in
%APPDATA%\\ValetLite.
"""
__title__ = "Valet\nLite"
VERSION = "2.5.2"
__persistentengine__ = True   # the window stays open, so the engine must stay alive

import os
import re
import sys
import struct
import hashlib
import threading
import collections
import time

import clr
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")
clr.AddReference("WindowsBase")
clr.AddReference("System")

from pyrevit import revit, DB, UI, forms, script

from System import Action, AppDomain, Array, String, TimeSpan, Uri
from System.Collections.Generic import List
from System.ComponentModel import INotifyPropertyChanged, PropertyChangedEventArgs
from System.Diagnostics import Process
from System.IO import DirectoryInfo, EnumerationOptions, File
from System.Text import UTF8Encoding
from System.Windows import SystemParameters, WindowState
from System.Windows.Controls import CheckBox, ScrollViewer, TextBox, TreeViewItem
from System.Windows.Input import Key, Keyboard, MouseButtonState
from System.Windows.Media import ColorConverter, SolidColorBrush, VisualTreeHelper
from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption
from System.Windows.Threading import DispatcherPriority, DispatcherTimer
from System.Windows import Visibility

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from flylow_ui import palette as house  # noqa: E402  (extension lib/, on every bundle's path)
from flylow_ui import window_place  # noqa: E402
from flylow_ui.ask import ask  # noqa: E402
import valet_model as vm  # noqa: E402
from valet_folders import (  # noqa: E402
    FolderFilter, format_excluded, lib_key, norm_rel, parse_excluded,
    split_rules, walk,
)


# ---------------------------------------------------------------------------
# Settings / paths
# ---------------------------------------------------------------------------
DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "ValetLite")
THUMB_DIR = os.path.join(DATA_DIR, "thumbs")
INDEX_HEADER = "#valetlite-index-2"
TYPE_SEP = u"\x1f"
ALL_CATS = "All categories"
ALL_LIBS = "All libraries"
APPDOMAIN_KEY = "ValetLite.MainWindow"
BACKUP_RE = re.compile(r"\.\d{4}\.rfa$", re.I)   # skip Revit backups like Door.0003.rfa
IMG_EXTS = (".png", ".jpg", ".jpeg")

TILE_SIZE = 108       # default thumbnail size in the grid (the slider changes it)
TILE_MIN, TILE_MAX = 64, 256
TILE_EXTRA_W = 22     # tile width = thumbnail + padding, border and margin
TILE_EXTRA_H = 48     # tile height = thumbnail + room for the name
SAVE_EVERY = 250      # index checkpoint while reading families
POST_EVERY = 1000     # push newly read families into the browser

cfg = script.get_config("ValetLite")


def save_cfg():
    try:
        script.save_config()
    except Exception:
        pass


def get_libraries():
    raw = cfg.get_option("libraries", "") or ""
    libs = [p for p in raw.split("|") if p]
    if not libs:   # carry over the single folder from v1
        try:
            old = script.get_config().get_option("library_path", "")
        except Exception:
            old = ""
        if old:
            libs = [old]
    return libs


def set_libraries(libs):
    cfg.libraries = "|".join(libs)    # "|" can't appear in Windows paths
    save_cfg()


# Folder skipping (see valet_folders.py). Ticked-off folders are per library;
# the "named" and "containing" rules apply to every library.
def get_excluded():
    return parse_excluded(cfg.get_option("exclude_folders", "") or "")


def set_excluded(excluded):
    cfg.exclude_folders = format_excluded(excluded)
    save_cfg()


def get_rule_text(name):
    return cfg.get_option(name, "") or ""


def set_rule_text(name, text):
    setattr(cfg, name, text or "")
    save_cfg()


def folder_filter(lib, excluded=None, named=None, containing=None):
    """The FolderFilter for one library from saved settings (or the texts
    given, while Settings is being edited)."""
    if excluded is None:
        excluded = get_excluded()
    if named is None:
        named = get_rule_text("skip_named")
    if containing is None:
        containing = get_rule_text("skip_containing")
    return FolderFilter(excluded.get(lib_key(lib), ()), split_rules(named),
                        split_rules(containing))


def lib_display(lib):
    return os.path.basename(lib.rstrip("\\/")) or lib


def ensure_dirs():
    for d in (DATA_DIR, THUMB_DIR):
        if not os.path.isdir(d):
            os.makedirs(d)


def _md5(s):
    return hashlib.md5(s.lower().encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Minimal OLE compound-file reader (an .rfa is an OLE container).
# Lets us pull the preview PNG and the PartAtom XML without opening Revit docs.
# ---------------------------------------------------------------------------
OLE_SIG = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
MAXREG = 0xFFFFFFFA


def _u32(b, o):
    return struct.unpack("<I", b[o:o + 4])[0]


class OleFile(object):
    def __init__(self, path):
        self.f = open(path, "rb")
        try:
            self._init()
        except Exception:
            self.f.close()
            raise

    def close(self):
        self.f.close()

    def _sector(self, n):
        self.f.seek((n + 1) * self.ss)
        return self.f.read(self.ss)

    def _chain(self, start, table):
        out = []
        s = start
        n = len(table)
        while s < MAXREG and s < n and len(out) <= n:
            out.append(s)
            s = table[s]
        return out

    def _init(self):
        h = self.f.read(512)
        if len(h) < 512 or h[:8] != OLE_SIG:
            raise ValueError("Not an OLE file")
        self.ss = 1 << struct.unpack("<H", h[30:32])[0]
        self.mss = 1 << struct.unpack("<H", h[32:34])[0]
        n_fat = _u32(h, 44)
        first_dir = _u32(h, 48)
        self.cutoff = _u32(h, 56)
        self.first_minifat = _u32(h, 60)
        first_difat = _u32(h, 68)
        n_difat = _u32(h, 72)

        difat = list(struct.unpack("<109I", h[76:512]))
        per = self.ss // 4
        sec = first_difat
        for _ in range(n_difat):
            if sec >= MAXREG:
                break
            vals = struct.unpack("<%dI" % per, self._sector(sec))
            difat.extend(vals[:-1])
            sec = vals[-1]

        fat_secs = [s for s in difat[:n_fat] if s < MAXREG]
        raw = b"".join([self._sector(s) for s in fat_secs])
        self.fat = struct.unpack("<%dI" % (len(raw) // 4), raw)

        dir_raw = b"".join([self._sector(s) for s in self._chain(first_dir, self.fat)])
        self.entries = {}
        self.root = None
        for i in range(len(dir_raw) // 128):
            e = dir_raw[i * 128:(i + 1) * 128]
            nlen = struct.unpack("<H", e[64:66])[0]
            etype = struct.unpack("<B", e[66:67])[0]
            if etype == 0 or nlen < 2 or nlen > 64:
                continue
            name = e[:nlen - 2].decode("utf-16-le")
            start = _u32(e, 116)
            size = _u32(e, 120)
            if etype == 5:
                self.root = (start, size)
            elif etype == 2 and name not in self.entries:
                self.entries[name] = (start, size)
        self._mini_data = None

    def read(self, name):
        if name not in self.entries:
            return None
        start, size = self.entries[name]
        if size < self.cutoff:
            return self._read_mini(start, size)
        return b"".join([self._sector(s) for s in self._chain(start, self.fat)])[:size]

    def _read_mini(self, start, size):
        if self.root is None:
            return None
        if self._mini_data is None:
            rs, rsize = self.root
            self._mini_data = b"".join([self._sector(s) for s in self._chain(rs, self.fat)])[:rsize]
            raw = b"".join([self._sector(s) for s in self._chain(self.first_minifat, self.fat)])
            self._minifat = struct.unpack("<%dI" % (len(raw) // 4), raw)
        parts = [self._mini_data[s * self.mss:(s + 1) * self.mss]
                 for s in self._chain(start, self._minifat)]
        return b"".join(parts)[:size]


def extract_png(data):
    if not data:
        return None
    i = data.find(b"\x89PNG\r\n\x1a\n")
    if i < 0:
        return None
    j = data.find(b"IEND", i)
    return data[i:j + 8] if j > 0 else data[i:]


def xml_unescape(s):
    return (s.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
             .replace("&apos;", "'").replace("&amp;", "&").strip())


def parse_partatom(data):
    info = {"category": "", "omniclass": "", "types": []}
    if not data:
        return info
    try:
        xml = data.decode("utf-8")
    except Exception:
        xml = data.decode("latin-1")
    for term, scheme in re.findall(r"<category>\s*<term>(.*?)</term>\s*<scheme>(.*?)</scheme>", xml, re.S):
        if scheme.strip() == "adsk:revit:grouping" and not info["category"]:
            info["category"] = xml_unescape(term)
        elif scheme.strip().startswith("std:oc1") and not info["omniclass"]:
            info["omniclass"] = xml_unescape(term)
    info["types"] = [xml_unescape(t) for t in
                     re.findall(r"<(?:\w+:)?part\b[^>]*>\s*<title>(.*?)</title>", xml, re.S)]
    return info


# ---------------------------------------------------------------------------
# Library scanning + per-library index (tab-separated text: fast to read)
# ---------------------------------------------------------------------------
def index_file(lib):
    return os.path.join(DATA_DIR, "index_" + _md5(lib) + ".tsv")


def thumb_cache_path(path):
    return os.path.join(THUMB_DIR, _md5(path) + ".png")


def _clean(s):
    return (s or u"").replace(u"\t", u" ").replace(u"\r", u" ").replace(u"\n", u" ").replace(TYPE_SEP, u" ")


def read_index(lib):
    p = index_file(lib)
    if not os.path.isfile(p):
        return []
    try:
        lines = list(File.ReadAllLines(p, UTF8Encoding(False)))
    except Exception:
        return []
    if not lines or not lines[0].startswith(INDEX_HEADER):
        return []
    out = []
    for line in lines[1:]:
        f = line.split(u"\t")
        if len(f) < 8:
            continue
        try:
            mt = int(f[1])
        except Exception:
            continue
        out.append({"path": f[0], "mtime": mt, "name": f[2], "folder": f[3],
                    "category": f[4], "omniclass": f[5], "thumb": f[6],
                    "types": f[7].split(TYPE_SEP) if f[7] else []})
    return out


def write_index(lib, recs):
    ensure_dirs()
    lines = [INDEX_HEADER + u"\t" + _clean(lib)]
    for r in recs:
        lines.append(u"\t".join([_clean(r["path"]), str(r["mtime"]), _clean(r["name"]),
                                 _clean(r["folder"]), _clean(r["category"]), _clean(r["omniclass"]),
                                 _clean(r["thumb"]), TYPE_SEP.join(_clean(t) for t in r["types"])]))
    p = index_file(lib)
    tmp = p + ".tmp"
    File.WriteAllLines(tmp, Array[String](lines), UTF8Encoding(False))
    File.Copy(tmp, p, True)
    File.Delete(tmp)


def _flat_options():
    opts = EnumerationOptions()
    opts.RecurseSubdirectories = False
    opts.IgnoreInaccessible = True
    return opts


def list_subdirs(path):
    """[(full path, name)] of a folder's subfolders, sorted by name."""
    found = [(d.FullName, d.Name) for d in DirectoryInfo(path).EnumerateDirectories("*", _flat_options())]
    return sorted(found, key=lambda d: d[1].lower())


def list_library(lib, filt=None):
    """Walk a library returning (rfa path, mtime) pairs and the image files
    (for sidecar thumbnails). Skipped folders are never opened. .NET returns
    dates with the listing, so this avoids a separate network round trip per
    file."""
    filt = filt or FolderFilter()
    opts = _flat_options()   # IgnoreInaccessible skips folders we may not open
    if not DirectoryInfo(lib).Exists:
        raise IOError(u"folder not found")
    rfas = []
    images = {}
    # strict: any other read error (drive offline) stops the scan, so the
    # index isn't emptied
    for path, _ in walk(lib, list_subdirs, filt, strict=True):
        for fi in DirectoryInfo(path).EnumerateFiles("*", opts):
            low = fi.Name.lower()
            if low.endswith(".rfa"):
                if not BACKUP_RE.search(low):
                    rfas.append((fi.FullName, int(fi.LastWriteTimeUtc.Ticks // 10000000)))
            elif low.endswith(IMG_EXTS):
                images[fi.FullName.lower()] = fi.FullName
    return rfas, images


def sidecar_for(path, images):
    stem = os.path.splitext(path)[0].lower()
    for ext in IMG_EXTS:
        hit = images.get(stem + ext)
        if hit:
            return hit
    return ""


def thumb_ok(rec, sidecar):
    t = rec.get("thumb") or ""
    if sidecar:
        return t == sidecar
    return (not t) or os.path.normcase(os.path.dirname(t)) == os.path.normcase(THUMB_DIR)


def build_record(path, lib, mtime, sidecar):
    stem = os.path.splitext(path)[0]
    try:
        folder = os.path.relpath(os.path.dirname(path), lib)
    except Exception:
        folder = os.path.dirname(path)
    if folder == ".":
        folder = ""
    rec = {"path": path, "name": os.path.basename(stem), "folder": folder,
           "mtime": mtime, "category": "", "omniclass": "", "types": [], "thumb": ""}
    try:
        ole = OleFile(path)
        try:
            rec.update(parse_partatom(ole.read("PartAtom")))
            if not sidecar:
                png = extract_png(ole.read("RevitPreview4.0"))
                if png:
                    cp = thumb_cache_path(path)
                    with open(cp, "wb") as f:
                        f.write(png)
                    rec["thumb"] = cp
        finally:
            ole.close()
    except Exception:
        pass
    if sidecar:   # Door.png next to Door.rfa overrides the embedded preview
        rec["thumb"] = sidecar
    return rec


class LibraryScanner(object):
    """Background thread: finds new/changed/deleted families, reads only those,
    checkpoints the index as it goes, and feeds results to the window."""

    def __init__(self, window, libs, known, filters=None):
        self.win = window
        self.libs = list(libs)
        self.known = known
        self.filters = filters or {}
        self.alive = True
        t = threading.Thread(target=self._run)
        t.daemon = True
        t.start()

    def stop(self):
        self.alive = False

    def _status(self, text):
        self.win.post(self.win.set_scan_status, text)

    def _run(self):
        try:
            ensure_dirs()
            for lib in self.libs:
                if not self.alive:
                    break
                try:
                    self._scan(lib)
                except Exception as ex:
                    self._status(u"{}: can't read library ({})".format(lib_display(lib), ex))
            if self.alive:
                self.win.post(self.win.scan_finished)
        except Exception:
            pass

    def _scan(self, lib):
        name = lib_display(lib)
        self._status(u"{}: checking for changes...".format(name))
        rfas, images = list_library(lib, self.filters.get(lib))
        recs = dict((r["path"], r) for r in self.known.get(lib, []))
        seen = set()
        todo = []
        for path, mt in rfas:
            seen.add(path)
            side = sidecar_for(path, images)
            r = recs.get(path)
            if r is None or r["mtime"] != mt or not thumb_ok(r, side):
                todo.append((path, mt, side))
        removed = [p for p in recs if p not in seen]
        for p in removed:
            del recs[p]
        if removed:
            self.win.post(self.win.on_records, lib, list(recs.values()))
        if not todo:
            if removed:
                write_index(lib, list(recs.values()))
            return

        total = len(todo)
        done = 0
        for path, mt, side in todo:
            if not self.alive:
                break
            recs[path] = build_record(path, lib, mt, side)
            done += 1
            if done % SAVE_EVERY == 0:
                write_index(lib, list(recs.values()))
            if done % POST_EVERY == 0:
                self.win.post(self.win.on_records, lib, list(recs.values()))
            if done % 20 == 0:
                self._status(u"{}: reading {:,} of {:,} new or changed families".format(name, done, total))
        write_index(lib, list(recs.values()))   # also runs when stopped early
        self.win.post(self.win.on_records, lib, list(recs.values()))


# ---------------------------------------------------------------------------
# Type catalogs
# ---------------------------------------------------------------------------
def catalog_path(fam_path):
    p = os.path.splitext(fam_path)[0] + ".txt"
    return p if os.path.isfile(p) else None


def _first_field(line, sep):
    """The first column of a type catalog row, which is the type name.
    Follows the CSV rules Revit uses: a quoted value can contain commas, and
    a doubled quote inside it ("") is one literal quote, e.g. "24"" Base"
    is the type 24" Base. (The old reader stopped at the first quote, so
    names with inch marks were cut short and never matched Revit's.)"""
    line = line.lstrip()
    if not line.startswith('"'):
        return line.split(sep)[0]
    out = []
    i, n = 1, len(line)
    while i < n:
        c = line[i]
        if c == '"':
            if i + 1 < n and line[i + 1] == '"':
                out.append('"')
                i += 2
                continue
            break   # closing quote
        out.append(c)
        i += 1
    return u"".join(out)


def read_catalog_types(cat):
    types = []
    try:
        lines = list(File.ReadAllLines(cat))   # .NET handles UTF-16 / UTF-8 BOMs
    except Exception:
        return types
    if not lines:
        return types
    # Catalogs saved with a European list separator use ";" instead of ","
    header = lines[0]
    sep = ";" if (";" in header and "," not in header) else ","
    seen = set()
    for line in lines[1:]:
        if not line.strip():
            continue
        name = _first_field(line, sep).strip()
        if name and name not in seen:
            seen.add(name)
            types.append(name)
    return types


# ---------------------------------------------------------------------------
# Revit helpers (only ever called from the external event, i.e. API context)
# ---------------------------------------------------------------------------
class LoadOpts(DB.IFamilyLoadOptions):
    """If the family is already in the project, reload it but keep parameter values."""
    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        overwriteParameterValues.Value = False
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source, overwriteParameterValues):
        source.Value = DB.FamilySource.Family
        overwriteParameterValues.Value = False
        return True


def elem_name(e):
    try:
        return DB.Element.Name.__get__(e)
    except Exception:
        try:
            return e.Name
        except Exception:
            return ""


def symbol_name(sym):
    p = sym.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p else elem_name(sym)


def find_family(doc, fam_name):
    for f in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        if elem_name(f) == fam_name:
            return f
    return None


def has_type(doc, fam_name, type_name):
    fam = find_family(doc, fam_name)
    if fam is None:
        return False
    for i in fam.GetFamilySymbolIds():
        if symbol_name(doc.GetElement(i)) == type_name:
            return True
    return False


def load_family(doc, rec, type_names, use_catalog):
    """Load only the picked types. With no types picked (or if none of them
    could be found in the family file) the whole family is loaded instead.
    Returns a short description of what was loaded, for the status bar."""
    opts = LoadOpts()
    with revit.Transaction("Valet Lite: load " + rec["name"], doc=doc):
        got = []
        for t in type_names:
            try:
                ok = doc.LoadFamilySymbol(rec["path"], t, opts)
                if isinstance(ok, tuple):   # IronPython returns (bool, symbol)
                    ok = ok[0]
            except Exception:
                ok = False
            if ok or has_type(doc, rec["name"], t):   # False also means "already loaded"
                got.append(t)
        if got:
            return u", ".join(got)
        if use_catalog:
            raise Exception(u"None of the picked types were found in the type catalog.")
        doc.LoadFamily(rec["path"], opts)
        return u"all types"


def pick_symbol(doc, fam_name, type_names):
    fam = find_family(doc, fam_name)
    if fam is None:
        return None
    syms = [doc.GetElement(i) for i in fam.GetFamilySymbolIds()]
    if type_names:
        for s in syms:
            if symbol_name(s) == type_names[0]:
                return s
    return syms[0] if syms else None


# ---------------------------------------------------------------------------
# "This model" mode: families already loaded in the active model
# (API facts and their sources: docs/capabilities/revit-families.md)
# ---------------------------------------------------------------------------
MODEL_THUMB_PX = 256


def _category_name(fam):
    try:
        c = fam.FamilyCategory
        return c.Name if c is not None else ""
    except Exception:
        return ""


def model_type_counts(doc):
    """{type id string: number of placed instances} for every family type."""
    counts = {}
    for inst in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance):
        try:
            k = inst.GetTypeId().ToString()
        except Exception:
            continue
        counts[k] = counts.get(k, 0) + 1
    return counts


def collect_model_records(doc):
    """One record per loadable family in the model (in-place families can't
    be placed again, so they're left out). Same shape as a library record,
    plus "model" data: the family's UniqueId, its types in Revit's order with
    their ids and placed counts, and the id of the type used for the tile."""
    counts = model_type_counts(doc)
    recs = []
    for fam in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        try:
            if fam.IsInPlace:
                continue
            types = []
            for i in fam.GetFamilySymbolIds():
                sym = doc.GetElement(i)
                if sym is not None:
                    types.append((symbol_name(sym), i.ToString(), sym.UniqueId))
        except Exception:
            continue
        if not types:
            continue
        types.sort(key=lambda t: t[0].lower())
        type_counts = dict((t[0], counts.get(t[1], 0)) for t in types)
        recs.append({
            "path": vm.model_path(fam.UniqueId), "name": elem_name(fam), "folder": "",
            "mtime": 0, "category": _category_name(fam), "omniclass": "",
            "types": [t[0] for t in types], "thumb": "",
            "model": {"family_uid": fam.UniqueId, "doc": doc.Title,
                      "type_uids": dict((t[0], t[2]) for t in types),
                      "counts": type_counts, "thumb_uid": types[0][2]},
        })
    return recs


def _drawing():
    """System.Drawing (Size, ImageFormat), referenced on first use. On .NET 8
    (Revit 2025) the types live in System.Drawing.Common."""
    for name in ("System.Drawing.Common", "System.Drawing"):
        try:
            clr.AddReference(name)
            break
        except Exception:
            pass
    from System.Drawing import Size
    from System.Drawing.Imaging import ImageFormat
    return Size, ImageFormat


def model_thumb_path(doc_title, type_uid):
    return os.path.join(THUMB_DIR, "model_" + _md5(u"{}|{}".format(doc_title, type_uid)) + ".png")


def write_model_thumb(doc, type_uid, path):
    """Save Revit's preview image of one type as a PNG. Returns the path, or
    "" when the type has no stored preview (GetPreviewImage returns null)."""
    sym = doc.GetElement(type_uid)
    if sym is None:
        return ""
    Size, ImageFormat = _drawing()
    bmp = sym.GetPreviewImage(Size(MODEL_THUMB_PX, MODEL_THUMB_PX))
    if bmp is None:
        return ""
    try:
        ensure_dirs()
        bmp.Save(path, ImageFormat.Png)
    finally:
        bmp.Dispose()
    return path


def model_symbol(doc, rec, type_names):
    """The type to place: the first picked one, else the family's first."""
    data = rec.get("model") or {}
    uids = data.get("type_uids", {})
    for name in list(type_names) + list(rec.get("types", [])):
        uid = uids.get(name)
        sym = doc.GetElement(uid) if uid else None
        if sym is not None:
            return sym
    # the family may have been reloaded since the list was read: go by name
    return pick_symbol(doc, rec["name"], type_names)


def model_instance_ids(doc, rec, type_names):
    """Ids of placed instances of the picked types (all types if none)."""
    data = rec.get("model") or {}
    uids = data.get("type_uids", {})
    names = type_names or list(rec.get("types", []))
    wanted = set()
    for n in names:
        sym = doc.GetElement(uids.get(n)) if uids.get(n) else None
        if sym is not None:
            wanted.add(sym.Id.ToString())
    ids = List[DB.ElementId]()
    if not wanted:
        return ids
    for inst in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance):
        try:
            if inst.GetTypeId().ToString() in wanted:
                ids.Add(inst.Id)
        except Exception:
            pass
    return ids


class TypeDropHandler(UI.IDropHandler):
    """Runs when a dragged tile is dropped into a Revit view. Instead of letting
    Revit load the whole .rfa (every type), we load just the picked types and
    then start placing the first one. A family from the model isn't loaded
    again: placing starts straight away."""
    def __init__(self, window, rec, types, use_cat):
        self.window = window
        self.rec = rec
        self.types = types
        self.use_cat = use_cat

    def Execute(self, uidoc, data):
        try:
            if self.rec.get("model"):
                self.window._place_model_doc(uidoc, self.rec, self.types)
            else:
                self.window._job_doc(uidoc, self.rec, self.types, self.use_cat, True)
        except Exception as ex:
            try:
                self.window.set_action_status(u"Drop failed: {}".format(ex))
            except Exception:
                pass


class ValetEventHandler(UI.IExternalEventHandler):
    """Runs queued jobs inside Revit's API context. The window queues a job
    and raises the event; Revit calls Execute when it is ready.

    Revit runs no add-in code while you edit a group (or sketch, or another
    edit mode), so jobs wait until you finish. Each job is (job, queued at,
    max age): reads have no max age and run late, but a place or select
    request that's too old is dropped, so nothing starts placing by surprise
    when you finish the group."""
    def __init__(self, window):
        self.window = window
        self.jobs = []

    def Execute(self, uiapp):
        jobs, self.jobs = self.jobs, []
        self.window.revit_answered()
        now = time.time()
        for job, queued_at, max_age in jobs:
            if vm.is_stale(queued_at, now, max_age):
                self.window.set_action_status(
                    u"Skipped a request made while Revit was busy. Try it again now.")
                continue
            try:
                job(uiapp)
            except Exception as ex:
                try:
                    self.window.set_action_status(u"Error: {}".format(ex))
                except Exception:
                    pass

    def GetName(self):
        return "Valet Lite"


# ---------------------------------------------------------------------------
# Thumbnails (decoded on a background thread, newest requests first)
# ---------------------------------------------------------------------------
def load_bitmap(path, width):
    if not path or not os.path.isfile(path):
        return None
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


class ThumbLoader(object):
    MAX_PENDING = 400     # drop requests for tiles scrolled far away
    MAX_LOADED = 2500     # keep memory bounded on huge libraries

    def __init__(self, dispatcher):
        self.dispatcher = dispatcher
        self.lock = threading.Lock()
        self.pending = []
        self.wake = threading.Event()
        self.loaded = collections.deque()
        self.decode_width = TILE_SIZE
        self.alive = True
        t = threading.Thread(target=self._run)
        t.daemon = True
        t.start()

    def request(self, item):
        with self.lock:
            self.pending.append(item)
            if len(self.pending) > self.MAX_PENDING:
                self.pending.pop(0)._requested = False
        self.wake.set()

    def stop(self):
        self.alive = False
        self.wake.set()

    def _deliver_later(self, item, bmp):
        def call():
            self._deliver(item, bmp)
        return Action(call)

    def _run(self):
        while self.alive:
            try:
                self.wake.wait(1.0)
                with self.lock:
                    item = self.pending.pop() if self.pending else None
                    if item is None:
                        self.wake.clear()
                if item is None or not self.alive:
                    continue
                bmp = load_bitmap(item.rec.get("thumb"), self.decode_width)
                if bmp is not None:
                    self.dispatcher.BeginInvoke(self._deliver_later(item, bmp))
            except Exception:
                pass

    def reload_all(self):   # UI thread: thumbnails are re-decoded at the new size
        with self.lock:
            self.pending = []
        while self.loaded:
            it = self.loaded.popleft()
            it.drop_thumb()
            it.OnPropertyChanged("thumb")   # visible tiles ask for a fresh one

    def _deliver(self, item, bmp):   # UI thread
        if not self.alive:
            return
        item.set_thumb(bmp)
        self.loaded.append(item)
        while len(self.loaded) > self.MAX_LOADED:
            self.loaded.popleft().drop_thumb()


# ---------------------------------------------------------------------------
# UI data objects
# ---------------------------------------------------------------------------
try:
    from pyrevit.forms import Reactive as _NotifyBase
except Exception:
    import pyevent

    class _NotifyBase(INotifyPropertyChanged):
        def __init__(self):
            self._pc, self._pc_call = pyevent.make_event()

        def add_PropertyChanged(self, handler):
            self._pc += handler

        def remove_PropertyChanged(self, handler):
            self._pc -= handler

        def OnPropertyChanged(self, name):
            if self._pc_call:
                self._pc_call(self, PropertyChangedEventArgs(name))


def _brush(hexstr):
    b = SolidColorBrush(ColorConverter.ConvertFromString(hexstr))
    b.Freeze()
    return b


CLEAR = _brush("#00FFFFFF")   # transparent but still clickable

# ---------------------------------------------------------------------------
# Light / dark theme. Every colour in the windows comes from one of these
# palettes (the XAML refers to them by name, e.g. {DynamicResource Fg}).
# ---------------------------------------------------------------------------
THEMES = ["Match Revit", "Match Windows", "Light", "Dark"]

PALETTES = {
    "light": {
        "WinBg": "#FFFFFF", "Fg": "#1E1E1E", "SubFg": "#555555",
        "PanelBorder": "#DDDDDD", "ThumbBg": "#FFFFFF", "ThumbBorder": "#E0E0E0",
        "CtrlBg": "#FFFFFF", "CtrlBorder": "#ABADB3", "CtrlHover": "#E5F1FB",
        "BtnBg": "#F0F0F0", "BtnBorder": "#ADADAD", "BtnPressed": "#CCE4F7",
        "ListSel": "#CCE4F7", "ScrollThumb": "#C2C2C2",
        "SelBg": "#DCEBFA", "SelBorder": "#2B7BD6",
    },
    "dark": {
        "WinBg": "#2B2F36", "Fg": "#E6E6E6", "SubFg": "#A8ADB4",
        "PanelBorder": "#454B55", "ThumbBg": "#FFFFFF", "ThumbBorder": "#555C66",
        "CtrlBg": "#353A42", "CtrlBorder": "#555C66", "CtrlHover": "#46505C",
        "BtnBg": "#3A4049", "BtnBorder": "#555C66", "BtnPressed": "#2F4A66",
        "ListSel": "#2F4A66", "ScrollThumb": "#5A616B",
        "SelBg": "#2F4A66", "SelBorder": "#4C9BEF",
    },
}

# The house tagline magenta (docs/ui-standards.md); the only magenta here.
for _name in PALETTES:
    PALETTES[_name]["Tagline"] = house.MAGENTA[_name]

_BRUSHES = {}   # palette name -> {key: brush}
CURRENT = {"palette": "light"}


def get_mode_key():
    """The key that switches to "This model" ("/" unless changed in Settings)."""
    return vm.clean_mode_key(cfg.get_option("model_key", "") or "")


def set_mode_key(key):
    cfg.model_key = key
    save_cfg()


def get_theme():
    t = cfg.get_option("theme", "") or "Match Revit"
    return t if t in THEMES else "Match Revit"


def set_theme(t):
    cfg.theme = t
    save_cfg()


def revit_is_dark():
    try:   # Revit 2024 and newer
        return UI.UIThemeManager.CurrentTheme == UI.UITheme.Dark
    except Exception:
        return False


def windows_is_dark():
    try:   # the "Choose your default app mode" setting in Windows
        try:
            clr.AddReference("Microsoft.Win32.Registry")   # separate assembly on .NET 8 (Revit 2025+)
        except Exception:
            pass
        from Microsoft.Win32 import Registry
        v = Registry.GetValue(r"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                              "AppsUseLightTheme", 1)
        return v is not None and int(v) == 0
    except Exception:
        return False


def resolve_palette(theme=None):
    theme = theme or get_theme()
    if theme == "Dark":
        dark = True
    elif theme == "Light":
        dark = False
    elif theme == "Match Windows":
        dark = windows_is_dark()
    else:
        dark = revit_is_dark()
    return "dark" if dark else "light"


def brushes(name):
    if name not in _BRUSHES:
        _BRUSHES[name] = dict((k, _brush(v)) for k, v in PALETTES[name].items())
    return _BRUSHES[name]


def apply_theme(window, theme=None):
    """Push the palette into a window's resources; the XAML picks it up live."""
    name = resolve_palette(theme)
    CURRENT["palette"] = name
    for k, b in brushes(name).items():
        window.Resources[k] = b
    return name


# Shared control styles so buttons, dropdowns, text boxes, lists and
# scrollbars follow the palette (the stock Windows ones stay light grey).
THEME_STYLES = """
    <Style TargetType="TextBox">
      <Setter Property="Background" Value="{DynamicResource CtrlBg}"/>
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource CtrlBorder}"/>
      <Setter Property="CaretBrush" Value="{DynamicResource Fg}"/>
    </Style>
    <Style TargetType="Button">
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="Height" Value="26"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="Button">
            <Border x:Name="bd" Background="{DynamicResource BtnBg}" BorderBrush="{DynamicResource BtnBorder}"
                    BorderThickness="1" CornerRadius="3">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center" Margin="6,0"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="bd" Property="Background" Value="{DynamicResource CtrlHover}"/>
              </Trigger>
              <Trigger Property="IsPressed" Value="True">
                <Setter TargetName="bd" Property="Background" Value="{DynamicResource BtnPressed}"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="ComboBox">
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="Height" Value="26"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ComboBox">
            <Grid>
              <ToggleButton Focusable="False" ClickMode="Press"
                            IsChecked="{Binding IsDropDownOpen, Mode=TwoWay, RelativeSource={RelativeSource TemplatedParent}}">
                <ToggleButton.Template>
                  <ControlTemplate TargetType="ToggleButton">
                    <Border x:Name="bd" Background="{DynamicResource CtrlBg}" BorderBrush="{DynamicResource CtrlBorder}"
                            BorderThickness="1" CornerRadius="3">
                      <Path HorizontalAlignment="Right" VerticalAlignment="Center" Margin="0,0,8,0"
                            Data="M 0 0 L 4 4 L 8 0 Z" Fill="{DynamicResource Fg}"/>
                    </Border>
                    <ControlTemplate.Triggers>
                      <Trigger Property="IsMouseOver" Value="True">
                        <Setter TargetName="bd" Property="Background" Value="{DynamicResource CtrlHover}"/>
                      </Trigger>
                    </ControlTemplate.Triggers>
                  </ControlTemplate>
                </ToggleButton.Template>
              </ToggleButton>
              <ContentPresenter IsHitTestVisible="False" Margin="8,0,24,0" VerticalAlignment="Center"
                                Content="{TemplateBinding SelectionBoxItem}"
                                ContentTemplate="{TemplateBinding SelectionBoxItemTemplate}"/>
              <Popup IsOpen="{TemplateBinding IsDropDownOpen}" Placement="Bottom" AllowsTransparency="True"
                     Focusable="False" PopupAnimation="Slide">
                <Border Background="{DynamicResource CtrlBg}" BorderBrush="{DynamicResource CtrlBorder}" BorderThickness="1"
                        MinWidth="{Binding ActualWidth, RelativeSource={RelativeSource TemplatedParent}}" MaxHeight="400">
                  <ScrollViewer><ItemsPresenter/></ScrollViewer>
                </Border>
              </Popup>
            </Grid>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="ComboBoxItem">
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ComboBoxItem">
            <Border x:Name="bd" Background="Transparent" Padding="8,4">
              <ContentPresenter/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsHighlighted" Value="True">
                <Setter TargetName="bd" Property="Background" Value="{DynamicResource ListSel}"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style x:Key="PlainList" TargetType="ListBox">
      <Setter Property="Background" Value="{DynamicResource CtrlBg}"/>
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource CtrlBorder}"/>
    </Style>
    <Style x:Key="PlainItem" TargetType="ListBoxItem">
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ListBoxItem">
            <Border x:Name="bd" Background="Transparent" Padding="4,2">
              <ContentPresenter/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="bd" Property="Background" Value="{DynamicResource CtrlHover}"/>
              </Trigger>
              <Trigger Property="IsSelected" Value="True">
                <Setter TargetName="bd" Property="Background" Value="{DynamicResource ListSel}"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style TargetType="ScrollBar">
      <Setter Property="Background" Value="Transparent"/>
      <Setter Property="Width" Value="12"/>
      <Setter Property="MinWidth" Value="12"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ScrollBar">
            <Grid Background="{TemplateBinding Background}">
              <Track x:Name="PART_Track" IsDirectionReversed="True" Orientation="{TemplateBinding Orientation}">
                <Track.Thumb>
                  <Thumb>
                    <Thumb.Template>
                      <ControlTemplate TargetType="Thumb">
                        <Border Background="{DynamicResource ScrollThumb}" CornerRadius="4" Margin="2"/>
                      </ControlTemplate>
                    </Thumb.Template>
                  </Thumb>
                </Track.Thumb>
              </Track>
            </Grid>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
      <Style.Triggers>
        <Trigger Property="Orientation" Value="Horizontal">
          <Setter Property="Width" Value="Auto"/>
          <Setter Property="MinWidth" Value="0"/>
          <Setter Property="Height" Value="12"/>
          <Setter Property="MinHeight" Value="12"/>
          <Setter Property="Template">
            <Setter.Value>
              <ControlTemplate TargetType="ScrollBar">
                <Grid Background="{TemplateBinding Background}">
                  <Track x:Name="PART_Track" IsDirectionReversed="False" Orientation="{TemplateBinding Orientation}">
                    <Track.Thumb>
                      <Thumb>
                        <Thumb.Template>
                          <ControlTemplate TargetType="Thumb">
                            <Border Background="{DynamicResource ScrollThumb}" CornerRadius="4" Margin="2"/>
                          </ControlTemplate>
                        </Thumb.Template>
                      </Thumb>
                    </Track.Thumb>
                  </Track>
                </Grid>
              </ControlTemplate>
            </Setter.Value>
          </Setter>
        </Trigger>
      </Style.Triggers>
    </Style>
    <Style TargetType="CheckBox">
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="VerticalContentAlignment" Value="Center"/>
    </Style>
    <Style TargetType="TreeView">
      <Setter Property="Background" Value="{DynamicResource CtrlBg}"/>
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="BorderBrush" Value="{DynamicResource CtrlBorder}"/>
      <Setter Property="Padding" Value="4"/>
    </Style>
    <Style TargetType="TreeViewItem">
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="TreeViewItem">
            <StackPanel>
              <DockPanel Margin="0,1">
                <ToggleButton x:Name="Expander" DockPanel.Dock="Left" Width="16" Height="16"
                              Focusable="False" ClickMode="Press"
                              IsChecked="{Binding IsExpanded, RelativeSource={RelativeSource TemplatedParent}}">
                  <ToggleButton.Template>
                    <ControlTemplate TargetType="ToggleButton">
                      <Border Background="Transparent">
                        <Path x:Name="Arrow" Data="M 5 3 L 10 8 L 5 13 Z" Fill="{DynamicResource SubFg}"
                              HorizontalAlignment="Center" VerticalAlignment="Center"/>
                      </Border>
                      <ControlTemplate.Triggers>
                        <Trigger Property="IsChecked" Value="True">
                          <Setter TargetName="Arrow" Property="Data" Value="M 3 5 L 13 5 L 8 10 Z"/>
                        </Trigger>
                      </ControlTemplate.Triggers>
                    </ControlTemplate>
                  </ToggleButton.Template>
                </ToggleButton>
                <ContentPresenter ContentSource="Header" VerticalAlignment="Center"/>
              </DockPanel>
              <ItemsPresenter x:Name="ItemsHost" Margin="16,0,0,0" Visibility="Collapsed"/>
            </StackPanel>
            <ControlTemplate.Triggers>
              <Trigger Property="IsExpanded" Value="True">
                <Setter TargetName="ItemsHost" Property="Visibility" Value="Visible"/>
              </Trigger>
              <Trigger Property="HasItems" Value="False">
                <Setter TargetName="Expander" Property="Visibility" Value="Hidden"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
"""


class FamilyItem(_NotifyBase):
    def __init__(self, rec, lib, loader):
        _NotifyBase.__init__(self)
        self.rec = rec
        self.lib = lib
        self.loader = loader
        self._thumb = None
        self._requested = False
        self._selected = False
        self.sort_key = rec["name"].lower()
        self.haystack = u" ".join([rec.get("name", ""), rec.get("category", ""),
                                   rec.get("folder", ""), rec.get("omniclass", ""),
                                   u" ".join(rec.get("types", []))]).lower()

    @property
    def name(self):
        return self.rec["name"]

    @property
    def category(self):
        return self.rec.get("category") or "Uncategorized"

    @property
    def tooltip(self):
        return u"{}\n{}\n{}".format(self.name, self.category, self.rec.get("folder") or lib_display(self.lib))

    @property
    def thumb(self):
        if self._thumb is None and not self._requested and self.rec.get("thumb"):
            self._requested = True
            self.loader.request(self)
        return self._thumb

    def set_thumb(self, bmp):
        self._thumb = bmp
        self.OnPropertyChanged("thumb")

    def drop_thumb(self):
        self._thumb = None
        self._requested = False

    @property
    def bg(self):
        return brushes(CURRENT["palette"])["SelBg"] if self._selected else CLEAR

    @property
    def border(self):
        return brushes(CURRENT["palette"])["SelBorder"] if self._selected else CLEAR

    def set_selected(self, value):
        self._selected = value
        self.OnPropertyChanged("bg")
        self.OnPropertyChanged("border")


class TypeEntry(object):
    """One row of the types list. The list shows `label` (the name, plus how
    many are placed for a family in the model); actions use `name`."""
    def __init__(self, name, count=None):
        self.name = name
        self._label = vm.type_label(name, count)

    @property
    def label(self):
        return self._label


class TileRow(object):
    """One row of tiles. The browser virtualizes rows, so only rows on (or just
    off) screen get built."""
    def __init__(self, tiles):
        self._tiles = tiles

    @property
    def tiles(self):
        return self._tiles


def chunk_rows(items, cols):
    cols = max(1, cols)
    return [items[i:i + cols] for i in range(0, len(items), cols)]


def _find_scrollviewer(el):
    if isinstance(el, ScrollViewer):
        return el
    for i in range(VisualTreeHelper.GetChildrenCount(el)):
        hit = _find_scrollviewer(VisualTreeHelper.GetChild(el, i))
        if hit is not None:
            return hit
    return None


# ---------------------------------------------------------------------------
# Main window (modeless)
# ---------------------------------------------------------------------------
MAIN_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Valet Lite" Width="1150" Height="760" MinWidth="760" MinHeight="480"
        WindowStartupLocation="CenterScreen" ShowInTaskbar="False"
        Background="{DynamicResource WinBg}" Foreground="{DynamicResource Fg}">
  <Window.Resources>
<!--THEME_STYLES-->
    <Style x:Key="RowItem" TargetType="ListBoxItem">
      <Setter Property="Focusable" Value="False"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ListBoxItem"><ContentPresenter/></ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
    <Style x:Key="ModeToggle" TargetType="ToggleButton">
      <Setter Property="Foreground" Value="{DynamicResource Fg}"/>
      <Setter Property="Height" Value="26"/>
      <Setter Property="Focusable" Value="False"/>
      <Setter Property="Template">
        <Setter.Value>
          <ControlTemplate TargetType="ToggleButton">
            <Border x:Name="bd" Background="{DynamicResource BtnBg}" BorderBrush="{DynamicResource BtnBorder}"
                    BorderThickness="1" CornerRadius="3">
              <ContentPresenter HorizontalAlignment="Center" VerticalAlignment="Center" Margin="6,0"/>
            </Border>
            <ControlTemplate.Triggers>
              <Trigger Property="IsMouseOver" Value="True">
                <Setter TargetName="bd" Property="Background" Value="{DynamicResource CtrlHover}"/>
              </Trigger>
              <Trigger Property="IsChecked" Value="True">
                <Setter TargetName="bd" Property="Background" Value="{DynamicResource SelBg}"/>
                <Setter TargetName="bd" Property="BorderBrush" Value="{DynamicResource SelBorder}"/>
              </Trigger>
            </ControlTemplate.Triggers>
          </ControlTemplate>
        </Setter.Value>
      </Setter>
    </Style>
  </Window.Resources>
  <Grid Margin="10">
    <Grid.RowDefinitions>
      <RowDefinition Height="Auto"/>
      <RowDefinition Height="*"/>
      <RowDefinition Height="Auto"/>
    </Grid.RowDefinitions>

    <DockPanel Grid.Row="0" Margin="0,0,0,8">
      <Button DockPanel.Dock="Right" Content="Settings..." Width="90" Margin="6,0,0,0" Click="libraries_click"/>
      <ComboBox x:Name="lib_cb" DockPanel.Dock="Right" Width="200" Margin="6,0,0,0" SelectionChanged="lib_changed"/>
      <ComboBox x:Name="cat_cb" DockPanel.Dock="Right" Width="200" Margin="6,0,0,0" SelectionChanged="filter_changed"/>
      <ToggleButton x:Name="model_tg" DockPanel.Dock="Right" Content="This model" Width="90" Margin="6,0,0,0"
                    Style="{StaticResource ModeToggle}" Click="model_toggle_click"
/>
      <TextBlock Text="Search:" VerticalAlignment="Center" Margin="0,0,6,0"/>
      <Grid>
        <TextBox x:Name="search_tb" TextChanged="search_changed" KeyDown="search_keydown"
                 VerticalContentAlignment="Center" Height="26"
                 ToolTip="Matches name, category, folder, OmniClass and type names. Esc clears; Enter loads and places."/>
        <TextBlock x:Name="search_hint" Margin="6,0,0,0"
                   VerticalAlignment="Center" IsHitTestVisible="False" Foreground="{DynamicResource SubFg}"/>
      </Grid>
    </DockPanel>

    <Grid Grid.Row="1">
      <Grid.ColumnDefinitions>
        <ColumnDefinition Width="*"/>
        <ColumnDefinition Width="300"/>
      </Grid.ColumnDefinitions>

      <ListBox x:Name="grid_lb" ItemContainerStyle="{StaticResource RowItem}"
               Background="{DynamicResource WinBg}" BorderBrush="{DynamicResource PanelBorder}"
               VirtualizingPanel.IsVirtualizing="True"
               VirtualizingPanel.VirtualizationMode="Recycling"
               VirtualizingPanel.ScrollUnit="Pixel"
               VirtualizingPanel.CacheLengthUnit="Page"
               VirtualizingPanel.CacheLength="1,1"
               ScrollViewer.CanContentScroll="True"
               ScrollViewer.HorizontalScrollBarVisibility="Disabled"
               PreviewMouseLeftButtonDown="grid_mouse_down"
               PreviewMouseMove="grid_mouse_move"
               SizeChanged="grid_resized">
        <ListBox.ItemTemplate>
          <DataTemplate>
            <ItemsControl ItemsSource="{Binding tiles}" Focusable="False">
              <ItemsControl.ItemsPanel>
                <ItemsPanelTemplate><StackPanel Orientation="Horizontal"/></ItemsPanelTemplate>
              </ItemsControl.ItemsPanel>
              <ItemsControl.ItemTemplate>
                <DataTemplate>
                  <Border Width="{DynamicResource TileW}" Height="{DynamicResource TileH}" Margin="3" Padding="4" CornerRadius="4" BorderThickness="2"
                          Background="{Binding bg}" BorderBrush="{Binding border}" ToolTip="{Binding tooltip}">
                    <StackPanel>
                      <Border Width="{DynamicResource TileImg}" Height="{DynamicResource TileImg}" Background="{DynamicResource ThumbBg}" BorderBrush="{DynamicResource ThumbBorder}" BorderThickness="1">
                        <Image Source="{Binding thumb}" Stretch="Uniform" Margin="3"/>
                      </Border>
                      <TextBlock Text="{Binding name}" TextWrapping="Wrap" TextAlignment="Center"
                                 TextTrimming="CharacterEllipsis" FontSize="11" MaxHeight="30" Margin="0,4,0,0"
                                 Foreground="{DynamicResource Fg}"/>
                    </StackPanel>
                  </Border>
                </DataTemplate>
              </ItemsControl.ItemTemplate>
            </ItemsControl>
          </DataTemplate>
        </ListBox.ItemTemplate>
      </ListBox>
      <!-- No blank grid (docs/ux-standards.md section 5): why it's empty and what to do -->
      <TextBlock x:Name="empty_tb" Margin="24" TextWrapping="Wrap" TextAlignment="Center"
                 HorizontalAlignment="Center" VerticalAlignment="Center" MaxWidth="420"
                 Foreground="{DynamicResource SubFg}" IsHitTestVisible="False" Visibility="Collapsed"/>

      <Border Grid.Column="1" Margin="10,0,0,0" BorderBrush="{DynamicResource PanelBorder}" BorderThickness="1" Padding="10">
        <DockPanel>
          <StackPanel DockPanel.Dock="Top">
            <Border Height="200" Background="{DynamicResource ThumbBg}" Cursor="Hand"
                    ToolTip="Drag into a view to place the picked types"
                    PreviewMouseLeftButtonDown="detail_mouse_down" PreviewMouseMove="detail_mouse_move">
              <Image x:Name="detail_img" Stretch="Uniform"/>
            </Border>
            <TextBlock x:Name="detail_name" FontWeight="Bold" FontSize="14" TextWrapping="Wrap" Margin="0,8,0,2"
                       Text="Pick a family"/>
            <TextBlock x:Name="detail_meta" TextWrapping="Wrap" Foreground="{DynamicResource SubFg}"
                       Text="Click a tile to see its types. Pick the types you want, then drag the tile (or this picture) into a view."/>
            <TextBlock Text="Types (Ctrl / Shift to pick several):" Margin="0,10,0,4"/>
          </StackPanel>
          <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,8,0,0">
            <Button x:Name="reveal_btn" Content="Show in folder" Width="100" Margin="0,0,6,0" Click="reveal_click"
                    ToolTip="Open the family's folder in Explorer"/>
            <Button x:Name="load_btn" Content="Load" Width="60" Margin="0,0,6,0" Click="load_click"
                    ToolTip="Load the picked types without placing"/>
            <Button x:Name="place_btn" Content="Load + Place" Width="100" Click="place_click"
                    ToolTip="Load the picked types and start placing the first one (Enter)"/>
          </StackPanel>
          <ListBox x:Name="types_lb" SelectionMode="Extended" Style="{StaticResource PlainList}" DisplayMemberPath="label"
                   ItemContainerStyle="{StaticResource PlainItem}"/>
        </DockPanel>
      </Border>
    </Grid>

    <DockPanel Grid.Row="2" Margin="0,8,0,0">
      <!-- House tagline, bottom-right (docs/ui-standards.md section 4) -->
      <TextBlock DockPanel.Dock="Right" Text="Fly Low, Be Cool" FontSize="10" Margin="16,0,0,0"
                 Foreground="{DynamicResource Tagline}" VerticalAlignment="Bottom" IsHitTestVisible="False"/>
      <StackPanel DockPanel.Dock="Right" Orientation="Horizontal" Margin="10,0,0,0">
        <TextBlock Text="Size" VerticalAlignment="Center" Margin="0,0,6,0" Foreground="{DynamicResource SubFg}"/>
        <Slider x:Name="size_sl" Width="140" Minimum="64" Maximum="256" SmallChange="8" LargeChange="32"
                VerticalAlignment="Center" ValueChanged="size_changed" ToolTip="Thumbnail size"/>
      </StackPanel>
      <!-- Keyboard hint and "?" list, bottom-left (docs/ui-standards.md section 5) -->
      <TextBlock x:Name="hint_tb" DockPanel.Dock="Left" VerticalAlignment="Center" Foreground="{DynamicResource SubFg}"/>
      <TextBlock x:Name="keys_tb" DockPanel.Dock="Left" Text="?" FontWeight="Bold" Margin="6,0,14,0" Cursor="Help"
                 VerticalAlignment="Center" Foreground="{DynamicResource SubFg}" ToolTipService.ShowDuration="60000"/>
      <TextBlock x:Name="status_tb" VerticalAlignment="Center" Foreground="{DynamicResource SubFg}" TextTrimming="CharacterEllipsis"/>
    </DockPanel>
  </Grid>
</Window>
"""


class ValetWindow(forms.WPFWindow):
    def __init__(self, uiapp):
        forms.WPFWindow.__init__(self, MAIN_XAML.replace("<!--THEME_STYLES-->", THEME_STYLES),
                                 literal_string=True, handle_esc=False)
        self.uiapp = uiapp
        self.Title = u"Valet Lite  v" + VERSION
        apply_theme(self)
        self.tile_size = self._saved_tile_size()
        self._set_tile_resources(self.tile_size)
        self.handler = ValetEventHandler(self)
        self.ext_event = UI.ExternalEvent.Create(self.handler)   # created in API context
        self._closed = False
        self._ready = False
        self.libs = []
        self.lib_items = {}
        self.shown = []
        self.selected = None
        self.current_uses_catalog = False
        self._drag_item = None
        self._drag_start = None
        self._drag_from = None
        self._cols = 0
        self._pending_keep = True
        self._sv = None
        self.filter_status = ""
        self.scan_status = ""
        self.action_status = ""
        self.model_mode = False      # "This model": browse families loaded in the active model
        self.mode_key = get_mode_key()
        self.model_items = []
        self.model_doc = u""
        self._model_thumbs = {}      # thumbnail path -> saved path ("" = no preview), this Revit session
        self._thumb_queue = []
        self._collect_pending = False
        self.loader = ThumbLoader(self.Dispatcher)
        self.scanner = None
        self.timer = DispatcherTimer()
        self.timer.Interval = TimeSpan.FromMilliseconds(250)
        self.timer.Tick += self._timer_tick
        self.size_timer = DispatcherTimer()   # re-decode thumbnails once the slider settles
        self.size_timer.Interval = TimeSpan.FromMilliseconds(350)
        self.size_timer.Tick += self._size_settled
        self.busy_timer = DispatcherTimer()   # Revit not answering (editing a group)
        self.busy_timer.Interval = TimeSpan.FromSeconds(vm.BUSY_AFTER_S)
        self.busy_timer.Tick += self._busy_tick
        self.loader.decode_width = self.tile_size
        self.size_sl.Value = self.tile_size
        self.Closed += self._on_closed
        self.PreviewTextInput += self._type_to_search
        self.PreviewKeyDown += self._window_keydown
        self.Activated += self._on_activated
        self.apply_mode_key()
        self._update_hint()
        self.restore_geometry()
        self.load_libraries()
        self._ready = True
        self.apply_filter(False)
        self.search_tb.Focus()

    # threading helpers -------------------------------------------------
    def post(self, fn, *args):
        """Run fn(*args) on the UI thread (safe to call from any thread)."""
        if self._closed:
            return

        def call():
            if not self._closed:
                fn(*args)
        try:
            self.Dispatcher.BeginInvoke(Action(call))
        except Exception:
            pass

    def run_in_revit(self, job, max_age=None):
        """Queue job(uiapp) for Revit's API context. max_age (seconds): drop
        it if Revit can't run it by then (place and select; see
        ValetEventHandler)."""
        self.handler.jobs.append((job, time.time(), max_age))
        self.ext_event.Raise()
        if not self.busy_timer.IsEnabled:
            self.busy_timer.Start()

    def _busy_tick(self, sender, args):
        """Revit hasn't run the queued jobs yet: most likely a group is being
        edited. Say so instead of showing an empty list."""
        self.busy_timer.Stop()
        if self.handler.jobs:
            self.set_action_status(vm.BUSY_TEXT)

    def revit_answered(self):
        self.busy_timer.Stop()
        if self.action_status == vm.BUSY_TEXT:
            self.set_action_status(u"")

    # libraries / data --------------------------------------------------
    def load_libraries(self):
        if self.scanner:
            self.scanner.stop()
        self.libs = get_libraries()
        self.lib_items = {}
        known = {}
        filters = {}
        excluded = get_excluded()
        for lib in self.libs:
            filt = folder_filter(lib, excluded)
            filters[lib] = filt
            recs = read_index(lib)
            known[lib] = recs   # the scan drops skipped folders from the index
            self._merge(lib, [r for r in recs if not filt.hides(r["folder"])])
        self._refresh_lib_combo()
        self._refresh_categories()
        if self.libs:
            self.scanner = LibraryScanner(self, self.libs, known, filters)
        else:
            self.scan_status = 'No libraries yet. Click "Settings..." to add one.'
        self._update_status()

    def _merge(self, lib, recs):
        old = dict((it.rec["path"], it) for it in self.lib_items.get(lib, []))
        items = []
        for r in recs:
            it = old.get(r["path"])
            if it is None or it.rec is not r:   # new or changed family
                it = FamilyItem(r, lib, self.loader)
            items.append(it)
        items.sort(key=lambda i: i.sort_key)
        self.lib_items[lib] = items
        if self.selected is not None and self.selected.lib == lib and not self.model_mode:
            path = self.selected.rec["path"]
            match = [i for i in items if i.rec["path"] == path]
            self.selected = match[0] if match else None
            if self.selected is not None:
                self.selected.set_selected(True)

    def on_records(self, lib, recs):
        if lib not in self.libs:
            return
        self._merge(lib, recs)
        self._refresh_categories()
        self.schedule_filter(keep_scroll=True)

    def _refresh_lib_combo(self):
        was = self._ready
        self._ready = False
        idx = self.lib_cb.SelectedIndex
        self.lib_cb.ItemsSource = [ALL_LIBS] + [lib_display(l) for l in self.libs]
        self.lib_cb.SelectedIndex = idx if 0 <= idx <= len(self.libs) else 0
        self._ready = was

    def _selected_libs(self):
        li = self.lib_cb.SelectedIndex
        return self.libs if li <= 0 or li > len(self.libs) else [self.libs[li - 1]]

    def _source_lists(self):
        """The item lists being browsed: the model's families in "This model"
        mode, otherwise the libraries picked on the right."""
        if self.model_mode:
            return [self.model_items]
        return [self.lib_items.get(lib, []) for lib in self._selected_libs()]

    def _refresh_categories(self):
        """Only list categories that exist in what's being browsed."""
        cats = set()
        for items in self._source_lists():
            for it in items:
                cats.add(it.category)
        values = [ALL_CATS] + sorted(cats)
        cur = self.cat_cb.SelectedItem
        was = self._ready
        self._ready = False
        self.cat_cb.ItemsSource = values
        self.cat_cb.SelectedIndex = values.index(cur) if cur in values else 0
        self._ready = was

    # filtering / rows --------------------------------------------------
    def schedule_filter(self, keep_scroll=False):
        if self.timer.IsEnabled:
            self._pending_keep = self._pending_keep and keep_scroll
        else:
            self._pending_keep = keep_scroll
        self.timer.Stop()
        self.timer.Start()

    def _timer_tick(self, sender, args):
        self.timer.Stop()
        self.apply_filter(self._pending_keep)

    def apply_filter(self, keep_scroll=False):
        terms = (self.search_tb.Text or u"").lower().split()
        cat = self.cat_cb.SelectedItem
        lists = self._source_lists()
        shown = []
        total = 0
        for items in lists:
            total += len(items)
            for it in items:
                if cat not in (None, ALL_CATS) and it.category != cat:
                    continue
                if terms and not all(t in it.haystack for t in terms):
                    continue
                shown.append(it)
        if terms:
            # Whole-word name matches first ("Gate - Fence" before
            # "Corrugated..."), A to Z within each tier (valet_model.rank_key).
            shown.sort(key=lambda i: vm.rank_key(terms, i.sort_key))
        elif len(lists) > 1:
            shown.sort(key=lambda i: i.sort_key)
        self.shown = shown
        self._rebuild_rows(keep_scroll)
        if shown:
            self.empty_tb.Visibility = Visibility.Collapsed
        else:
            self.empty_tb.Text = vm.empty_text(
                self.model_mode, total, bool(terms), cat not in (None, ALL_CATS),
                self.model_doc, self.mode_key)
            self.empty_tb.Visibility = Visibility.Visible
        if self.model_mode:
            self.filter_status = u"{:,} of {:,} families in {}".format(
                len(shown), total, self.model_doc or u"this model")
        else:
            self.filter_status = u"{:,} of {:,} families".format(len(shown), total)
        self._update_status()

    def _columns(self):
        w = self.grid_lb.ActualWidth
        if not w or w <= 0:
            w = max(400, self.Width - 340)
        return max(1, int((w - 26) // (self.tile_size + TILE_EXTRA_W)))

    def _rebuild_rows(self, keep_scroll):
        self._cols = self._columns()
        rows = [TileRow(r) for r in chunk_rows(self.shown, self._cols)]
        if self._sv is None:
            self._sv = _find_scrollviewer(self.grid_lb)
        sv = self._sv
        offset = sv.VerticalOffset if (keep_scroll and sv is not None) else 0
        self.grid_lb.ItemsSource = rows
        if sv is not None:
            def restore():
                sv.ScrollToVerticalOffset(offset)
            self.Dispatcher.BeginInvoke(DispatcherPriority.Loaded, Action(restore))

    # status ------------------------------------------------------------
    def _update_status(self):
        parts = [p for p in (self.filter_status, self.action_status, self.scan_status) if p]
        self.status_tb.Text = u"   |   ".join(parts)

    def set_scan_status(self, text):
        self.scan_status = text
        self._update_status()

    def set_action_status(self, text):
        self.action_status = text
        self._update_status()

    def scan_finished(self):
        self.set_scan_status(u"Libraries up to date")

    # events: search + filters ---------------------------------------------
    def search_changed(self, sender, args):
        self.search_hint.Visibility = Visibility.Collapsed if self.search_tb.Text else Visibility.Visible
        self._update_hint()
        if self._ready:
            self.schedule_filter(keep_scroll=False)

    def filter_changed(self, sender, args):
        if self._ready:
            self.apply_filter(False)

    def lib_changed(self, sender, args):
        if self._ready:
            self._refresh_categories()   # falls back to "All categories" if the old one isn't here
            self.apply_filter(False)

    # thumbnail size slider -------------------------------------------------
    def _saved_tile_size(self):
        try:
            v = int(float(cfg.get_option("tile_size", TILE_SIZE)))
        except Exception:
            v = TILE_SIZE
        return max(TILE_MIN, min(TILE_MAX, v))

    def _set_tile_resources(self, size):
        self.Resources["TileImg"] = float(size)
        self.Resources["TileW"] = float(size + TILE_EXTRA_W - 6)   # minus the 3px margin each side
        self.Resources["TileH"] = float(size + TILE_EXTRA_H)

    def size_changed(self, sender, args):
        if not getattr(self, "_ready", False):   # also fires while the window is still loading
            return
        size = int(round(self.size_sl.Value))
        if size == self.tile_size:
            return
        self.tile_size = size
        self._set_tile_resources(size)
        if self._columns() != self._cols:
            self.schedule_filter(keep_scroll=True)
        self.size_timer.Stop()
        self.size_timer.Start()

    def _size_settled(self, sender, args):
        self.size_timer.Stop()
        cfg.tile_size = str(self.tile_size)
        save_cfg()
        # sharper thumbnails when growing; smaller ones save memory when shrinking
        if self.tile_size != self.loader.decode_width:
            self.loader.decode_width = self.tile_size
            self.loader.reload_all()

    def _type_to_search(self, sender, args):
        """Typing while the window is active goes to the search box, unless
        the focus is already in a text box."""
        text = args.Text
        if not text or ord(text[0]) < 32:   # Enter, Esc, Backspace, Tab...
            return
        if vm.is_mode_key(text, self.mode_key):
            # "/" switches between the libraries and this model, from anywhere
            # (search box included). It's never typed, so the search stays.
            self.set_model_mode(not self.model_mode)
            self.search_tb.Focus()
            self.search_tb.CaretIndex = len(self.search_tb.Text or u"")
            args.Handled = True
            return
        if isinstance(Keyboard.FocusedElement, TextBox):
            return
        self.search_tb.Focus()
        self.search_tb.Text = (self.search_tb.Text or u"") + text
        self.search_tb.CaretIndex = len(self.search_tb.Text)
        args.Handled = True

    def _window_keydown(self, sender, args):
        """Esc anywhere clears the search; with no search it closes the
        window (docs/ux-standards.md section 4)."""
        if args.Key != Key.Escape:
            return
        if self.cat_cb.IsDropDownOpen or self.lib_cb.IsDropDownOpen:
            return   # Esc closes the open list first
        if self.search_tb.Text:
            self.search_tb.Text = ""
            self.search_tb.Focus()
        else:
            self.Close()
        args.Handled = True

    def search_keydown(self, sender, args):
        if args.Key == Key.Escape:
            self.search_tb.Text = ""
        elif args.Key == Key.Enter:
            self.place_click(None, None)

    def grid_resized(self, sender, args):
        if self._ready and self._columns() != self._cols:
            self.schedule_filter(keep_scroll=True)

    # events: tiles, selection, drag and drop -----------------------------
    def _item_at(self, args):
        dc = getattr(args.OriginalSource, "DataContext", None)
        return dc if isinstance(dc, FamilyItem) else None

    def grid_mouse_down(self, sender, args):
        it = self._item_at(args)
        if it is None:
            return
        self.select(it)
        if args.ClickCount == 2:
            self._drag_item = None
            self.place_click(None, None)
            args.Handled = True
            return
        self._drag_item = it
        self._drag_from = self.grid_lb
        self._drag_start = args.GetPosition(self.grid_lb)

    def grid_mouse_move(self, sender, args):
        self._maybe_drag(args)

    def detail_mouse_down(self, sender, args):   # the big image in the details panel
        if self.selected is None:
            return
        self._drag_item = self.selected
        self._drag_from = sender
        self._drag_start = args.GetPosition(sender)

    def detail_mouse_move(self, sender, args):
        self._maybe_drag(args)

    def _maybe_drag(self, args):
        """Start a drag once the mouse has moved far enough with the button held."""
        if self._drag_item is None:
            return
        if args.LeftButton != MouseButtonState.Pressed:
            self._drag_item = None
            return
        p = args.GetPosition(self._drag_from)
        if (abs(p.X - self._drag_start.X) < SystemParameters.MinimumHorizontalDragDistance * 2 and
                abs(p.Y - self._drag_start.Y) < SystemParameters.MinimumVerticalDragDistance * 2):
            return
        it = self._drag_item
        self._drag_item = None
        if it is not self.selected:
            self.select(it)
        types = self._picked_types()
        if self.current_uses_catalog and not types:
            self.set_action_status(u"This family has a type catalog. Pick at least one type, then drag.")
            return
        handler = TypeDropHandler(self, it.rec, types, self.current_uses_catalog)
        try:
            what = u", ".join(types) if types else u"all types"
            self.set_action_status(u"Dragging {} ({})...".format(it.name, what))
            # With a drop handler, Revit calls our code on drop instead of loading the whole file
            # (for a family in the model the path is "model:<UniqueId>"; the handler ignores it)
            UI.UIApplication.DoDragDrop(it.rec["path"], handler)
        except Exception as ex:
            self.set_action_status(u"Drag and drop failed: {}".format(ex))

    def select(self, it):
        if self.selected is it and self.types_lb.ItemsSource is not None:
            return   # already showing; keep the types the user picked
        if self.selected is not None:
            self.selected.set_selected(False)
        self.selected = it
        it.set_selected(True)
        rec = it.rec
        if rec.get("model"):
            self._show_model_family(it)
            return
        cat = catalog_path(rec["path"])
        types = read_catalog_types(cat) if cat else list(rec.get("types", []))
        self.current_uses_catalog = bool(cat)
        self.detail_img.Source = load_bitmap(rec.get("thumb"), 260)
        self.detail_name.Text = it.name
        meta = [u"Category: " + it.category]
        if rec.get("omniclass"):
            meta.append(u"OmniClass: " + rec["omniclass"])
        meta.append(u"Library: " + lib_display(it.lib))
        meta.append(u"Folder: " + (rec.get("folder") or u"(library root)"))
        meta.append(u"Type catalog: {} types".format(len(types)) if cat
                    else u"{} types in family".format(len(types)))
        self.detail_meta.Text = u"\n".join(meta)
        self.types_lb.ItemsSource = [TypeEntry(t) for t in types]
        if types:
            self.types_lb.SelectedIndex = 0

    def _show_model_family(self, it, keep_types=None):
        rec = it.rec
        data = rec["model"]
        self.current_uses_catalog = False
        self.detail_img.Source = load_bitmap(rec.get("thumb"), 260)
        self.detail_name.Text = it.name
        self.detail_meta.Text = u"\n".join([
            u"Category: " + it.category,
            u"In model: " + data.get("doc", u""),
            vm.family_summary(data.get("counts", {})),
        ])
        entries = [TypeEntry(t, data["counts"].get(t, 0)) for t in rec.get("types", [])]
        self.types_lb.ItemsSource = entries
        picked = [e for e in entries if keep_types and e.name in keep_types]
        if picked:
            for e in picked:
                self.types_lb.SelectedItems.Add(e)
        elif entries:
            self.types_lb.SelectedIndex = 0

    def _picked_types(self):
        return [e.name for e in self.types_lb.SelectedItems]

    def _clear_details(self):
        if self.selected is not None:
            self.selected.set_selected(False)
        self.selected = None
        self.types_lb.ItemsSource = None
        self.detail_img.Source = None
        self.detail_name.Text = u"Pick a family"
        self.detail_meta.Text = u"Click a tile to see its types."

    # "This model" mode -------------------------------------------------------
    def model_toggle_click(self, sender, args):
        self.set_model_mode(bool(self.model_tg.IsChecked))
        self.search_tb.Focus()

    def set_model_mode(self, on):
        self.model_tg.IsChecked = on
        if on == self.model_mode:
            return
        self.model_mode = on
        self._clear_details()
        self.lib_cb.IsEnabled = not on
        self.load_btn.Visibility = Visibility.Collapsed if on else Visibility.Visible
        self.place_btn.Content = u"Place" if on else u"Load + Place"
        self.place_btn.ToolTip = (u"Start placing the picked type (Enter)" if on else
                                  u"Load the picked types and start placing the first one (Enter)")
        self.reveal_btn.Content = u"Select placed" if on else u"Show in folder"
        self.reveal_btn.ToolTip = (u"Select every placed instance of the picked types (all types if none are picked)"
                                   if on else u"Open the family's folder in Explorer")
        self._update_mode_texts()
        if on:
            # the last list read stays up until Revit answers (it can't while
            # a group is being edited)
            self.refresh_model()
        self._refresh_categories()
        self.apply_filter(False)

    def _update_hint(self):
        if not self.model_mode:
            ctx = "library"
        else:
            ctx = "model_search" if self.search_tb.Text else "model"
        self.hint_tb.Text = vm.hint(ctx, self.mode_key)

    def apply_mode_key(self):
        """Read the mode key from settings and show it everywhere it's named
        (called at start and when Settings changes it)."""
        self.mode_key = get_mode_key()
        self.keys_tb.ToolTip = vm.shortcut_list(self.mode_key)
        self.model_tg.ToolTip = (u"Browse the families already loaded in the active model instead of "
                                 u"your libraries. Shortcut: {} (keeps the search; change it in Settings)."
                                 .format(self.mode_key))
        self._update_mode_texts()

    def _update_mode_texts(self):
        k = self.mode_key
        self.search_hint.Text = (u"Searching this model  ·  {} to go back".format(k) if self.model_mode
                                 else u"Type anywhere to search  ·  {} for this model".format(k))
        self._update_hint()

    def _on_activated(self, sender, args):
        # coming back from Revit: the model may have changed (placed, loaded,
        # another model made active), so re-read it
        if self._ready and self.model_mode:
            self.refresh_model()

    def refresh_model(self):
        if self._collect_pending:
            return
        self._collect_pending = True
        self.run_in_revit(self._collect_model_job)

    def _collect_model_job(self, uiapp):   # API context
        self._collect_pending = False
        if not self.model_mode:
            return
        uidoc = uiapp.ActiveUIDocument
        if uidoc is None or uidoc.Document.IsFamilyDocument:
            self.model_doc = u""
            self.model_items = []
            self.set_action_status(u"Open a project to browse its families.")
        else:
            doc = uidoc.Document
            self.model_doc = doc.Title
            recs = collect_model_records(doc)
            queue = []
            for r in recs:
                data = r["model"]
                path = model_thumb_path(doc.Title, data["thumb_uid"])
                if path in self._model_thumbs:
                    r["thumb"] = self._model_thumbs[path]
                else:
                    queue.append((r["path"], data["thumb_uid"], path))
            self._set_model_items(recs)
            self._thumb_queue = queue
            if queue:
                self.run_in_revit(self._thumb_job)
        self._refresh_categories()
        self.apply_filter(True)

    def _set_model_items(self, recs):
        keep = self._picked_types() if self.selected is not None else None
        old_path = self.selected.rec["path"] if self.selected is not None else None
        items = [FamilyItem(r, vm.MODEL_KEY, self.loader) for r in recs]
        items.sort(key=lambda i: i.sort_key)
        self.model_items = items
        self.selected = None
        for it in items:
            if it.rec["path"] == old_path:   # keep the open family (counts may have changed)
                self.selected = it
                it.set_selected(True)
                self._show_model_family(it, keep)
                break
        else:
            if old_path is not None:
                self._clear_details()

    THUMBS_PER_RUN = 15   # Revit stays responsive between batches

    def _thumb_job(self, uiapp):   # API context
        uidoc = uiapp.ActiveUIDocument
        if (not self.model_mode or uidoc is None or
                uidoc.Document.Title != self.model_doc):
            self._thumb_queue = []
            return
        doc = uidoc.Document
        batch, self._thumb_queue = self._thumb_queue[:self.THUMBS_PER_RUN], self._thumb_queue[self.THUMBS_PER_RUN:]
        by_path = dict((it.rec["path"], it) for it in self.model_items)
        for rec_path, type_uid, path in batch:
            try:
                saved = write_model_thumb(doc, type_uid, path)
            except Exception:
                saved = ""
            self._model_thumbs[path] = saved
            it = by_path.get(rec_path)
            if it is None or not saved:
                continue
            it.rec["thumb"] = saved
            it.drop_thumb()
            it.OnPropertyChanged("thumb")
            if it is self.selected:
                self.detail_img.Source = load_bitmap(saved, 260)
        if self._thumb_queue:
            self.run_in_revit(self._thumb_job)

    # events: actions ---------------------------------------------------
    def _selection(self):
        if self.selected is None:
            self.set_action_status(u"Pick a family first: click a tile.")
            return None
        types = self._picked_types()
        if self.current_uses_catalog and not types:
            self.set_action_status(u"This family has a type catalog. Pick at least one type in the list on the right.")
            return None
        return self.selected, types, self.current_uses_catalog

    def load_click(self, sender, args):
        if self.model_mode:
            return   # already loaded (the button is hidden in this mode)
        sel = self._selection()
        if sel:
            it, types, use_cat = sel
            self.set_action_status(u"Loading {}...".format(it.name))
            rec = it.rec
            self.run_in_revit(lambda uiapp: self._job(uiapp, rec, types, use_cat, False), vm.ACTION_MAX_AGE_S)

    def place_click(self, sender, args):
        sel = self._selection()
        if sel and sel[0].rec.get("model"):
            rec, types = sel[0].rec, sel[1]
            self.run_in_revit(lambda uiapp: self._place_model(uiapp, rec, types), vm.ACTION_MAX_AGE_S)
        elif sel:
            it, types, use_cat = sel
            self.set_action_status(u"Loading {}...".format(it.name))
            rec = it.rec
            self.run_in_revit(lambda uiapp: self._job(uiapp, rec, types, use_cat, True), vm.ACTION_MAX_AGE_S)

    def _job(self, uiapp, rec, types, use_cat, place):   # runs in Revit API context
        uidoc = uiapp.ActiveUIDocument
        if uidoc is None:
            self.set_action_status(u"Open a model first.")
            return
        self._job_doc(uidoc, rec, types, use_cat, place)

    def _job_doc(self, uidoc, rec, types, use_cat, place):   # API context (button or drop)
        doc = uidoc.Document
        try:
            what = load_family(doc, rec, types, use_cat)
        except Exception as ex:
            self.set_action_status(u"Couldn't load {}".format(rec["name"]))
            forms.alert(u"Unable to load {}. Check that the file opens in Revit and isn't from a "
                        u"newer version.\n\n{}".format(rec["name"], ex), title=u"Valet Lite")
            return
        if not place:
            self.set_action_status(u"Loaded {} ({}) into {}".format(rec["name"], what, doc.Title))
            return
        target = pick_symbol(doc, rec["name"], types)
        if target is None:
            self.set_action_status(u"{} has no types to place".format(rec["name"]))
            return
        self._start_placing(uidoc, doc, target, rec["name"], loaded=True)

    def _place_model(self, uiapp, rec, types):   # API context
        uidoc = uiapp.ActiveUIDocument
        if uidoc is None:
            self.set_action_status(u"Open a model first.")
            return
        self._place_model_doc(uidoc, rec, types)

    def _place_model_doc(self, uidoc, rec, types):   # API context (button or drop)
        doc = uidoc.Document
        target = model_symbol(doc, rec, types)
        if target is None:
            self.set_action_status(u"{} isn't in {}".format(rec["name"], doc.Title))
            return
        self._start_placing(uidoc, doc, target, rec["name"], loaded=False)

    def _select_placed(self, uiapp, rec, types):   # API context
        uidoc = uiapp.ActiveUIDocument
        if uidoc is None:
            return
        ids = model_instance_ids(uidoc.Document, rec, types)
        uidoc.Selection.SetElementIds(ids)
        what = u", ".join(types) if types else u"all types"
        self.set_action_status(u"Selected {:,} placed {} ({})".format(ids.Count, rec["name"], what))

    def _start_placing(self, uidoc, doc, target, fam_name, loaded):   # API context
        if not target.IsActive:
            with revit.Transaction("Valet Lite: activate type", doc=doc):
                target.Activate()
                doc.Regenerate()
        try:
            uidoc.PostRequestForElementTypePlacement(target)   # placement starts once this returns
            self.set_action_status(u"Placing {} : {}  (click in the view, Esc when done)".format(
                fam_name, symbol_name(target)))
        except Exception as ex:
            if loaded:
                self.set_action_status(u"Loaded {}, but can't place it here".format(fam_name))
                forms.alert(u"{} was loaded, but can't be placed in this view. Open a view where "
                            u"this category can be placed and try again.\n\n{}".format(fam_name, ex),
                            title=u"Valet Lite")
            else:
                self.set_action_status(u"Can't place {} here".format(fam_name))
                forms.alert(u"{} can't be placed in this view. Open a view where this category "
                            u"can be placed and try again.\n\n{}".format(fam_name, ex),
                            title=u"Valet Lite")

    def reveal_click(self, sender, args):
        if self.selected is not None and self.selected.rec.get("model"):
            rec, types = self.selected.rec, self._picked_types()
            self.run_in_revit(lambda uiapp: self._select_placed(uiapp, rec, types), vm.ACTION_MAX_AGE_S)
        elif self.selected is not None:
            Process.Start("explorer.exe", u'/select,"{}"'.format(self.selected.rec["path"]))

    def libraries_click(self, sender, args):
        dlg = SettingsWindow(self)
        dlg.show_dialog()
        if dlg.changed:
            self.reload_from_settings()

    def refresh_theme(self):
        apply_theme(self)
        if self.selected is not None:
            self.selected.set_selected(True)   # re-colour the highlighted tile

    def reload_from_settings(self):
        self.selected = None
        self.load_libraries()
        self.apply_filter(False)

    # window state ------------------------------------------------------
    def restore_geometry(self):
        """Reopen where it was closed (size and maximised state too), as
        long as that spot is on a connected monitor; else centred."""
        window_place.restore(self, cfg, "window", min_size=(600, 400))

    def _on_closed(self, sender, args):
        self._closed = True
        self.timer.Stop()
        self.size_timer.Stop()
        self.busy_timer.Stop()
        self.loader.stop()
        if self.scanner:
            self.scanner.stop()   # it saves its progress before exiting
        window_place.remember(self, cfg, "window")
        save_cfg()
        try:
            AppDomain.CurrentDomain.SetData(APPDOMAIN_KEY, None)
        except Exception:
            pass
        try:
            self.ext_event.Dispose()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Settings window (shift-click, or "Settings..." in the browser)
# ---------------------------------------------------------------------------
SETTINGS_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Valet Lite - Settings" Width="940" Height="580" MinWidth="700" MinHeight="420"
        WindowStartupLocation="CenterScreen" ShowInTaskbar="False"
        Background="{DynamicResource WinBg}" Foreground="{DynamicResource Fg}">
  <Window.Resources>
<!--THEME_STYLES-->
  </Window.Resources>
  <DockPanel Margin="10">
    <DockPanel DockPanel.Dock="Top" Margin="0,0,0,10">
      <TextBlock Text="Theme:" VerticalAlignment="Center" Margin="0,0,6,0"/>
      <ComboBox x:Name="theme_cb" Width="160" SelectionChanged="theme_changed"/>
      <TextBlock x:Name="theme_tb" VerticalAlignment="Center" Margin="10,0,0,0" Foreground="{DynamicResource SubFg}"/>
      <TextBlock Text="This model key:" VerticalAlignment="Center" Margin="24,0,6,0"/>
      <TextBox x:Name="key_tb" Width="34" Height="24" TextAlignment="Center" VerticalContentAlignment="Center"
               PreviewTextInput="key_typed" PreviewKeyDown="key_keydown"
               ToolTip="Click here and press the key that switches between your libraries and This model. Any symbol works (not letters, numbers or space)."/>
      <Button Content="Reset" Width="60" Margin="6,0,0,0" Click="key_reset"
              ToolTip="Back to the default key, /"/>
      <TextBlock/>
    </DockPanel>
    <TextBlock x:Name="status_tb" DockPanel.Dock="Bottom" Foreground="{DynamicResource SubFg}" Margin="0,6,0,0" TextWrapping="Wrap"/>
    <StackPanel DockPanel.Dock="Bottom" Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,8,0,0">
      <Button Content="Add folder..." Width="100" Margin="0,0,6,0" Click="add_click"/>
      <Button Content="Remove" Width="80" Margin="0,0,6,0" Click="remove_click"/>
      <Button Content="Rebuild index" Width="110" Margin="0,0,6,0" Click="rebuild_click"/>
      <Button Content="Close" Width="70" Click="close_click" IsCancel="True"/>
    </StackPanel>
    <Grid>
      <Grid.ColumnDefinitions>
        <ColumnDefinition Width="*"/>
        <ColumnDefinition Width="12"/>
        <ColumnDefinition Width="*"/>
      </Grid.ColumnDefinitions>
      <DockPanel Grid.Column="0">
        <TextBlock DockPanel.Dock="Top" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Libraries Valet Lite browses (subfolders included). Each keeps its own index; changes are picked up in the background whenever Valet Lite opens."/>
        <ListBox x:Name="libs_lb" Style="{StaticResource PlainList}" ItemContainerStyle="{StaticResource PlainItem}"
                 SelectionChanged="lib_selected"/>
      </DockPanel>
      <DockPanel Grid.Column="2">
        <TextBlock x:Name="tree_title" DockPanel.Dock="Top" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Pick a library to choose which of its folders to skip."/>
        <Grid DockPanel.Dock="Bottom" Margin="0,8,0,0">
          <Grid.ColumnDefinitions>
            <ColumnDefinition Width="Auto"/>
            <ColumnDefinition Width="*"/>
          </Grid.ColumnDefinitions>
          <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
          </Grid.RowDefinitions>
          <TextBlock Grid.Row="0" Text="Skip folders named:" VerticalAlignment="Center" Margin="0,0,8,4"/>
          <TextBox x:Name="named_tb" Grid.Row="0" Grid.Column="1" Height="24" Margin="0,0,0,4"
                   VerticalContentAlignment="Center" TextChanged="rules_typed" LostFocus="rules_commit"
                   ToolTip="Whole folder names, separated by commas. Example: Archive, Superseded"/>
          <TextBlock Grid.Row="1" Text="Skip folders containing:" VerticalAlignment="Center" Margin="0,0,8,4"/>
          <TextBox x:Name="containing_tb" Grid.Row="1" Grid.Column="1" Height="24" Margin="0,0,0,4"
                   VerticalContentAlignment="Center" TextChanged="rules_typed" LostFocus="rules_commit"
                   ToolTip="Text anywhere in a folder name, separated by commas. Example: old (skips _old and Old Families)"/>
          <TextBlock Grid.Row="2" Grid.ColumnSpan="2" TextWrapping="Wrap" Foreground="{DynamicResource SubFg}"
                     Text="Both rules apply to every library, at any depth, ignoring case. Skipped folders are never scanned."/>
        </Grid>
        <TreeView x:Name="folders_tv"/>
      </DockPanel>
    </Grid>
  </DockPanel>
</Window>
"""


class SettingsWindow(forms.WPFWindow):
    def __init__(self, main=None):
        forms.WPFWindow.__init__(self, SETTINGS_XAML.replace("<!--THEME_STYLES-->", THEME_STYLES),
                                 literal_string=True)
        self.Title = u"Valet Lite v{} - Settings".format(VERSION)
        self.main = main   # the browser window, if it is open
        self.libs = get_libraries()
        self.changed = False
        self._loading = True
        self._quiet = False      # set while code ticks the folder boxes
        self._tree_lib = None
        self.excluded = get_excluded()
        self.theme_cb.ItemsSource = THEMES
        self.theme_cb.SelectedItem = get_theme()
        self.named_tb.Text = get_rule_text("skip_named")
        self.containing_tb.Text = get_rule_text("skip_containing")
        self.key_tb.Text = get_mode_key()
        self._loading = False
        self._show_theme()
        self._refresh()
        if self.libs:
            self.libs_lb.SelectedIndex = 0
        self.Closing += self._on_closing

    def _show_theme(self):
        name = apply_theme(self)
        self.theme_tb.Text = u"(currently {})".format("dark" if name == "dark" else "light")

    def theme_changed(self, sender, args):
        if self._loading or not self.theme_cb.SelectedItem:
            return
        set_theme(str(self.theme_cb.SelectedItem))
        self._show_theme()
        if self.main is not None:
            try:
                self.main.refresh_theme()
            except Exception:
                pass

    def _refresh(self):
        self.libs_lb.ItemsSource = list(self.libs)

    # This model key -------------------------------------------------------
    def key_typed(self, sender, args):
        args.Handled = True   # the box only ever shows the chosen key
        self._set_key(args.Text)

    def key_keydown(self, sender, args):
        if args.Key in (Key.Back, Key.Delete):   # the key can be changed, not emptied
            args.Handled = True

    def key_reset(self, sender, args):
        self._set_key(vm.MODE_KEY)

    def _set_key(self, key):
        problem = vm.check_mode_key(key)
        if problem:
            self.status_tb.Text = problem
            return
        set_mode_key(key)
        self.key_tb.Text = key
        self.status_tb.Text = u"This model key is now {}".format(key)
        if self.main is not None:
            try:
                self.main.apply_mode_key()
            except Exception:
                pass

    # skipped folders ------------------------------------------------------
    def _filter(self):
        return folder_filter(self._tree_lib, self.excluded, self.named_tb.Text,
                             self.containing_tb.Text)

    def lib_selected(self, sender, args):
        self._build_tree(self.libs_lb.SelectedItem)

    def _build_tree(self, lib):
        self.folders_tv.Items.Clear()
        self._tree_lib = lib
        if not lib:
            self.tree_title.Text = u"Pick a library to choose which of its folders to skip."
            return
        self.tree_title.Text = (u"Folders in {}. Untick a folder to skip it and everything inside it."
                                .format(lib_display(lib)))
        try:
            subdirs = list_subdirs(lib)
        except Exception as ex:
            self.tree_title.Text = u"Can't open {}: {}".format(lib, ex)
            return
        for full, name in subdirs:
            self.folders_tv.Items.Add(self._make_item(full, name, name))
        self._sync()

    def _make_item(self, full, name, rel):
        """A folder row: a checkbox (ticked = browsed), children loaded when
        it's first expanded so big network libraries open quickly."""
        box = CheckBox()
        box.Content = name
        box.Tag = rel
        box.Checked += self._box_toggled
        box.Unchecked += self._box_toggled
        item = TreeViewItem()
        item.Header = box
        item.Tag = full
        item.Items.Add(u"Loading...")
        item.Expanded += self._item_expanded
        return item

    def _item_expanded(self, sender, args):
        item = args.OriginalSource   # Expanded bubbles up from nested items
        if not isinstance(item, TreeViewItem) or item.Items.Count != 1 or \
                isinstance(item.Items[0], TreeViewItem):
            return
        rel = item.Header.Tag
        item.Items.Clear()
        try:
            subdirs = list_subdirs(item.Tag)
        except Exception:
            subdirs = []
        for full, name in subdirs:
            item.Items.Add(self._make_item(full, name, rel + u"\\" + name))
        self._sync_items(item.Items, self._filter(), self._filter().hides(rel))

    def _sync(self):
        if self._tree_lib:
            self._sync_items(self.folders_tv.Items, self._filter(), False)

    def _sync_items(self, items, filt, parent_skipped):
        """Show each folder's state: ticked (browsed), unticked (skipped), or
        greyed when a name rule or a skipped parent decides it."""
        for item in items:
            if not isinstance(item, TreeViewItem):
                continue
            box = item.Header
            rel = box.Tag
            rule = filt.rule_for(rel.split(u"\\")[-1])
            ticked_off = norm_rel(rel) in filt.excluded
            skipped = parent_skipped or ticked_off or bool(rule)
            self._quiet = True
            try:
                box.IsChecked = not skipped
            finally:
                self._quiet = False
            box.IsEnabled = not (parent_skipped or rule)
            if rule:
                box.ToolTip = u"Skipped: the name {}.".format(rule)
            elif parent_skipped:
                box.ToolTip = u"Skipped with the folder above it."
            else:
                box.ToolTip = None
            self._sync_items(item.Items, filt, skipped)

    def _box_toggled(self, sender, args):
        if self._quiet or not self._tree_lib:
            return
        key = lib_key(self._tree_lib)
        rel = norm_rel(sender.Tag)
        folders = self.excluded.setdefault(key, set())
        if sender.IsChecked:
            folders.discard(rel)
        else:
            folders.add(rel)
        if not folders:
            del self.excluded[key]
        set_excluded(self.excluded)
        self.changed = True
        self._sync()
        n = len(self.excluded.get(key, ()))
        self.status_tb.Text = (u"{} folder(s) ticked off in {}. The browser updates when you close Settings."
                               .format(n, lib_display(self._tree_lib)))

    def rules_typed(self, sender, args):
        if not self._loading:
            self._sync()   # preview the rules in the tree as you type

    def rules_commit(self, sender=None, args=None):
        named, containing = self.named_tb.Text or u"", self.containing_tb.Text or u""
        if named != get_rule_text("skip_named") or containing != get_rule_text("skip_containing"):
            set_rule_text("skip_named", named)
            set_rule_text("skip_containing", containing)
            self.changed = True
            self.status_tb.Text = u"Folder rules saved. The browser updates when you close Settings."

    def _on_closing(self, sender, args):
        self.rules_commit()

    def add_click(self, sender, args):
        folder = forms.pick_folder(title="Add a family library folder")
        if folder and folder not in self.libs:
            self.libs.append(folder)
            set_libraries(self.libs)
            self.changed = True
            self._refresh()
            self.status_tb.Text = u"Added. Its index builds in the background the next time the browser loads."

    def remove_click(self, sender, args):
        sel = self.libs_lb.SelectedItem
        if sel:
            self.libs.remove(sel)
            set_libraries(self.libs)
            if self.excluded.pop(lib_key(sel), None) is not None:
                set_excluded(self.excluded)
            self.changed = True
            self._refresh()

    def rebuild_click(self, sender, args):
        sel = self.libs_lb.SelectedItem
        if not sel:
            self.status_tb.Text = u"Pick a library first."
            return
        if not ask(u"Rebuild the index for:\n{}\n\nEvery family gets re-read in the background. "
                   u"With a large library this takes a while, but you can keep working.".format(sel),
                   u"Rebuild index", u"Don't rebuild", title=u"Valet Lite - Rebuild index"):
            return
        try:
            p = index_file(sel)
            if os.path.isfile(p):
                os.remove(p)
            self.changed = True
            self.status_tb.Text = u"Index cleared for {}. Rebuilding starts when the browser reloads.".format(lib_display(sel))
        except Exception as ex:
            self.status_tb.Text = u"Couldn't clear the index: {}".format(ex)

    def close_click(self, sender, args):
        self.Close()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def _existing_window():
    try:
        w = AppDomain.CurrentDomain.GetData(APPDOMAIN_KEY)
        if w is not None and w.IsLoaded:
            return w
    except Exception:
        pass
    return None


def _shift_clicked():
    try:
        from pyrevit import EXEC_PARAMS
        return bool(EXEC_PARAMS.config_mode)
    except Exception:
        return bool(globals().get("__shiftclick__", False))


existing = _existing_window()

if _shift_clicked():
    dlg = SettingsWindow(existing)
    dlg.show_dialog()
    if dlg.changed and existing is not None:
        try:
            existing.reload_from_settings()
        except Exception:
            pass
elif existing is not None:
    if existing.WindowState == WindowState.Minimized:
        existing.WindowState = WindowState.Normal
    try:
        existing.refresh_theme()   # pick up a Revit/Windows theme change since it opened
    except Exception:
        pass
    existing.Activate()
else:
    if not get_libraries():
        first = forms.pick_folder(title="Pick your family library folder")
        if not first:
            script.exit()
        set_libraries([first])
    ensure_dirs()
    win = ValetWindow(__revit__)
    AppDomain.CurrentDomain.SetData(APPDOMAIN_KEY, win)
    win.show()
