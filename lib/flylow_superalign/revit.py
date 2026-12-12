# -*- coding: utf-8 -*-
"""Measure and move the selection. IronPython (Revit) only; call inside
Revit's API context (an ExternalEvent from the palette).

Every element becomes a layout.Box in the active view's 2D frame: u along
View.RightDirection, v along View.UpDirection, so Left and Top follow the
screen in plans, sections, elevations, rotated plans and sheets.

How an element's extents are measured (docs/super-align.md):
- Viewports on a sheet: Viewport.GetBoxOutline() (the title is left out).
- Tags and text: their box in the view. A leader would stretch that box,
  so leaders are switched off inside a transaction group that is rolled
  back, the boxes are read, and everything goes back as it was.
- Annotations without a leader (dimensions, generic annotations): their
  box in the view.
- Everything else (walls, families, detail items, lines, filled regions):
  the corners of the geometry Revit draws in this view, projected onto
  the view's axes. Revit's own boxes always follow the model's axes, so
  they come out loose for anything rotated; this doesn't.

One click is one Revit undo step: every move shares one transaction,
named after the button. Pinned elements never move; the others line up
to them (layout.pinned_target).
"""
from Autodesk.Revit.DB import (
    CategoryType, Curve, CurveElement, ElementId, ElementTransformUtils,
    FamilyInstance, GeometryInstance, Grid, IndependentTag, Level, Line,
    LocationPoint, Mesh, Options, Point, PolyLine, ReferencePlane, Solid,
    SpatialElementTag, TextNote, Transaction, TransactionGroup, Viewport,
    ViewType, XYZ,
)
from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType

from System.Collections.Generic import List

from flylow_superalign import hints, layout

VIEW_TYPES = (
    ViewType.FloorPlan, ViewType.CeilingPlan, ViewType.EngineeringPlan,
    ViewType.AreaPlan, ViewType.Section, ViewType.Elevation, ViewType.Detail,
    ViewType.DraftingView, ViewType.Legend, ViewType.DrawingSheet,
)
INVALID = ElementId.InvalidElementId


class Refused(Exception):
    """Stops a run; the message goes to the status line as it is."""


# ----- the view's frame -------------------------------------------------------


def frame(view):
    """(right, up) unit vectors of the view, or Refused for views that have
    no flat screen frame."""
    if view is None:
        raise Refused(hints.NO_MODEL)
    if view.ViewType == ViewType.ThreeD:
        raise Refused(hints.VIEW_3D)
    if view.ViewType not in VIEW_TYPES:
        raise Refused(hints.VIEW_OTHER)
    return view.RightDirection.Normalize(), view.UpDirection.Normalize()


def project(point, right, up):
    return (point.DotProduct(right), point.DotProduct(up))


# ----- what can move ----------------------------------------------------------


def id_int(element_id):
    try:
        return element_id.Value          # Revit 2024+
    except AttributeError:
        return element_id.IntegerValue


def _is_annotation(element):
    try:
        cat = element.Category
        return cat is not None and cat.CategoryType == CategoryType.Annotation
    except Exception:
        return False


def describe(element):
    """"Door Tags: 12" style name for the key object line."""
    try:
        cat = element.Category.Name if element.Category else u""
    except Exception:
        cat = u""
    try:
        name = element.Name or u""
    except Exception:
        name = u""
    if cat and name:
        return u"{0}: {1}".format(cat, name)
    return cat or name or u"Element {0}".format(id_int(element.Id))


def collect(doc, view, ids):
    """Split the selected ids into elements that can be measured and the
    ones skipped. Returns (items, skipped) where skipped maps a reason
    (hints.SKIP_REASONS) to a list of ids."""
    items = []
    skipped = {}
    for element_id in ids:
        element = doc.GetElement(element_id)
        if element is None:
            continue
        if element.GroupId != INVALID:
            skipped.setdefault("group", []).append(element_id)
            continue
        owner = element.OwnerViewId
        if owner != INVALID and owner != view.Id:
            skipped.setdefault("view", []).append(element_id)
            continue
        items.append(element)
    return items, skipped


