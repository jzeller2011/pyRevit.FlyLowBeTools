# -*- coding: utf-8 -*-
"""Area Boundaries engine: Revit side. IronPython only.

1. Once per run, in a throwaway transaction: stand the design options the
   plan shows in for the primary ones (flylow_areas.options), clear the
   level's rooms, and place a temporary room in every plan circuit of the
   plan's phase. Read each one's Finish boundary: each edge sits on the
   face of the wall that looks into the room, and names the wall (or
   link) behind it. Roll all of that back.
2. For each space (a click finds the space holding the point; Place All
   takes every one), push each edge out by the rule for its wall and
   re-close the corners (flylow_areas.geometry).
3. Cut out any stretch already drawn as an area boundary line, draw the
   rest, place an area unless the space already has one, and stamp the
   chosen parameter values on it.

The caller wraps a whole run in one TransactionGroup, so it is one undo.
"""
import clr

from Autodesk.Revit.DB import (
    Arc, BuiltInCategory, BuiltInParameter, CheckoutStatus, ElementId,
    ElementTransformUtils,
    FailureProcessingResult, FailureSeverity, FilteredElementCollector,
    IFailuresPreprocessor, Line, RevitLinkInstance, SketchPlane,
    SpatialElementBoundaryLocation, SpatialElementBoundaryOptions,
    SpecTypeId, StorageType, Transaction, TransactionStatus, UnitFormatUtils,
    UV, ViewPlan, Wall, WallFunction, WorksharingUtils, XYZ,
)
import System
from System.Collections.Generic import List

from flylow_areas import APP_NAME, geometry as G, options as O, rules as R

# Parameters never offered in the window: set elsewhere or risky to stamp.
SKIP_PARAMS = ("AREA_TYPE", "ELEM_PARTITION_PARAM", "AREA_SCHEME_ID")


class _Quiet(IFailuresPreprocessor):
    """Dismiss warnings (no pop-ups mid-run); record errors, which roll the
    transaction back."""

    def __init__(self):
        self.errors = []

    def PreprocessFailures(self, accessor):
        has_error = False
        for failure in accessor.GetFailureMessages():
            if failure.GetSeverity() == FailureSeverity.Warning:
                accessor.DeleteWarning(failure)
            else:
                has_error = True
                self.errors.append(failure.GetDescriptionText())
        if has_error:
            return FailureProcessingResult.ProceedWithRollBack
        return FailureProcessingResult.Continue


def transaction(doc, label):
    t = Transaction(doc, u"{0}: {1}".format(APP_NAME, label))
    options = t.GetFailureHandlingOptions()
    quiet = _Quiet()
    options.SetFailuresPreprocessor(quiet)
    options.SetClearAfterRollback(True)
    t.SetFailureHandlingOptions(options)
    return t, quiet


def is_area_plan(view):
    try:
        return (view is not None and not view.IsTemplate
                and view.AreaScheme is not None)
    except Exception:
        return False


def area_plans_on_level(doc, level_id):
    """{scheme id int: (scheme, view)} for the area plans on one level."""
    found = {}
    for view in FilteredElementCollector(doc).OfClass(
            clr.GetClrType(ViewPlan)):
        if not is_area_plan(view) or view.GenLevel is None:
            continue
        if view.GenLevel.Id != level_id:
            continue
        key = _id_int(view.AreaScheme.Id)
        if key not in found:
            found[key] = (view.AreaScheme, view)
    return found


def _id_int(eid):
    try:
        return eid.Value          # Revit 2024+
    except AttributeError:
        return eid.IntegerValue


def _option_set(option):
    """Id of a design option's option set, or None if it can't be read."""
    try:
        pid = option.get_Parameter(BuiltInParameter.OPTION_SET_ID)
        if pid is not None:
            return _id_int(pid.AsElementId())
    except Exception:
        pass
    return None


def _wall_height(wall):
    """A wall's real height. Unconnected Height reads 0 or stale when the
    top is tied to a level, so take the tallest of it and the wall's
    bounding box, and never under 10 ft: a stand-in wall has to cut the
    room computation height (4 ft above the level by default) or rooms
    don't see it."""
    heights = [10.0]
    try:
        heights.append(wall.get_Parameter(
            BuiltInParameter.WALL_USER_HEIGHT_PARAM).AsDouble())
    except Exception:
        pass
    try:
        box = wall.get_BoundingBox(None)
        heights.append(box.Max.Z - box.Min.Z)
    except Exception:
        pass
    return max(heights)


