# -*- coding: utf-8 -*-
"""Which sheets are ticked, kept between runs for the Revit session,
like Revit's own in-session sheet selection. Pure Python, except
remember()/recall(), which keep the list in the Revit process
(System.AppDomain data) so it outlives pyRevit's script engine but not
Revit itself.

    ticks = initial(recall(doc_key), in_session_numbers)
    remember(doc_key, ticked_numbers)
"""
PREFIX = u"flylow_printset.ticks|"


def doc_key(path, title):
    """One key per open model: its path, or its title when unsaved."""
    return (path or title or u"").strip().lower()


def encode(numbers):
    return u"\n".join(n for n in numbers if n)


def decode(text):
    return [n for n in (text or u"").split(u"\n") if n]


def initial(remembered, in_session):
    """Ticks to start with: this tool's last ticks in this session,
    else Revit's in-session selection, else none."""
    if remembered is not None:
        return list(remembered)
    return sorted(in_session or ())


def set_name_problem(name, existing):
    """(problem text or None, replaces an existing set?)"""
    name = (name or u"").strip()
    if not name:
        return u"Type a name for the sheet set.", False
    if any(c in name for c in u"{}[]|;<>?`~"):
        return (u"A sheet set name can't contain { } [ ] | ; < > ? ` or ~.",
                False)
    low = dict((n.lower(), n) for n in existing or ())
    return None, name.lower() in low


def remember(key, numbers):
    try:
        from System import AppDomain
        AppDomain.CurrentDomain.SetData(PREFIX + key, encode(numbers))
    except Exception:
        pass


def recall(key):
    """The last ticks for this model in this Revit session, or None."""
    try:
        from System import AppDomain
        data = AppDomain.CurrentDomain.GetData(PREFIX + key)
    except Exception:
        return None
    return None if data is None else decode(u"{0}".format(data))
