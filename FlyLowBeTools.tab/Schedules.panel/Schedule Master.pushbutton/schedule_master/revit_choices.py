# -*- coding: utf-8 -*-
"""The lists behind list-only cells. IronPython only; runs in the
ExternalEvent (the reader calls it).

Revit's schedule gives Workset, Phase, Level and Material cells a dropdown
of what already exists in the model, and only accepts values from it. This
module finds those lists:

- Workset (ELEM_PARTITION_PARAM) stores the workset's id as an integer.
  The list is the model's user worksets; Revit's own schedule lists them by
  name.
- Phase Created / Phase Demolished, Level parameters and Material
  parameters store an element id. A parameter is recognised by its
  built-in id, by its data type (Material), or else by the kind of element
  it currently points at.

See docs/capabilities/revit-schedules.md (Editing values by type).
"""
from Autodesk.Revit.DB import (
    BuiltInParameter, FilteredElementCollector, FilteredWorksetCollector,
    Level, Material, Phase, SpecTypeId, StorageType, WorksetKind,
)
import clr

from schedule_master.choices import NO_ELEMENT, Choices
from schedule_master.revit_common import eid_value, is_invalid

WORKSET = "workset"
PHASE = "phase"
LEVEL = "level"
MATERIAL = "material"

NOUNS = {WORKSET: u"workset", PHASE: u"phase", LEVEL: u"level",
         MATERIAL: u"material"}

# Revit shows this for a material parameter set to nothing.
BY_CATEGORY = u"<By Category>"


def _bips(*names):
    """BuiltInParameter values by name, skipping names this Revit lacks."""
    found = set()
    for name in names:
        bip = getattr(BuiltInParameter, name, None)
        if bip is not None:
            found.add(int(bip))
    return found


WORKSET_BIPS = _bips("ELEM_PARTITION_PARAM")
PHASE_BIPS = _bips("PHASE_CREATED", "PHASE_DEMOLISHED")
LEVEL_BIPS = _bips(
    "FAMILY_LEVEL_PARAM", "FAMILY_BASE_LEVEL_PARAM", "FAMILY_TOP_LEVEL_PARAM",
    "SCHEDULE_LEVEL_PARAM", "SCHEDULE_BASE_LEVEL_PARAM",
    "SCHEDULE_TOP_LEVEL_PARAM", "INSTANCE_REFERENCE_LEVEL_PARAM",
    "INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM", "LEVEL_PARAM",
    "WALL_BASE_CONSTRAINT", "WALL_HEIGHT_TYPE", "ROOM_UPPER_LEVEL",
    "STAIRS_BASE_LEVEL_PARAM", "STAIRS_TOP_LEVEL_PARAM",
    "ROOF_BASE_LEVEL_PARAM", "ROOF_CONSTRAINT_LEVEL_PARAM")


def _bip_of(param):
    try:
        return int(param.Definition.BuiltInParameter)
    except Exception:
        return None


def list_kind(doc, param):
    """WORKSET, PHASE, LEVEL, MATERIAL, or None when the parameter has no
    list this tool knows."""
    bip = _bip_of(param)
    storage = param.StorageType
    if storage == StorageType.Integer:
        return WORKSET if bip in WORKSET_BIPS else None
    if storage != StorageType.ElementId:
        return None
    if bip in PHASE_BIPS:
        return PHASE
    if bip in LEVEL_BIPS:
        return LEVEL
    try:
        if param.Definition.GetDataType() == SpecTypeId.Reference.Material:
            return MATERIAL
    except Exception:
        pass
    # Otherwise go by what it points at now.
    try:
        target = doc.GetElement(param.AsElementId())
    except Exception:
        target = None
    if isinstance(target, Level):
        return LEVEL
    if isinstance(target, Phase):
        return PHASE
    if isinstance(target, Material):
        return MATERIAL
    return None


class ChoiceSource(object):
    """Builds each list once per read."""

    def __init__(self, doc):
        self.doc = doc
        self._lists = {}

    def for_param(self, param):
        """A fresh Choices for this parameter, or None."""
        kind = list_kind(self.doc, param)
        if kind is None:
            return None
        if kind not in self._lists:
            self._lists[kind] = self._build(kind)
        items = self._lists[kind]
        if items is None:
            return None
        choices = Choices(items, NOUNS[kind])
        if kind == PHASE and _bip_of(param) in _bips("PHASE_DEMOLISHED"):
            choices.add(NO_ELEMENT, u"None")
        if kind == MATERIAL:
            choices.add(NO_ELEMENT, BY_CATEGORY)
        return choices

    def _build(self, kind):
        doc = self.doc
        if kind == WORKSET:
            if not doc.IsWorkshared:
                return None
            worksets = FilteredWorksetCollector(doc).OfKind(
                WorksetKind.UserWorkset).ToWorksets()
            items = [(ws.Id.IntegerValue, ws.Name) for ws in worksets]
            return sorted(items, key=lambda item: item[1].lower())
        if kind == PHASE:
            return [(eid_value(p.Id), p.Name) for p in doc.Phases]
        if kind == LEVEL:
            levels = FilteredElementCollector(doc).OfClass(
                clr.GetClrType(Level)).ToElements()
            levels = sorted(levels, key=lambda lv: lv.Elevation)
            return [(eid_value(lv.Id), lv.Name) for lv in levels]
        if kind == MATERIAL:
            materials = FilteredElementCollector(doc).OfClass(
                clr.GetClrType(Material)).ToElements()
            items = [(eid_value(m.Id), m.Name) for m in materials
                     if not is_invalid(m.Id)]
            return sorted(items, key=lambda item: item[1].lower())
        return None
