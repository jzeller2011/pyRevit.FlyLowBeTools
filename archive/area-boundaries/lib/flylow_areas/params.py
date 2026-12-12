# -*- coding: utf-8 -*-
"""Area parameter fields in the opening window. Pure Python.

Each field is a dict: {"key", "name", "kind"} where kind is one of
text | integer | number | yesno. A blank field (or an unset Yes/No box)
leaves that parameter alone. Numbers with units are parsed by Revit
(UnitFormatUtils) through the `parse_number` callback, so "12' 6\"" works
the same as it does in the Properties palette.
"""

KINDS = ("text", "integer", "number", "yesno")


def is_blank(value):
    return value is None or (not isinstance(value, bool)
                             and u"{0}".format(value).strip() == u"")


def parse(kind, raw, parse_number=None):
    """(ok, value). value None means leave the parameter alone."""
    if kind == "yesno":
        if raw is None:
            return True, None
        return True, 1 if raw else 0
    if is_blank(raw):
        return True, None
    text = u"{0}".format(raw).strip()
    if kind == "text":
        return True, u"{0}".format(raw)
    if kind == "integer":
        try:
            return True, int(text)
        except ValueError:
            return False, None
    if kind == "number":
        if parse_number is not None:
            return parse_number(text)
        try:
            return True, float(text)
        except ValueError:
            return False, None
    return False, None


def collect(fields, raw_values, parse_number=None):
    """Check every field. Returns (values, bad): values maps key -> parsed
    value for the fields to write; bad lists the names that didn't parse."""
    values, bad = {}, []
    for field in fields:
        ok, value = parse(field["kind"], raw_values.get(field["key"]),
                          parse_number)
        if not ok:
            bad.append(field["name"])
        elif value is not None:
            values[field["key"]] = value
    return values, bad


def sort_fields(fields):
    return sorted(fields, key=lambda f: f["name"].lower())
