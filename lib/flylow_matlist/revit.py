# -*- coding: utf-8 -*-
"""Read materials from the model. IronPython (Revit) only; call inside
Revit's API context (the button click, or an ExternalEvent).

"Used" means a placed element uses the material. It comes from a
temporary multi-category Material Takeoff (one row per element and
material, docs/capabilities/revit-schedules.md), created inside a
transaction that is rolled back, so the model and the undo list are left
untouched. Materials that only live in loaded-but-unplaced families are
in the model's material list but never on a takeoff row, which is exactly
the split MatList wants.
"""
import os

from Autodesk.Revit.DB import (
    AppearanceAssetElement, BuiltInParameter, ElementId,
    FilteredElementCollector, Material, ScheduleFieldType,
    ScheduleSortGroupField, SectionType, Transaction, ViewSchedule,
)
from Autodesk.Revit.DB.Visual import Asset, AssetPropertyString

from flylow_matlist import APP_NAME, textures

BITMAP_PATH = u"unifiedbitmap_Bitmap"
MAX_DEPTH = 4

# Autodesk material library textures (relative texture paths start here).
LIBRARY_ROOTS = (
    u"C:\\Program Files (x86)\\Common Files\\Autodesk Shared\\Materials\\Textures",
    u"C:\\Program Files\\Common Files\\Autodesk Shared\\Materials\\Textures",
)


def _color(material):
    try:
        c = material.Color
        if c is not None and c.IsValid:
            return (int(c.Red), int(c.Green), int(c.Blue))
    except Exception:
        pass
    return None


# ----- appearance image ---------------------------------------------------------

def _prop(asset, i):
    try:
        return asset.Get(i)
    except Exception:
        return asset[i]


def _bitmap_path(asset):
    try:
        prop = asset.FindByName(BITMAP_PATH)
    except Exception:
        prop = None
    if prop is not None and isinstance(prop, AssetPropertyString):
        return prop.Value
    return None


def _walk(asset, slot, found, depth):
    """Collect (slot, path) for every bitmap connected anywhere below."""
    if asset is None or depth > MAX_DEPTH:
        return
    path = _bitmap_path(asset)
    if path:
        found.append((slot, path))
    try:
        size = asset.Size
    except Exception:
        return
    for i in range(size):
        try:
            prop = _prop(asset, i)
            count = prop.NumberOfConnectedProperties
        except Exception:
            continue
        for j in range(count):
            try:
                connected = prop.GetConnectedProperty(j)
            except Exception:
                continue
            if isinstance(connected, Asset):
                # The slot is the top-level property the texture hangs off.
                _walk(connected, slot if depth else prop.Name, found,
                      depth + 1)


def image_text(doc, material):
    """Stored path text of the material's colour image, or None."""
    try:
        asset_id = material.AppearanceAssetId
        if asset_id is None or asset_id == ElementId.InvalidElementId:
            return None
        element = doc.GetElement(asset_id)
        if not isinstance(element, AppearanceAssetElement):
            return None
        asset = element.GetRenderingAsset()
    except Exception:
        return None
    found = []
    _walk(asset, u"", found, 0)
    return textures.pick_image(found)


def _read_ini(path):
    """Revit.ini is usually UTF-16 with a byte-order mark; fall back to
    UTF-8."""
    import io
    with io.open(path, "rb") as handle:
        data = handle.read()
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    return data.decode("utf-8", "ignore")


def texture_roots(app):
    """Folders a relative texture path may live in: the Autodesk library,
    then the Additional render appearance paths from this user's Revit.ini
    (relative entries are relative to the Revit.exe folder)."""
    roots = [r for r in LIBRARY_ROOTS if os.path.isdir(r)]
    try:
        import System
        exe = System.Diagnostics.Process.GetCurrentProcess().MainModule.FileName
        base = os.path.dirname(exe)
    except Exception:
        base = u""
    try:
        ini = os.path.join(os.environ.get("APPDATA", ""), "Autodesk", "Revit",
                           "Autodesk Revit {0}".format(app.VersionNumber),
                           "Revit.ini")
        if os.path.isfile(ini):
            for root in textures.ini_render_paths(_read_ini(ini), base):
                if root not in roots:
                    roots.append(root)
    except Exception:
        pass
    return roots


# ----- used materials -----------------------------------------------------------

def _name_field(definition):
    want = ElementId(BuiltInParameter.MATERIAL_NAME)
    for field in definition.GetSchedulableFields():
        if field.FieldType == ScheduleFieldType.Material and \
                field.ParameterId == want:
            return field
    return None


def used_by_takeoff(doc):
    """Names of materials on placed elements, from a temporary
    multi-category Material Takeoff that is rolled back. Raises if the
    takeoff can't be made."""
    names = set()
    t = Transaction(doc, u"{0} scan".format(APP_NAME))
    t.Start()
    try:
        schedule = ViewSchedule.CreateMaterialTakeoff(
            doc, ElementId.InvalidElementId)
        definition = schedule.Definition
        schedulable = _name_field(definition)
        if schedulable is None:
            raise Exception(u"No Material: Name field")
        field = definition.AddField(schedulable)
        definition.AddSortGroupField(ScheduleSortGroupField(field.FieldId))
        definition.IsItemized = False    # one row per material name
        definition.ShowHeaders = False
        doc.Regenerate()
        body = schedule.GetTableData().GetSectionData(SectionType.Body)
        for row in range(body.NumberOfRows):
            text = schedule.GetCellText(SectionType.Body, row, 0)
            if text:
                names.add(text)
    finally:
        t.RollBack()
    return names


def used_by_elements(doc, material_ids):
    """Fallback when the takeoff can't run (a read-only model, say): the
    materials placed elements report, painted ones included.
    material_ids: {material id as int: name}."""
    names = set()
    elements = FilteredElementCollector(doc).WhereElementIsNotElementType()
    for element in elements:
        for paint in (False, True):
            try:
                ids = element.GetMaterialIds(paint)
            except Exception:
                continue
            for mid in ids:
                name = material_ids.get(_id_int(mid))
                if name:
                    names.add(name)
    return names


def _id_int(element_id):
    try:
        return element_id.Value
    except AttributeError:
        return element_id.IntegerValue


def scan(doc):
    """Everything the panel shows for one model.

    Returns {"title", "materials": [{"name", "id", "color", "image"}],
    "used": set of names, "approximate": bool}.
    """
    materials = []
    ids = {}
    for material in FilteredElementCollector(doc).OfClass(Material):
        name = material.Name
        ids[_id_int(material.Id)] = name
        materials.append({
            "name": name,
            "id": _id_int(material.Id),
            "color": _color(material),
            "image": image_text(doc, material),
        })
    approximate = False
    try:
        if doc.IsReadOnly:
            raise Exception(u"read-only")
        used = used_by_takeoff(doc)
    except Exception:
        used = used_by_elements(doc, ids)
        approximate = True
    return {"title": doc.Title, "materials": materials, "used": used,
            "approximate": approximate}
