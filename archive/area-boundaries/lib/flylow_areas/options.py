# -*- coding: utf-8 -*-
"""Design options: which room-bounding elements to swap so the room engine
sees what the area plan shows. Pure Python.

A room in the main model is bounded by the main model plus the primary
option of every option set. When an area plan shows a secondary option,
the tool stands that option in for the primary one inside a throwaway
transaction: it deletes the primary option's room-bounding elements of
that set and copies the shown option's ones into the main model, reads
the rooms, then rolls everything back.

Elements here are plain dicts so the choice can be tested without Revit:

    {"id": 12, "option": 5 or None, "primary": bool, "set": 3 or None,
     "visible": bool}

option is the element's design option id (None = main model), primary
whether that option is its set's primary, set the option set id (None if
unknown), visible whether the element shows in the area plan.
"""


def shown_options(elements):
    """Secondary options the plan shows: {option id: set id or None}."""
    shown = {}
    for e in elements:
        if e["visible"] and e["option"] is not None and not e["primary"]:
            shown.setdefault(e["option"], e["set"])
    return shown


def stand_in(elements):
    """(ids to delete, ids to copy) so main-model rooms see the plan's
    options. Both empty when the plan shows only primary options."""
    shown = shown_options(elements)
    if not shown:
        return [], []
    sets = set(s for s in shown.values() if s is not None)
    unknown_set = any(s is None for s in shown.values())
    delete, copy = [], []
    for e in elements:
        if e["option"] is None:
            continue
        if e["option"] in shown:
            copy.append(e["id"])
        elif e["primary"]:
            # The primary of a set the plan swaps out. If a shown option's
            # set can't be read, fall back to "primary but not shown".
            if e["set"] in sets or (unknown_set and not e["visible"]):
                delete.append(e["id"])
    return delete, copy