# ----- measuring --------------------------------------------------------------


def _has_leader(element):
    try:
        if isinstance(element, (IndependentTag, SpatialElementTag)):
            return bool(element.HasLeader)
        if isinstance(element, TextNote):
            return element.LeaderCount > 0
    except Exception:
        pass
    return False


def _drop_leader(element):
    if isinstance(element, TextNote):
        element.RemoveLeaders()
    else:
        element.HasLeader = False


def _box_points(element, view, right, up):
    try:
        box = element.get_BoundingBox(view)
    except Exception:
        box = None
    if box is None:
        return []
    lo, hi, tf = box.Min, box.Max, box.Transform
    points = []
    for x in (lo.X, hi.X):
        for y in (lo.Y, hi.Y):
            for z in (lo.Z, hi.Z):
                points.append(project(tf.OfPoint(XYZ(x, y, z)), right, up))
    return points


def _geometry_points(geometry, right, up, out, depth=0):
    if geometry is None or depth > 6:
        return
    for obj in geometry:
        if isinstance(obj, GeometryInstance):
            _geometry_points(obj.GetInstanceGeometry(), right, up, out,
                             depth + 1)
        elif isinstance(obj, Solid):
            if obj.Edges.Size:
                for edge in obj.Edges:
                    for p in edge.Tessellate():
                        out.append(project(p, right, up))
            else:
                for face in obj.Faces:
                    for p in face.Triangulate().Vertices:
                        out.append(project(p, right, up))
        elif isinstance(obj, Curve):
            for p in obj.Tessellate():
                out.append(project(p, right, up))
        elif isinstance(obj, PolyLine):
            for p in obj.GetCoordinates():
                out.append(project(p, right, up))
        elif isinstance(obj, Mesh):
            for p in obj.Vertices:
                out.append(project(p, right, up))
        elif isinstance(obj, Point):
            out.append(project(obj.Coord, right, up))


def _drawn_points(element, view, right, up):
    options = Options()
    options.View = view
    options.ComputeReferences = False
    options.IncludeNonVisibleObjects = False
    out = []
    try:
        _geometry_points(element.get_Geometry(options), right, up, out)
    except Exception:
        out = []
    return out


def _viewport_points(viewport, right, up):
    outline = viewport.GetBoxOutline()
    lo, hi = outline.MinimumPoint, outline.MaximumPoint
    return [project(XYZ(x, y, 0), right, up)
            for x in (lo.X, hi.X) for y in (lo.Y, hi.Y)]


def _points(element, view, right, up):
    if isinstance(element, Viewport):
        return _viewport_points(element, right, up)
    if _is_annotation(element):
        return _box_points(element, view, right, up)
    points = _drawn_points(element, view, right, up)
    return points or _box_points(element, view, right, up)


def measure(doc, view, elements, right, up):
    """{id int: layout.Box} for every element with extents in the view.

    Leaders are switched off for the measurement in a transaction group
    that is rolled back, so nothing is left behind in the model or on the
    undo list.
    """
    boxes = {}
    leaders = [e for e in elements if _has_leader(e)]
    group = None
    if leaders:
        group = TransactionGroup(doc, u"Super Align - measure")
        group.Start()
        t = Transaction(doc, u"Super Align - measure tags")
        t.Start()
        for element in leaders:
            try:
                _drop_leader(element)
            except Exception:
                pass
        t.Commit()
    try:
        for element in elements:
            box = layout.from_points(id_int(element.Id),
                                     _points(element, view, right, up))
            if box is not None:
                boxes[box.key] = box
    finally:
        if group is not None:
            group.RollBack()
    return boxes


# ----- picking ----------------------------------------------------------------


