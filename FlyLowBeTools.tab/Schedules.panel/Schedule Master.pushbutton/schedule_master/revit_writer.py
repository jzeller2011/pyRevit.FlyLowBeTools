# -*- coding: utf-8 -*-
"""Edits -> model: preflight and the save pipeline. IronPython only.

Save pipeline (spec, "Save pipeline and worksharing"):
 1. group items by target element; drop missing, read-only, unchanged
 2. conflict check against the value the edit was based on
 3. CheckoutElements (workshared), skip what can't be checked out
 4. skip elements updated or deleted in central
 5. TransactionGroup "Schedule Master: N edits, M deletions"
 6. one Transaction for every value, failures recorded without dialogs
 7. if that commit rolls back, retry one transaction per element
 8. one Transaction deleting the marked rows (again retried per element)
 9. Assimilate (one Revit undo step) or roll back if nothing was written
10. read back saved values and report

Deletions skip pinned elements and members of model groups. Revit also
deletes elements that depend on a deleted one (a wall's doors, a door's
tags); preflight counts those so the review can warn about them.
"""
from collections import OrderedDict

from System import String
from System.Collections.Generic import List

from Autodesk.Revit.DB import (
    BuiltInCategory, CategoryType, CheckoutStatus, ElementId, ElementType,
    ModelUpdatesStatus, Transaction, TransactionGroup, TransactionStatus,
    WorksharingUtils,
)
import clr

from schedule_master import config
from schedule_master import values as V
from schedule_master.revit_common import (
    FailureRecorder, ParamResolver, eid_value, is_invalid, make_eid,
    parse_double, read_param, spec_type_id,
)

# Dependents not worth mentioning in the review: sketches and constraints
# vanish with their host and the user never thinks of them as elements.
_QUIET_CATEGORIES = set(
    int(getattr(BuiltInCategory, name)) for name in (
        "OST_SketchLines", "OST_Constraints", "OST_WeakDims",
        "OST_IOSSketchGrid", "OST_CLines")
    if hasattr(BuiltInCategory, name))

SUCCESS = ("saved", "warning", "deleted")


def _owner(doc, element_id):
    name = clr.Reference[String]()
    status = WorksharingUtils.GetCheckoutStatus(doc, element_id, name)
    return status, (name.Value or u"another user")


def _check_item(doc, resolver, item):
    """Return (element, param, problem) where problem is (code, detail)."""
    element = doc.GetElement(make_eid(item["target_id"]))
    if element is None:
        return None, None, ("deleted", u"Element no longer exists.")
    param = resolver.get(element, item["param_id"])
    if param is None:
        return element, None, ("missing", u"Parameter no longer exists.")
    if param.IsReadOnly:
        return element, param, ("readonly", u"Parameter became read-only.")
    return element, param, None


def _new_value(doc, param, item):
    """(ok, raw, text, message) of the value the item will write."""
    if item["raw"] is not None:
        return True, item["raw"], item["text"], u""
    if item["kind"] == V.KIND_DOUBLE:
        return parse_double(doc, spec_type_id(param), item["text"])
    parsed = V.parse_local(item["kind"], item["text"])
    return parsed.ok, parsed.raw, parsed.text, parsed.message


def _delete_problem(element):
    """(code, detail) if an element can't be deleted here, else None."""
    if element is None or not element.IsValidObject:
        return "gone", u"Already deleted."
    if element.Pinned:
        return "pinned", u"Pinned. Unpin it in Revit to delete it."
    if not is_invalid(element.GroupId):
        return "group", u"In a model group. Edit the group in Revit."
    return None


def dependents(doc, elements, delete_ids):
    """{category name: count} of other elements Revit deletes with these."""
    counts, seen = {}, set(delete_ids)
    for element in elements:
        try:
            ids = element.GetDependentElements(None)
        except Exception:
            continue
        for element_id in ids:
            value = eid_value(element_id)
            if value in seen:
                continue
            seen.add(value)
            dependent = doc.GetElement(element_id)
            if dependent is None or isinstance(dependent, ElementType):
                continue
            category = dependent.Category
            if category is None or category.CategoryType not in (
                    CategoryType.Model, CategoryType.Annotation):
                continue
            if eid_value(category.Id) in _QUIET_CATEGORIES:
                continue
            counts[category.Name] = counts.get(category.Name, 0) + 1
    return counts


