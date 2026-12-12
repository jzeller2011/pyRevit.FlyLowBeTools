# -*- coding: utf-8 -*-
"""Boundary rules and saved settings for Area Boundaries. Pure Python.

The room engine reports each edge on the wall's finish face that looks
into the room. A rule says how far to push that edge outward:

    face toward the room ......... 0
    wall centreline .............. width / 2
    face away from the room ...... width

Exterior walls (Function = Exterior) use the exterior setting; every other
Function uses the interior setting. Edges with no wall (room separation
lines, columns) stay where they are.
"""
import json

EXTERIOR = (
    ("exterior_face", u"Exterior face"),
    ("interior_face", u"Interior face"),
    ("centerline", u"Centerline"),
)
INTERIOR = (
    ("centerline", u"Centerline"),
    ("both_faces", u"Face (both sides)"),
)
DEFAULTS = {"exterior": "exterior_face", "interior": "centerline",
            "tag": True}

_FRACTION = {
    "interior_face": 0.0,   # the face the room sees
    "both_faces": 0.0,      # each room keeps its own face
    "centerline": 0.5,
    "exterior_face": 1.0,   # the far face
}


def offset_for(is_exterior, width, rules):
    """Outward distance for one edge. width None = not a wall."""
    if not width or width <= 0:
        return 0.0
    choice = rules["exterior"] if is_exterior else rules["interior"]
    return width * _FRACTION.get(choice, 0.0)


def clean(rules):
    """Saved rules with anything missing or unknown set to the default."""
    out = dict(DEFAULTS)
    if isinstance(rules, dict):
        if rules.get("exterior") in dict(EXTERIOR):
            out["exterior"] = rules["exterior"]
        if rules.get("interior") in dict(INTERIOR):
            out["interior"] = rules["interior"]
        if isinstance(rules.get("tag"), bool):
            out["tag"] = rules["tag"]
    return out


def load(text):
    """{scheme name: rules} from the saved JSON; {} if unreadable."""
    try:
        data = json.loads(text) if text else {}
    except (TypeError, ValueError):
        return {}
    schemes = data.get("schemes") if isinstance(data, dict) else None
    if not isinstance(schemes, dict):
        return {}
    return dict((k, clean(v)) for k, v in schemes.items())


def dump(saved):
    return json.dumps({"schemes": saved}, sort_keys=True)


def for_scheme(saved, scheme_name):
    """The remembered rules for a scheme, or the defaults."""
    return clean(saved.get(scheme_name))


def remember(saved, scheme_name, rules):
    out = dict(saved)
    out[scheme_name] = clean(rules)
    return out