def crop_polygon(view):
    """The view's crop region as a list of plan points, or None when the
    crop isn't on (then the whole level counts)."""
    try:
        if not view.CropBoxActive:
            return None
    except Exception:
        return None
    try:
        shapes = view.GetCropRegionShapeManager().GetCropShape()
        for loop in shapes:
            pts = []
            for curve in loop:
                for p in list(curve.Tessellate())[:-1]:
                    pts.append((p.X, p.Y))
            if len(pts) >= 3:
                return pts
    except Exception:
        pass
    try:
        box = view.CropBox
        t = box.Transform
        lo, hi = box.Min, box.Max
        corners = [XYZ(lo.X, lo.Y, 0), XYZ(hi.X, lo.Y, 0),
                   XYZ(hi.X, hi.Y, 0), XYZ(lo.X, hi.Y, 0)]
        return [(p.X, p.Y) for p in (t.OfPoint(c) for c in corners)]
    except Exception:
        return None


def view_phase(doc, view):
    pid = view.get_Parameter(BuiltInParameter.VIEW_PHASE).AsElementId()
    return doc.GetElement(pid)


def owner_of(doc, eid):
    try:
        if WorksharingUtils.GetCheckoutStatus(doc, eid) == \
                CheckoutStatus.OwnedByOtherUser:
            return WorksharingUtils.GetWorksharingTooltipInfo(doc, eid).Owner
    except Exception:
        pass
    return None


# ----- area parameter fields ----------------------------------------------------

def _builtin_name(param):
    try:
        bip = param.Definition.BuiltInParameter
        return u"{0}".format(bip)
    except Exception:
        return u""


def _kind(param):
    st = param.StorageType
    if st == StorageType.String:
        return "text"
    if st == StorageType.Double:
        return "number"
    if st == StorageType.Integer:
        try:
            if param.Definition.GetDataType() == SpecTypeId.Boolean.YesNo:
                return "yesno"
        except Exception:
            pass
        return "integer"
    return None


def area_fields(doc, area_view):
    """Writable instance parameters of an area, as window fields.

    Read from an existing area; if the model has none, from a temporary
    one that is rolled back."""
    sample = FilteredElementCollector(doc).OfCategory(
        BuiltInCategory.OST_Areas).WhereElementIsNotElementType()
    area = None
    for element in sample:
        area = element
        break
    if area is not None:
        return _fields_of(area)
    t, _ = transaction(doc, u"read area parameters")
    t.Start()
    try:
        temp = doc.Create.NewArea(area_view, UV(0, 0))
        return _fields_of(temp) if temp is not None else []
    finally:
        t.RollBack()


def _fields_of(area):
    fields = []
    for param in area.Parameters:
        if param.IsReadOnly:
            continue
        if _builtin_name(param) in SKIP_PARAMS:
            continue
        kind = _kind(param)
        if kind is None:
            continue
        name = param.Definition.Name
        fields.append({"key": u"{0}".format(_id_int(param.Id)),
                       "name": name, "kind": kind,
                       "spec": _spec(param)})
    seen, out = set(), []
    for f in sorted(fields, key=lambda f: f["name"].lower()):
        if f["name"] in seen:
            continue        # same name twice (e.g. shared + project)
        seen.add(f["name"])
        out.append(f)
    return out


def _spec(param):
    try:
        return param.Definition.GetDataType()
    except Exception:
        return None


def number_parser(doc, field):
    """parse_number callback for flylow_areas.params, in project units."""
    units = doc.GetUnits()

    def parse(text):
        spec = field.get("spec")
        try:
            ref = clr.Reference[System.Double]()
            if spec is not None and UnitFormatUtils.TryParse(
                    units, spec, text, ref):
                return True, ref.Value
        except Exception:
            pass
        try:
            return True, float(text)
        except ValueError:
            return False, None
    return parse


def _write_params(area, fields, values):
    errors = []
    by_key = dict((f["key"], f) for f in fields)
    for param in area.Parameters:
        key = u"{0}".format(_id_int(param.Id))
        if key not in values or param.IsReadOnly:
            continue
        value = values[key]
        try:
            kind = by_key[key]["kind"]
            if kind in ("integer", "yesno"):
                param.Set(int(value))
            elif kind == "number":
                param.Set(float(value))
            else:
                param.Set(u"{0}".format(value))
        except Exception as err:
            errors.append(u"{0}: {1}".format(param.Definition.Name, err))
    return errors


# ----- curve conversion ---------------------------------------------------------