def _preflight_deletes(doc, deletes, to_borrow):
    report, deletable = {}, []
    for item in deletes:
        entry = {"status": "ok", "detail": u""}
        report[item["key"]] = entry
        element = doc.GetElement(make_eid(item["element_id"]))
        problem = _delete_problem(element)
        if problem:
            entry["status"], entry["detail"] = problem
            continue
        if doc.IsWorkshared:
            status, owner = _owner(doc, element.Id)
            if status == CheckoutStatus.OwnedByOtherUser:
                entry["status"], entry["detail"] = "owned", owner
                continue
            updates = WorksharingUtils.GetModelUpdatesStatus(doc, element.Id)
            if updates == ModelUpdatesStatus.UpdatedInCentral:
                entry["status"] = "reload"
                continue
            if updates == ModelUpdatesStatus.DeletedInCentral:
                entry["status"] = "gone"
                continue
            if status != CheckoutStatus.OwnedByCurrentUser:
                to_borrow.add(item["element_id"])
        deletable.append(element)
    ids = set(eid_value(e.Id) for e in deletable)
    return report, dependents(doc, deletable, ids)


def preflight(doc, items, deletes=()):
    """What a save would do, without changing anything.

    Returns {"items": {key: {...}}, "deletes": {key: {...}},
    "cascade": {category: n}, "borrow": n, "workshared": bool}.
    """
    resolver = ParamResolver(doc)
    report, to_borrow = {}, set()
    for item in items:
        entry = {"status": "ok", "detail": u"", "new_raw": None,
                 "new_text": item["text"], "current_text": item["old_text"]}
        report[item["key"]] = entry
        element, param, problem = _check_item(doc, resolver, item)
        if problem:
            entry["status"], entry["detail"] = problem
            continue
        current_raw, current_text = read_param(param, item["kind"])
        entry["current_text"] = current_text
        ok, raw, text, message = _new_value(doc, param, item)
        if not ok:
            entry["status"], entry["detail"] = "invalid", message
            continue
        entry["new_raw"], entry["new_text"] = raw, text
        if not V.values_equal(item["kind"], current_raw, item["base_raw"]):
            entry["status"] = "conflict"
            entry["detail"] = u"Model value is now '{0}'.".format(current_text)
        if item["kind"] == V.KIND_DOUBLE and V.big_change(current_raw, raw):
            entry["flag"] = u"Check: changes by more than {0:g}x.".format(
                config.LENGTH_CHANGE_FACTOR)
        if doc.IsWorkshared and entry["status"] == "ok":
            status, owner = _owner(doc, element.Id)
            if status == CheckoutStatus.OwnedByOtherUser:
                entry["status"], entry["detail"] = "owned", owner
                continue
            updates = WorksharingUtils.GetModelUpdatesStatus(doc, element.Id)
            if updates == ModelUpdatesStatus.UpdatedInCentral:
                entry["status"] = "reload"
                continue
            if updates == ModelUpdatesStatus.DeletedInCentral:
                entry["status"] = "deleted"
                continue
            if status != CheckoutStatus.OwnedByCurrentUser:
                to_borrow.add(item["target_id"])
    delete_report, cascade = _preflight_deletes(doc, deletes, to_borrow)
    return {"items": report, "deletes": delete_report, "cascade": cascade,
            "borrow": len(to_borrow), "workshared": doc.IsWorkshared}


def _set(param, kind, raw):
    if kind == V.KIND_STRING:
        return param.Set(raw if raw is not None else u"")
    if kind in (V.KIND_INTEGER, V.KIND_YESNO):
        return param.Set(int(raw))
    if kind == V.KIND_DOUBLE:
        return param.Set(float(raw))
    if kind == V.KIND_ELEMENT:
        return param.Set(make_eid(int(raw)))
    return False


