# -*- coding: utf-8 -*-
"""Revit helpers shared by the reader and writer. IronPython only.

Call these only from inside the ExternalEvent handler (or the launching
script), never from UI event handlers.
"""
from System import Enum, Int32, Int64

from Autodesk.Revit.DB import (
    BuiltInParameter, ElementId, FailureProcessingResult, FailureSeverity,
    ForgeTypeId, IFailuresPreprocessor, SharedParameterElement, SpecTypeId,
    StorageType, UnitFormatUtils,
)
import clr

from schedule_master import values as V


def eid_value(element_id):
    """An ElementId's number (Value in 2024+, IntegerValue before)."""
    if hasattr(element_id, "Value"):
        return element_id.Value
    return element_id.IntegerValue


def make_eid(value):
    """ElementId from a number, using the Int64 constructor in 2024+."""
    try:
        return ElementId(Int64(value))
    except Exception:
        return ElementId(Int32(value))


def is_invalid(element_id):
    return element_id is None or eid_value(element_id) == eid_value(
        ElementId.InvalidElementId)


def is_yesno(param):
    try:
        return param.Definition.GetDataType() == SpecTypeId.Boolean.YesNo
    except Exception:
        return False


def param_kind(param):
    """Map a parameter's storage to a values.KIND_*."""
    storage = param.StorageType
    if storage == StorageType.String:
        return V.KIND_STRING
    if storage == StorageType.Integer:
        return V.KIND_YESNO if is_yesno(param) else V.KIND_INTEGER
    if storage == StorageType.Double:
        return V.KIND_DOUBLE
    if storage == StorageType.ElementId:
        return V.KIND_ELEMENT
    return V.KIND_NONE


def read_param(param, kind=None):
    """(raw, display text) as the schedule shows it."""
    kind = kind or param_kind(param)
    if kind == V.KIND_STRING:
        value = param.AsString() or u""
        return value, value
    if kind == V.KIND_YESNO:
        raw = param.AsInteger()
        return raw, V.yesno_text(raw)
    if kind == V.KIND_INTEGER:
        raw = param.AsInteger()
        return raw, param.AsValueString() or u"{0}".format(raw)
    if kind == V.KIND_DOUBLE:
        return param.AsDouble(), param.AsValueString() or u""
    if kind == V.KIND_ELEMENT:
        element_id = param.AsElementId()
        raw = eid_value(element_id) if element_id is not None else -1
        return raw, param.AsValueString() or u""
    return None, param.AsValueString() or u""


def spec_type_id(param):
    """The parameter's spec (e.g. length) as a TypeId string, or None."""
    try:
        return param.Definition.GetDataType().TypeId
    except Exception:
        return None


def parse_double(doc, spec_id, text):
    """Parse text in the document's units. Returns (ok, raw, display, msg)."""
    if not spec_id:
        return False, None, text, u"Unknown unit type for this parameter."
    spec = ForgeTypeId(spec_id)
    units = doc.GetUnits()
    value = clr.Reference[float]()
    try:
        ok = UnitFormatUtils.TryParse(units, spec, text, value)
    except Exception as exc:
        return False, None, text, u"Revit could not parse it: {0}".format(exc)
    if not ok:
        return False, None, text, (u"'{0}' is not a valid value in this "
                                   u"project's units.".format(text))
    shown = UnitFormatUtils.Format(units, spec, value.Value, False)
    return True, value.Value, shown, u""


class ParamResolver(object):
    """Finds a field's parameter on an element, caching per parameter id.

    Built-in parameters (negative ids) resolve by BuiltInParameter; shared
    parameters by GUID; project parameters by their Definition. This reads
    only the parameters the schedule needs, not every parameter.
    """

    def __init__(self, doc):
        self.doc = doc
        self._how = {}

    def _locator(self, param_id):
        if param_id in self._how:
            return self._how[param_id]
        how = None
        if param_id < 0:
            how = ("bip", Enum.ToObject(clr.GetClrType(BuiltInParameter),
                                        Int32(param_id)))
        else:
            element = self.doc.GetElement(make_eid(param_id))
            if isinstance(element, SharedParameterElement):
                how = ("guid", element.GuidValue)
            elif element is not None and hasattr(element, "GetDefinition"):
                how = ("def", element.GetDefinition())
        self._how[param_id] = how
        return how

    def get(self, element, param_id):
        if element is None or param_id is None:
            return None
        how = self._locator(param_id)
        if how is None:
            return None
        try:
            return element.get_Parameter(how[1])
        except Exception:
            return None


class FailureRecorder(IFailuresPreprocessor):
    """Collects failure messages without showing Revit dialogs.

    Warnings are recorded per failing element and dismissed; any error
    rolls the transaction back (the writer then retries per element).
    """

    def __init__(self):
        self.warnings = {}   # element id value -> [text]
        self.errors = []

    def PreprocessFailures(self, accessor):
        has_error = False
        for message in accessor.GetFailureMessages():
            text = message.GetDescriptionText()
            if message.GetSeverity() == FailureSeverity.Warning:
                for element_id in message.GetFailingElementIds():
                    self.warnings.setdefault(eid_value(element_id),
                                             []).append(text)
                accessor.DeleteWarning(message)
            else:
                self.errors.append(text)
                has_error = True
        if has_error:
            return FailureProcessingResult.ProceedWithRollBack
        return FailureProcessingResult.Continue

    def attach(self, transaction):
        options = transaction.GetFailureHandlingOptions()
        options.SetFailuresPreprocessor(self)
        options.SetClearAfterRollback(True)
        transaction.SetFailureHandlingOptions(options)