class _OnlyThese(ISelectionFilter):
    def __init__(self, keys):
        self.keys = set(keys)

    def AllowElement(self, element):
        return id_int(element.Id) in self.keys

    def AllowReference(self, reference, point):
        return False


class _Lines(ISelectionFilter):
    def AllowElement(self, element):
        return isinstance(element, (Grid, Level, ReferencePlane,
                                    CurveElement))

    def AllowReference(self, reference, point):
        return False


def pick_key(uidoc, keys):
    """The id int of the element picked from `keys`, or None on Esc."""
    try:
        ref = uidoc.Selection.PickObject(ObjectType.Element, _OnlyThese(keys),
                                         hints.PICK_KEY)
    except OperationCanceledException:
        return None
    return id_int(ref.ElementId)


def _line_curve(element):
    try:
        if isinstance(element, Grid):
            return element.Curve
        if isinstance(element, CurveElement):
            return element.GeometryCurve
        if isinstance(element, ReferencePlane):
            return Line.CreateBound(element.BubbleEnd, element.FreeEnd)
    except Exception:
        pass
    return None


def pick_line(uidoc, edge, right, up):
    """The coordinate to line up with along the edge's axis, from a picked
    line, grid, level or reference plane; None on Esc.

    A line that runs across the alignment direction (a vertical grid for
    Left, Center and Right) gives its exact position. Any other line gives
    the point where it was clicked.
    """
    try:
        ref = uidoc.Selection.PickObject(ObjectType.Element, _Lines(),
                                         hints.PICK_LINE)
    except OperationCanceledException:
        return None
    axis = 0 if layout.axis_of(edge) == "x" else 1
    curve = _line_curve(uidoc.Document.GetElement(ref.ElementId))
    if curve is not None:
        try:
            a = project(curve.GetEndPoint(0), right, up)[axis]
            b = project(curve.GetEndPoint(1), right, up)[axis]
            if abs(a - b) < layout.TOLERANCE:
                return a
        except Exception:
            pass
    if ref.GlobalPoint is not None:
        return project(ref.GlobalPoint, right, up)[axis]
    raise Refused(u"Couldn't read a position from that pick. Pick a "
                  u"straight line, grid or reference plane.")


def select(uidoc, id_ints):
    ids = List[ElementId]()
    for value in id_ints:
        ids.Add(ElementId(value))
    uidoc.Selection.SetElementIds(ids)


# ----- moving -----------------------------------------------------------------


def _location(element):
    try:
        loc = element.Location
        if isinstance(loc, LocationPoint):
            return loc.Point
    except Exception:
        pass
    return None


def _hosted(element):
    """A family hosted by a wall, floor, ceiling or face (not a level)."""
    try:
        host = element.Host if isinstance(element, FamilyInstance) else None
        return host is not None and not isinstance(host, Level)
    except Exception:
        return False


def apply_moves(doc, by_id, moves, right, up, name):
    """Move each element by (du, dv) in one transaction (one undo step).

    Returns (moved, failed ids, hosted count). Hosted families only slide
    along their host, so one that ended up short of where it was sent is
    counted as hosted.
    """
    moved, failed, hosted = 0, [], 0
    t = Transaction(doc, name)
    t.Start()
    try:
        for key, du, dv in moves:
            element = by_id[key]
            vector = right.Multiply(du).Add(up.Multiply(dv))
            check = _hosted(element)
            before = _location(element) if check else None
            try:
                if isinstance(element, Viewport):
                    element.SetBoxCenter(element.GetBoxCenter().Add(vector))
                else:
                    ElementTransformUtils.MoveElement(doc, element.Id, vector)
                moved += 1
            except Exception:
                failed.append(key)
                continue
            if before is not None:
                after = _location(element)
                if after is not None and \
                        not after.Subtract(before).IsAlmostEqualTo(vector):
                    hosted += 1
        t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    return moved, failed, hosted