def _write(doc, name, work, results):
    """One transaction writing `work` [(item, param, raw)].

    Returns (committed, error texts). Per-cell failures go into results;
    commit failures are returned for the caller to handle.
    """
    recorder = FailureRecorder()
    transaction = Transaction(doc, name)
    recorder.attach(transaction)
    transaction.Start()
    written = []
    try:
        for item, param, raw in work:
            try:
                if _set(param, item["kind"], raw):
                    written.append(item)
                else:
                    results[item["key"]] = {
                        "status": "failed",
                        "reason": u"Revit refused the value."}
            except Exception as exc:
                results[item["key"]] = {
                    "status": "failed",
                    "reason": u"Revit error: {0}".format(exc)}
        if not written:
            transaction.RollBack()
            return True, []
        status = transaction.Commit()
    except Exception:
        if transaction.HasStarted() and not transaction.HasEnded():
            transaction.RollBack()
        raise
    if status != TransactionStatus.Committed:
        return False, recorder.errors or [u"Revit rolled the change back."]
    for item in written:
        warnings = recorder.warnings.get(item["target_id"])
        results[item["key"]] = {
            "status": "warning" if warnings else "saved",
            "reason": u"; ".join(warnings) if warnings else u""}
    return True, []


def _delete(doc, name, entries, results):
    """One transaction deleting `entries` [(item, element)].

    Returns (committed, error texts), like _write.
    """
    live = []
    for item, element in entries:
        if element.IsValidObject:
            live.append((item, element))
        else:  # went with an earlier deletion (e.g. a door with its wall)
            results[item["key"]] = {"status": "deleted", "reason": u""}
    if not live:
        return True, []
    recorder = FailureRecorder()
    transaction = Transaction(doc, name)
    recorder.attach(transaction)
    transaction.Start()
    try:
        doc.Delete(List[ElementId]([element.Id for _, element in live]))
        status = transaction.Commit()
    except Exception as exc:
        if transaction.HasStarted() and not transaction.HasEnded():
            transaction.RollBack()
        return False, [u"{0}".format(exc)]
    if status != TransactionStatus.Committed:
        return False, recorder.errors or [u"Revit rolled the change back."]
    for item, _ in live:
        results[item["key"]] = {"status": "deleted", "reason": u""}
    return True, []


def _run_deletes(doc, entries, results):
    if not entries:
        return False
    name = u"{0}: delete {1} element{2}".format(
        config.TRANSACTION_PREFIX, len(entries),
        u"" if len(entries) == 1 else u"s")
    committed, _ = _delete(doc, name, entries, results)
    if committed:
        return False
    for entry in entries:  # one at a time so one bad element can't block all
        ok, errors = _delete(doc, u"{0}: delete element {1}".format(
            config.TRANSACTION_PREFIX, entry[0]["element_id"]), [entry],
            results)
        if not ok:
            results[entry[0]["key"]] = {
                "status": "failed",
                "reason": u"Revit error: " + u"; ".join(errors)}
    return True


def _group_name(n_edits, n_deletes):
    parts = []
    if n_edits:
        parts.append(u"{0} edit{1}".format(n_edits,
                                           u"" if n_edits == 1 else u"s"))
    if n_deletes:
        parts.append(u"{0} deletion{1}".format(
            n_deletes, u"" if n_deletes == 1 else u"s"))
    return u"{0}: {1}".format(config.TRANSACTION_PREFIX, u", ".join(parts))


