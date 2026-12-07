"""Value kinds, parsing and comparison. Pure Python, 2/3 compatible."""
from __future__ import division

from schedule_master import config

KIND_STRING = "string"
KIND_INTEGER = "integer"
KIND_YESNO = "yesno"
KIND_DOUBLE = "double"
# An element reference (Phase, Level, Material...): raw is the element id
# number. Editable only through a list of choices (see choices.py); the
# reader locks it when it has none.
KIND_ELEMENT = "element"
KIND_NONE = "none"  # not editable (no storage, calculated)

EDITABLE_KINDS = (KIND_STRING, KIND_INTEGER, KIND_YESNO, KIND_DOUBLE,
                  KIND_ELEMENT)

INT_MIN = -2 ** 31
INT_MAX = 2 ** 31 - 1

_YES = ("yes", "y", "true", "t", "1", "x", "on")
_NO = ("no", "n", "false", "f", "0", "off")


class Parsed(object):
    """Result of parsing text: ok, raw value, display text, message."""

    __slots__ = ("ok", "raw", "text", "message")

    def __init__(self, ok, raw=None, text=u"", message=u""):
        self.ok = ok
        self.raw = raw
        self.text = text
        self.message = message

    def __repr__(self):
        return "Parsed(ok={0!r}, raw={1!r}, text={2!r}, message={3!r})".format(
            self.ok, self.raw, self.text, self.message)


def yesno_text(raw):
    """Display text for a Yes/No integer."""
    return u"Yes" if raw else u"No"


def parse_integer(text):
    """Parse a whole number. Accepts thousands separators and a leading +."""
    cleaned = (text or u"").strip().replace(u",", u"")
    if not cleaned:
        return Parsed(False, text=text, message=u"A number can't be blank.")
    try:
        if u"." in cleaned:
            number = float(cleaned)
            if number != int(number):
                raise ValueError
            value = int(number)
        else:
            value = int(cleaned)
    except (ValueError, OverflowError):
        return Parsed(False, text=text,
                      message=u"'{0}' is not a whole number.".format(text))
    if value < INT_MIN or value > INT_MAX:
        return Parsed(False, text=text, message=u"Number is out of range.")
    return Parsed(True, value, u"{0}".format(value))


def parse_yesno(text):
    """Parse Yes/No, Y/N, True/False, 1/0, X/blank-is-invalid."""
    cleaned = (text or u"").strip().lower()
    if cleaned in _YES:
        return Parsed(True, 1, yesno_text(1))
    if cleaned in _NO:
        return Parsed(True, 0, yesno_text(0))
    return Parsed(False, text=text,
                  message=u"Use Yes or No (also Y/N, 1/0, True/False).")


def parse_local(kind, text):
    """Parse text for kinds that need no Revit units. Doubles return None."""
    if kind == KIND_STRING:
        value = text if text is not None else u""
        return Parsed(True, value, value)
    if kind == KIND_INTEGER:
        return parse_integer(text)
    if kind == KIND_YESNO:
        return parse_yesno(text)
    if kind == KIND_DOUBLE:
        if not (text or u"").strip():
            return Parsed(False, text=text,
                          message=u"This value can't be blank in Revit.")
        return None
    return Parsed(False, text=text, message=u"This value can't be edited.")


def values_equal(kind, a, b):
    """Compare raw values; doubles use a relative tolerance."""
    if kind == KIND_DOUBLE:
        if a is None or b is None:
            return a is None and b is None
        scale = max(1.0, abs(a), abs(b))
        return abs(a - b) <= config.DOUBLE_TOLERANCE * scale
    if kind == KIND_STRING:
        return (a or u"") == (b or u"")
    return a == b


def big_change(old, new, factor=None):
    """True when a double changes by more than `factor` either way."""
    factor = factor or config.LENGTH_CHANGE_FACTOR
    if old is None or new is None:
        return False
    old_abs, new_abs = abs(old), abs(new)
    if old_abs == 0 or new_abs == 0:
        return False
    ratio = new_abs / old_abs
    return ratio > factor or ratio < 1.0 / factor