def to_seg(curve, tag=None):
    """Revit curve -> list of geometry Segs (non-arc curves tessellated)."""
    p0 = curve.GetEndPoint(0)
    p1 = curve.GetEndPoint(1)
    if isinstance(curve, Line):
        return [G.Seg.line((p0.X, p0.Y), (p1.X, p1.Y), tag)]
    if isinstance(curve, Arc) and curve.IsBound:
        c = curve.Center
        return [G.Seg.arc((p0.X, p0.Y), (p1.X, p1.Y), (c.X, c.Y),
                          curve.Normal.Z > 0, tag)]
    pts = list(curve.Tessellate())
    return [G.Seg.line((a.X, a.Y), (b.X, b.Y), tag)
            for a, b in zip(pts[:-1], pts[1:])
            if G.dist((a.X, a.Y), (b.X, b.Y)) > G.TOL]


def to_curve(seg, z):
    p0 = XYZ(seg.p0[0], seg.p0[1], z)
    p1 = XYZ(seg.p1[0], seg.p1[1], z)
    if seg.kind == "line":
        return Line.CreateBound(p0, p1)
    m = G.point_at(seg, 0.5)
    return Arc.Create(p0, p1, XYZ(m[0], m[1], z))


# ----- the run ------------------------------------------------------------------

class Space(object):
    """One enclosed space: a point inside it and its outer boundary, as
    geometry Segs whose tag holds each edge's outward offset."""

    def __init__(self, uv, loop):
        self.uv = uv
        self.loop = loop
        self.closed = None      # the offset, re-closed boundary once drawn
        self.polygon = G.sample(loop)
        self.area = abs(G.polygon_area(self.polygon))


BOUNDING_CATEGORIES = (
    BuiltInCategory.OST_Walls, BuiltInCategory.OST_RoomSeparationLines,
    BuiltInCategory.OST_Columns, BuiltInCategory.OST_StructuralColumns,
)


