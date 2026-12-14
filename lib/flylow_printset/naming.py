# -*- coding: utf-8 -*-
"""Name patterns and sheet-file matching. Pure Python (2/3).

Patterns are plain text with {tokens}, for example
    "{number} - {name}"                 a sheet's file name
    "{date} {description}"              an issuance folder
A token can carry a date format: {date:%Y%m%d}. Unknown tokens become "".

Tokens (all optional except {number} in the sheet file pattern):
    {number} {name}           sheet number and name
    {rev} {revdate} {revdesc} the sheet's current revision
    {date}                    issue date (default format YYYY-MM-DD)
    {description}             issuance description typed in the window
    {project} {projectname}   project number and name
    {set}                     master set name
"""
import fnmatch
import re

TOKEN = re.compile(r"\{(\w+)(?::([^{}]*))?\}")
BAD_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
SPACES = re.compile(r"\s+")
DATE_FORMAT = "%Y-%m-%d"
MAX_NAME = 150          # file or folder name; keeps paths under 260 (GUESS)

TOKENS = (u"number", u"name", u"rev", u"revdate", u"revdesc", u"date",
          u"description", u"project", u"projectname", u"set")


def render(pattern, values, today=None, date_format=None):
    """Fill a pattern's tokens. `values` maps token -> text; `today` is a
    datetime.date used for {date}, in its own :format if it has one,
    else `date_format` (the project's setting), else YYYY-MM-DD."""
    default = str(date_format or DATE_FORMAT)

    def repl(match):
        key, fmt = match.group(1).lower(), match.group(2)
        if key == u"date" and today is not None:
            try:
                return _text(today.strftime(str(fmt or default)))
            except Exception:
                return _text(today.strftime(DATE_FORMAT))
        return _text(values.get(key, u""))
    return TOKEN.sub(repl, pattern or u"")


def clean(name):
    """A name Windows accepts: bad characters -> '-', spaces collapsed,
    no trailing dots or spaces, at most MAX_NAME characters."""
    name = BAD_CHARS.sub(u"-", _text(name))
    name = SPACES.sub(u" ", name).strip()
    # drop separators left dangling by empty tokens: "A1.01 -  - " -> "A1.01"
    name = re.sub(r"(\s*[-_]\s*)+$", u"", name)
    name = re.sub(r"^(\s*[-_]\s*)+", u"", name)
    name = name[:MAX_NAME].rstrip(u". ")
    return name


def file_name(pattern, values, today=None, date_format=None):
    return clean(render(pattern, values, today, date_format))


DATE_CHOICES = (                  # (strftime format, label) for Settings
    ("%Y%m%d", u"YYYYMMDD (20261212)"),
    ("%Y-%m-%d", u"YYYY-MM-DD (2026-12-12)"),
    ("%y%m%d", u"YYMMDD (261212)"),
    ("%Y.%m.%d", u"YYYY.MM.DD (2026.12.12)"),
    ("%m-%d-%Y", u"MM-DD-YYYY (12-12-2026)"),
)


def show_date(day, date_format=None):
    return _text(day.strftime(str(date_format or DATE_FORMAT)))


def parse_date(text, date_format=None):
    """A typed date in the project's format, or YYYY-MM-DD, or YYYYMMDD;
    None when it's none of those."""
    import datetime
    text = (text or u"").strip()
    for fmt in (date_format, "%Y-%m-%d", "%Y%m%d"):
        if not fmt:
            continue
        try:
            return datetime.datetime.strptime(text, str(fmt)).date()
        except ValueError:
            continue
    return None


def pattern_problems(pattern, need_number=False):
    """Messages for a pattern that can't work (empty list when fine)."""
    found = []
    if not (pattern or u"").strip():
        return [u"The pattern is empty."]
    for match in TOKEN.finditer(pattern):
        if match.group(1).lower() not in TOKENS:
            found.append(u"Unknown token {{{0}}}.".format(match.group(1)))
    if need_number and u"{number}" not in pattern.lower():
        found.append(u"The sheet file pattern must contain {number}, so "
                     u"each file can be matched to its sheet.")
    return found


# ----- matching files to sheets ----------------------------------------------

def number_key(number):
    """How a sheet number appears in a file name: cleaned, lower case."""
    return clean(number).lower()


class SheetMatcher(object):
    """Tells which sheet a PDF belongs to, from its file name only.

    1. The sheet file pattern, read backwards: "{number} - {name}" finds
       the number before " - ".
    2. Otherwise the name must START with a known sheet number, followed
       by the end of the name, a space, "-", "_" or "(" (not "." so that
       "A1" never claims "A1.01 ..."). Longest number wins.
    Names matching an exclude pattern (wildcards, e.g. "*Combined*") are
    ignored first, as are files that match no known sheet number, such as
    a combined issuance PDF named after the issuance.
    """

    def __init__(self, numbers, pattern=u"{number}", exclude=u""):
        self.keys = {}
        for n in numbers:
            k = number_key(n)
            if k:
                self.keys.setdefault(k, n)
        self.by_length = sorted(self.keys, key=len, reverse=True)
        self.regex = pattern_regex(pattern)
        self.exclude = split_list(exclude)

    def excluded(self, filename):
        low = filename.lower()
        return any(fnmatch.fnmatch(low, p.lower()) for p in self.exclude)

    def match(self, filename):
        """Sheet number for a file name, or None."""
        stem = filename[:-4] if filename.lower().endswith(u".pdf") \
            else filename
        if self.regex is not None:
            m = self.regex.match(stem)
            if m:
                k = m.group("number").strip().lower()
                if k in self.keys:
                    return self.keys[k]
        low = stem.lower()
        for k in self.by_length:
            if low.startswith(k):
                rest = low[len(k):]
                if not rest or rest[0] in u" -_(":
                    return self.keys[k]
        return None


def pattern_regex(pattern):
    """Regex for a file stem made by `pattern`, capturing (?P<number>)."""
    if not pattern or u"{number}" not in pattern.lower():
        return None
    parts, pos, seen = [], 0, False
    for m in TOKEN.finditer(pattern):
        parts.append(_literal(pattern[pos:m.start()]))
        if m.group(1).lower() == u"number" and not seen:
            parts.append(u"(?P<number>.+?)")
            seen = True
        else:
            parts.append(u".*?")
        pos = m.end()
    parts.append(_literal(pattern[pos:]))
    regex = u"".join(parts)
    try:
        return re.compile(u"^" + regex + u"$", re.IGNORECASE)
    except re.error:
        return None


def _literal(text):
    """Regex for pattern text between tokens; any run of spaces is loose."""
    words = BAD_CHARS.sub(u"-", text).split()
    loose = r"\s*"
    core = loose.join(re.escape(w) for w in words)
    if not words:
        return loose if text else u""
    return (loose if text[:1].isspace() else u"") + core + \
        (loose if text[-1:].isspace() else u"")


def split_list(text):
    """'a; b, c' or one per line -> ['a', 'b', 'c']."""
    items = re.split(r"[;,\n]", _text(text))
    return [i.strip() for i in items if i.strip()]


# ----- sorting -----------------------------------------------------------------

def natural_key(text):
    """'A10.01' after 'A2.01'."""
    return [(0, int(p), u"") if p.isdigit() else (1, 0, p.lower())
            for p in re.split(r"(\d+)", _text(text)) if p]


def _text(value):
    if value is None:
        return u""
    try:
        return unicode(value)       # noqa: F821  (IronPython / Py2)
    except NameError:
        return str(value)