def save(doc, items, keep_mine=False, deletes=()):
    """Run the save pipeline. Returns a dict for the window to apply."""
    resolver = ParamResolver(doc)
    results = OrderedDict()
    pending = []  # (item, element, param, raw)

    # 1-2: checks that need no transaction
    for item in items:
        element, param, problem = _check_item(doc, resolver, item)
        if problem:
            results[item["key"]] = {"status": "skipped",
                                    "reason": problem[1]}
            continue
        ok, raw, _, message = _new_value(doc, param, item)
        if not ok:
            results[item["key"]] = {"status": "skipped",
                                    "reason": u"Invalid value: " + message}
            continue
        current_raw, current_text = read_param(param, item["kind"])
        if not keep_mine and not V.values_equal(
                item["kind"], current_raw, item["base_raw"]):
            results[item["key"]] = {
                "status": "skipped", "conflict_text": current_text,
                "reason": u"Conflict: model value is now '{0}'.".format(
                    current_text)}
            continue
        pending.append((item, element, param, raw))

    to_delete = []  # (item, element)
    for item in deletes:
        element = doc.GetElement(make_eid(item["element_id"]))
        problem = _delete_problem(element)
        if problem and problem[0] == "gone":
            results[item["key"]] = {"status": "deleted", "reason": problem[1]}
        elif problem:
            results[item["key"]] = {"status": "skipped", "reason": problem[1]}
        else:
            to_delete.append((item, element))

    # 3-4: worksharing
    borrowed = 0
    if doc.IsWorkshared and (pending or to_delete):
        targets = OrderedDict()
        for item, element, _, _ in pending:
            targets[item["target_id"]] = element
        for item, element in to_delete:
            targets[item["element_id"]] = element
        before = dict((t, _owner(doc, e.Id)[0]) for t, e in targets.items())
        ids = List[ElementId]([make_eid(t) for t in targets])
        checked = set(eid_value(i) for i in
                      WorksharingUtils.CheckoutElements(doc, ids))
        borrowed = sum(1 for t, status in before.items() if t in checked
                       and status != CheckoutStatus.OwnedByCurrentUser)

        def blocked(target, element):
            if target not in checked:
                return u"Owned by {0}.".format(_owner(doc, element.Id)[1])
            updates = WorksharingUtils.GetModelUpdatesStatus(doc, element.Id)
            if updates == ModelUpdatesStatus.UpdatedInCentral:
                return u"Needs Reload Latest."
            if updates == ModelUpdatesStatus.DeletedInCentral:
                return u"Deleted in central."
            return None

        kept = []
        for entry in pending:
            reason = blocked(entry[0]["target_id"], entry[1])
            if reason:
                results[entry[0]["key"]] = {"status": "skipped",
                                            "reason": reason}
            else:
                kept.append(entry)
        pending = kept
        kept = []
        for entry in to_delete:
            reason = blocked(entry[0]["element_id"], entry[1])
            if reason:
                results[entry[0]["key"]] = {"status": "skipped",
                                            "reason": reason}
            else:
                kept.append(entry)
        to_delete = kept

    # 5-9: write, then delete, as one undo step
    fallback = False
    if pending or to_delete:
        name = _group_name(len(pending), len(to_delete))
        group = TransactionGroup(doc, name)
        group.Start()
        try:
            if pending:
                work = [(item, param, raw) for item, _, param, raw in pending]
                committed, _ = _write(doc, name, work, results)
                if not committed:
                    fallback = True
                    by_target = OrderedDict()
                    for entry in work:
                        by_target.setdefault(entry[0]["target_id"],
                                             []).append(entry)
                    for target, entries in by_target.items():
                        ok, errors = _write(doc, u"{0}: element {1}".format(
                            config.TRANSACTION_PREFIX, target), entries,
                            results)
                        if not ok:
                            for item, _, _ in entries:
                                results[item["key"]] = {
                                    "status": "failed",
                                    "reason": u"Revit error: " + u"; ".join(
                                        errors)}
            if _run_deletes(doc, to_delete, results):
                fallback = True
            touched = [e[0]["key"] for e in pending] + [
                e[0]["key"] for e in to_delete]
            if any(results.get(key, {}).get("status") in SUCCESS
                   for key in touched):
                group.Assimilate()
            else:
                group.RollBack()
        except Exception:
            if group.HasStarted() and not group.HasEnded():
                group.RollBack()
            raise

    # 9: read back saved values
    for item, element, param, _ in pending:
        outcome = results.get(item["key"])
        if outcome and outcome["status"] in ("saved", "warning"):
            fresh = resolver.get(doc.GetElement(make_eid(item["target_id"])),
                                 item["param_id"])
            if fresh is not None:
                outcome["raw"], outcome["text"] = read_param(fresh,
                                                             item["kind"])
    deleted = sum(1 for item in deletes
                  if results.get(item["key"], {}).get("status") == "deleted")
    return {"results": results, "borrowed": borrowed, "fallback": fallback,
            "deleted": deleted}