class Engine(object):

    def __init__(self, doc, area_view, rules, fields, values,
                 crop_view=None):
        self.doc = doc
        self.view = area_view
        self.rules = R.clean(rules)
        self.fields = fields
        self.values = values
        self.level = area_view.GenLevel
        self.phase = view_phase(doc, area_view)
        self.min_length = doc.Application.ShortCurveTolerance
        self.counts = {"areas": 0, "lines": 0, "lines_skipped": 0,
                       "areas_existing": 0, "not_enclosed": 0, "failed": 0}
        self.details = []
        self.sketch_plane = None
        self.z = 0.0
        self.spaces = None      # every Space on the level, read once
        self.option_note = None
        self.read_notes = []    # why a read found what it found
        self.tag_ok = True
        self.crop = crop_polygon(crop_view or area_view)
        self.existing = self._existing_lines()

    # -- setup

    def _existing_lines(self):
        segs = []
        lines = FilteredElementCollector(self.doc, self.view.Id).OfCategory(
            BuiltInCategory.OST_AreaSchemeLines).WhereElementIsNotElementType()
        for line in lines:
            try:
                segs.extend(to_seg(line.GeometryCurve))
            except Exception:
                pass
        return segs

    def _ensure_sketch_plane(self):
        if self.sketch_plane is not None:
            return
        t, _ = transaction(self.doc, u"sketch plane")
        t.Start()
        plane = SketchPlane.Create(self.doc, self.level.Id)
        t.Commit()
        self.sketch_plane = plane
        self.z = plane.GetPlane().Origin.Z

    # -- step 1: borrow the room engine, once for the whole level

    def read_spaces(self):
        """Every enclosed space on the level, in the plan's phase and with
        the design options the plan shows. Read once, in a throwaway
        transaction that is rolled back, so the model is left untouched."""
        if self.spaces is not None:
            return self.spaces
        doc = self.doc
        t, _ = transaction(doc, u"temporary rooms")
        t.Start()
        spaces = []
        try:
            self._stand_in_options()
            self._clear_rooms()
            doc.Regenerate()
            rooms = self._make_rooms()
            # NewRooms2 doesn't promise a regeneration, and a room's Area
            # and boundary are only computed by one.
            doc.Regenerate()
            options = SpatialElementBoundaryOptions()
            options.SpatialElementBoundaryLocation = \
                SpatialElementBoundaryLocation.Finish
            enclosed = 0
            outside = 0
            for room in rooms:
                try:
                    # Trust the boundary over Area: a room with a closed
                    # boundary is a space even if Area hasn't caught up.
                    if room.Area > 0:
                        enclosed += 1
                    point = room.Location.Point
                    loop = self._outer_loop(room, options)
                except Exception as err:
                    self._note(u"Reading a room failed: {0}".format(err))
                    continue
                if loop and abs(G.loop_area(loop)) > 1.0:
                    if self.crop and not G.point_in_polygon(
                            (point.X, point.Y), self.crop):
                        outside += 1
                        continue
                    spaces.append(Space(UV(point.X, point.Y), loop))
            self.read_notes.append(
                u"Rooms read: {0} made, {1} with an area, {2} spaces in the "
                u"view, {3} outside its crop.".format(
                    len(rooms), enclosed, len(spaces), outside))
        finally:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
        self.spaces = spaces
        return spaces

    def _note(self, text):
        if text not in self.read_notes and len(self.read_notes) < 12:
            self.read_notes.append(text)

    def _make_rooms(self):
        """A room in every enclosed region of the level, in the plan's
        phase. The level's rooms were just deleted, so every region is
        empty and NewRooms2 fills them all."""
        doc = self.doc
        rooms = []
        try:
            for eid in doc.Create.NewRooms2(self.level, self.phase):
                room = doc.GetElement(eid)
                if room is not None:
                    rooms.append(room)
        except Exception as err:
            self._note(u"NewRooms2 failed: {0}".format(err))
        if not rooms:
            rooms = self._rooms_by_circuit()
        # Rooms that couldn't be deleted (owned by someone else) stay put
        # and still bound a space.
        made = set(_id_int(r.Id) for r in rooms)
        for room in self._level_rooms():
            if _id_int(room.Id) not in made and self._phase_ok(room):
                rooms.append(room)
        return rooms

    def _rooms_by_circuit(self):
        """Fallback: one room per plan circuit, collecting every point
        first (placing a room can invalidate the circuit list)."""
        doc = self.doc
        try:
            topo = doc.get_PlanTopology(self.level, self.phase)
            points = []
            for circuit in topo.Circuits:
                try:
                    points.append(circuit.GetPointInside())
                except Exception:
                    pass
        except Exception as err:
            self._note(u"Plan circuits failed: {0}".format(err))
            return []
        self._note(u"Plan circuits found: {0}.".format(len(points)))
        rooms = []
        for uv in points:
            try:
                room = doc.Create.NewRoom(self.level, uv)
            except Exception as err:
                self._note(u"NewRoom failed: {0}".format(err))
                continue
            if room is None:
                continue
            if self._phase_ok(room):
                rooms.append(room)
            else:
                self._note(u"Temporary rooms landed in another phase.")
                doc.Delete(room.Id)
        return rooms

    def _phase_ok(self, room):
        pid = None
        try:
            pid = room.get_Parameter(BuiltInParameter.ROOM_PHASE).AsElementId()
        except Exception:
            pass
        if pid is None or pid == ElementId.InvalidElementId:
            return True
        return pid == self.phase.Id

    def _level_rooms(self):
        found = []
        for room in FilteredElementCollector(self.doc).OfCategory(
                BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
            try:
                if room.LevelId == self.level.Id:
                    found.append(room)
            except Exception:
                pass
        return found

    def space_at(self, uv):
        """The smallest space whose boundary holds the point, or None."""
        p = (uv.U, uv.V)
        hits = [s for s in self.read_spaces()
                if G.point_in_polygon(p, s.polygon)]
        return min(hits, key=lambda s: s.area) if hits else None

    def _outer_loop(self, room, options):
        loops = []
        for loop in room.GetBoundarySegments(options) or []:
            segs = []
            for bs in loop:
                segs.extend(to_seg(bs.GetCurve(), self._offset(bs)))
            if segs:
                loops.append(G.orient(segs))
        return G.outer_loop(loops)

    def _clear_rooms(self):
        """Delete the rooms on this level (rolled back later) so every
        region is free for a temporary room, with no redundant rooms."""
        failed = 0
        for room in self._level_rooms():
            try:
                self.doc.Delete(room.Id)
            except Exception:
                failed += 1
        if failed:
            self._note(u"{0} existing rooms couldn't be set aside.".format(
                failed))

    def _stand_in_options(self):
        """Make main-model rooms see the design options the plan shows."""
        doc = self.doc
        visible = set()
        records = []
        for cat in BOUNDING_CATEGORIES:
            for e in FilteredElementCollector(doc, self.view.Id).OfCategory(
                    cat).WhereElementIsNotElementType():
                visible.add(_id_int(e.Id))
        for cat in BOUNDING_CATEGORIES:
            for e in FilteredElementCollector(doc).OfCategory(
                    cat).WhereElementIsNotElementType():
                option = e.DesignOption
                if option is None:
                    continue
                records.append({
                    "id": _id_int(e.Id), "eid": e.Id,
                    "option": _id_int(option.Id),
                    "primary": bool(option.IsPrimary),
                    "set": _option_set(option),
                    "visible": _id_int(e.Id) in visible})
        delete, copy = O.stand_in(records)
        if not delete and not copy:
            return
        by_id = dict((r["id"], r["eid"]) for r in records)
        names = sorted(set(
            doc.GetElement(by_id[i]).DesignOption.Name for i in copy[:50]))
        to_copy = []
        made = 0
        for i in copy:
            original = doc.GetElement(by_id[i])
            if isinstance(original, Wall) and self._rebuild_wall(original):
                made += 1
            else:
                to_copy.append(by_id[i])
        copied = []
        if to_copy:
            try:
                copied = list(ElementTransformUtils.CopyElements(
                    doc, List[ElementId](to_copy), XYZ.Zero))
            except Exception as err:
                self._note(u"Copying option elements failed: {0}".format(err))
        stuck = [c for c in copied
                 if doc.GetElement(c) is not None
                 and doc.GetElement(c).DesignOption is not None]
        if stuck:
            self._note(u"{0} copied elements stayed in a design option, so "
                       u"rooms can't see them.".format(len(stuck)))
        for i in delete:
            try:
                doc.Delete(by_id[i])
            except Exception:
                pass
        self._note(u"Design option stand-in: {0} walls rebuilt, {1} other "
                   u"elements copied, {2} primary-option elements set "
                   u"aside.".format(made, len(copied), len(delete)))
        self.option_note = u"Used the plan's design option: {0}.".format(
            u", ".join(names))

    def _rebuild_wall(self, original):
        """A main-model copy of an option wall, made with Wall.Create so it
        can't inherit the option. Same curve, type, level, location line,
        flip, height and phases. False if Revit refuses."""
        doc = self.doc
        try:
            curve = original.Location.Curve
            height = _wall_height(original)
            offset = original.get_Parameter(
                BuiltInParameter.WALL_BASE_OFFSET).AsDouble()
            wall = Wall.Create(doc, curve, original.GetTypeId(),
                               original.LevelId, height, offset,
                               original.Flipped, False)
        except Exception as err:
            self._note(u"Rebuilding an option wall failed: {0}".format(err))
            return False
        for bip in (BuiltInParameter.WALL_KEY_REF_PARAM,
                    BuiltInParameter.WALL_ATTR_ROOM_BOUNDING):
            try:
                wall.get_Parameter(bip).Set(
                    original.get_Parameter(bip).AsInteger())
            except Exception:
                pass
        try:
            # Same location line + same curve + same flip = same body.
            wall.Location.Curve = curve
            if wall.Flipped != original.Flipped:
                wall.Flip()
        except Exception:
            pass
        for attr in ("CreatedPhaseId", "DemolishedPhaseId"):
            try:
                setattr(wall, attr, getattr(original, attr))
            except Exception:
                pass
        return True

    def _offset(self, bs):
        """Outward distance for one boundary segment, from its wall."""
        element = self.doc.GetElement(bs.ElementId)
        if isinstance(element, RevitLinkInstance):
            link_doc = element.GetLinkDocument()
            element = (link_doc.GetElement(bs.LinkElementId)
                       if link_doc is not None else None)
        if not isinstance(element, Wall):
            return 0.0
        try:
            exterior = element.WallType.Function == WallFunction.Exterior
            return R.offset_for(exterior, element.Width, self.rules)
        except Exception:
            return 0.0

    # -- steps 2 and 3

    def place(self, space):
        """Click mode: draw one space's boundary, then place its area."""
        if self.draw(space):
            self.fill(space)

    def draw(self, space):
        """Draw the area boundary lines one space needs. True when the
        space has a boundary (new or already drawn) ready for an area."""
        if space is None:
            self.counts["not_enclosed"] += 1
            return False
        loop = space.loop
        closed = G.offset_loop(loop, [s.tag or 0.0 for s in loop],
                               self.min_length)
        space.closed = closed
        new = []
        skipped = 0
        drawn = list(self.existing)
        for seg in closed:
            pieces = G.uncovered(seg, drawn, min_length=self.min_length)
            if not pieces:
                skipped += 1
            new.extend(pieces)
            drawn.extend(pieces)
        if not new:
            self.counts["lines_skipped"] += skipped
            return True
        new = G.snap_ends(new, self.existing)
        self._ensure_sketch_plane()
        t, quiet = transaction(self.doc, u"area boundary")
        t.Start()
        try:
            for seg in new:
                self.doc.Create.NewAreaBoundaryLine(
                    self.sketch_plane, to_curve(seg, self.z), self.view)
        except Exception as err:
            t.RollBack()
            self._failed(u"{0}".format(err), [])
            return False
        if t.Commit() != TransactionStatus.Committed:
            self._failed(u"; ".join(quiet.errors) or u"Revit rolled it back",
                         self._areas_inside(G.sample(closed)))
            return False
        self.existing.extend(new)
        self.counts["lines"] += len(new)
        self.counts["lines_skipped"] += skipped
        return True

    def fill(self, space):
        """Place an area (and tag) in a space whose boundary is drawn,
        unless an area already sits inside it."""
        polygon = G.sample(space.closed)
        if self._areas_inside(polygon):
            self.counts["areas_existing"] += 1
            return
        t, quiet = transaction(self.doc, u"place area")
        t.Start()
        added = False
        try:
            area = self.doc.Create.NewArea(self.view, space.uv)
            self.doc.Regenerate()
            if area is not None and area.Area > 0:
                added = True
                for err in _write_params(area, self.fields, self.values):
                    self._detail(err)
                if self.rules.get("tag", True):
                    self._tag(area, space.uv)
            elif area is not None:
                self.doc.Delete(area.Id)
        except Exception as err:
            t.RollBack()
            self._failed(u"{0}".format(err), [])
            return
        if t.Commit() != TransactionStatus.Committed:
            self._failed(u"; ".join(quiet.errors) or u"Revit rolled it back",
                         [])
            return
        if added:
            self.counts["areas"] += 1
            if self.rules.get("tag", True) and self.tag_ok:
                self.counts["tags"] = self.counts.get("tags", 0) + 1
        else:
            self.counts["not_enclosed"] += 1
            gaps = sum(len(G.uncovered(seg, self.existing,
                                       min_length=self.min_length))
                       for seg in space.closed)
            self._detail(
                u"No area fits at ({0:.2f}, {1:.2f}): Revit says the "
                u"boundary isn't closed ({2} of its {3} edges not drawn)."
                .format(space.uv.U, space.uv.V, gaps, len(space.closed)))

    def _tag(self, area, uv):
        """Tag the area with no leader, its head on the area's own point."""
        try:
            tag = self.doc.Create.NewAreaTag(self.view, area, uv)
            self.tag_ok = True
        except Exception as err:
            self.tag_ok = False
            self._detail(u"Couldn't tag areas (is an area tag family "
                         u"loaded?): {0}".format(err))
            return
        try:
            point = area.Location.Point
        except Exception:
            point = XYZ(uv.U, uv.V, self.z)
        try:
            tag.HasLeader = False
        except Exception as err:
            self._detail(u"Couldn't turn off tag leaders: {0}".format(err))
        # NewAreaTag can leave the head far from its area; put it back.
        try:
            tag.TagHeadPosition = XYZ(point.X, point.Y,
                                      tag.TagHeadPosition.Z)
        except Exception:
            try:
                here = tag.Location.Point
                ElementTransformUtils.MoveElement(
                    self.doc, tag.Id,
                    XYZ(point.X - here.X, point.Y - here.Y, 0))
            except Exception as err:
                self._detail(u"Couldn't move a tag onto its area: {0}"
                             .format(err))

    def _detail(self, text):
        if text not in self.details:
            self.details.append(text)

    def _areas_inside(self, polygon):
        """Existing areas of this plan whose location lies in the polygon."""
        found = []
        areas = FilteredElementCollector(self.doc, self.view.Id).OfCategory(
            BuiltInCategory.OST_Areas).WhereElementIsNotElementType()
        for area in areas:
            loc = getattr(area, "Location", None)
            point = getattr(loc, "Point", None)
            if point is not None and G.point_in_polygon(
                    (point.X, point.Y), polygon):
                found.append(area.Id)
        return found

    def _failed(self, reason, area_ids):
        self.counts["failed"] += 1
        owners = sorted(set(o for o in (owner_of(self.doc, i)
                                        for i in area_ids) if o))
        if owners:
            reason += u" (owned by {0})".format(u", ".join(owners))
        self.details.append(reason)
