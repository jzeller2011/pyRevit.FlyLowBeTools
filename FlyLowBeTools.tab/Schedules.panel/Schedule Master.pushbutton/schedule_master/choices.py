"""Value lists for cells that pick from a list, as Revit's schedule does.

Pure Python, 2/3 compatible. Revit gives some parameters a dropdown:

- List only (Workset, Phase, Level, Material...): the parameter stores a
  number or an element id, and the schedule shows a name. Only names on the
  list are accepted. `Choices` holds that list and matches typed or pasted
  names to the stored value.
- List plus typing (Comments and other text): a dropdown of the values
  already used in the column, and anything can be typed. `suggestions`
  builds that list; nothing is checked against it.

Yes/No cells use values.parse_yesno, which already reads Yes/No, 1/0 and
True/False.
"""
import re

from schedule_master import values as V

# Most suggestions offered in a text cell's dropdown.
SUGGESTION_LIMIT = 200


def _norm(text):
    """Case- and space-insensitive form of a name, for matching."""
    return u" ".join((text or u"").split()).lower()


def _natural_key(text):
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", text or u"")]


class Choices(object):
    """A list-only value list: [(raw, label)] in the order Revit lists them.

    `noun` names one item in messages ("workset", "phase"...).
    """

    def __init__(self, items, noun=u"value"):
        self.items = []
        self.noun = noun
        self._by_name = {}
        self._by_raw = {}
        for raw, label in items:
            label = label if label is not None else u""
            if raw in self._by_raw:
                continue
            self.items.append((raw, label))
            self._by_raw[raw] = label
            self._by_name.setdefault(_norm(label), raw)

    def add(self, raw, label):
        """Append an item (for instance the "None" or "Unconnected" value
        Revit shows for an empty element reference)."""
        if raw not in self._by_raw:
            self.items.append((raw, label))
            self._by_raw[raw] = label
            self._by_name.setdefault(_norm(label), raw)

    def __len__(self):
        return len(self.items)

    def labels(self):
        return [label for _, label in self.items]

    def label(self, raw):
        """Label of a stored value, or None when it isn't on the list."""
        return self._by_raw.get(raw)

    def has_raw(self, raw):
        return raw in self._by_raw

    def match(self, text):
        """Parsed for typed or pasted text: the item whose name matches,
        ignoring case and extra spaces, else a failure saying why."""
        raw = self._by_name.get(_norm(text))
        if raw is None or not (text or u"").strip():
            return V.Parsed(False, text=text, message=self.reject_message(
                text))
        return V.Parsed(True, raw, self._by_raw[raw])

    def reject_message(self, text):
        shown = (text or u"").strip()
        if not shown:
            return u"Pick a {0} from the list.".format(self.noun)
        return (u"'{0}' isn't a {1} in this model. Pick one from the list."
                .format(shown, self.noun))

    def accepts_spec(self, spec):
        """(raw, label) when a copied value spec names an item exactly (its
        raw value and its label both match), else None. Checking the label
        too stops a plain number copied from another column (say 3) from
        landing on whichever item happens to have id 3."""
        if spec is None or spec[0] != "raw":
            return None
        label = self._by_raw.get(spec[2])
        if label is None or _norm(label) != _norm(spec[3]):
            return None
        return spec[2], label


def observed_choices(cells, noun=u"value"):
    """A list-only Choices for an integer parameter that Revit shows as a
    name (an enumeration such as a wall's Function), built from the values
    the column already holds, or None when it shows plain numbers.

    The API has no general way to list an enumeration's options, so only
    values already used in the column are offered.
    """
    pairs, named = [], False
    for cell in cells:
        if cell.kind != V.KIND_INTEGER or cell.raw is None:
            continue
        text = cell.text or u""
        if text.strip() and not V.parse_integer(text).ok:
            named = True  # "Interior", not "1,000"
        pairs.append((cell.raw, text))
    if not named:
        return None
    pairs.sort(key=lambda pair: _natural_key(pair[1]))
    return Choices(pairs, noun)


def suggestions(texts, limit=SUGGESTION_LIMIT):
    """Distinct non-blank texts, naturally sorted, for a text cell's
    dropdown. Spellings that differ only in case or spacing are kept,
    because Revit keeps them apart too."""
    seen, found = set(), []
    for text in texts:
        if not text or not text.strip() or text in seen:
            continue
        seen.add(text)
        found.append(text)
    found.sort(key=_natural_key)
    return found[:limit]


# Element id number Revit uses for "no element" (InvalidElementId).
NO_ELEMENT = -1

ELEMENT_LOCK = (u"This kind of element reference can't be edited here "
                u"yet (only Workset, Phase, Level and Material are).")


def settle_columns(columns, rows):
    """Finish the editors once every row is read.

    - An element-reference column with no list stays locked.
    - A list column also offers the empty value its cells show (a level
      that's "Unconnected", a phase that's "None"), so it can be put back.
    - An integer column that shows names (an enumeration) gets a list of
      the names it already holds.
    """
    for c, column in enumerate(columns):
        if column.lock_reason or getattr(column, "virtual", False):
            continue
        cells = [row.cells[c] for row in rows]
        if column.kind == V.KIND_ELEMENT:
            if column.choices is None:
                for cell in cells:
                    if cell.kind == V.KIND_ELEMENT and not cell.lock:
                        cell.lock = ELEMENT_LOCK
                continue
            for cell in cells:
                if (cell.kind == V.KIND_ELEMENT and cell.raw == NO_ELEMENT
                        and not column.choices.has_raw(NO_ELEMENT)):
                    column.choices.add(NO_ELEMENT, cell.text or u"(none)")
        elif column.kind == V.KIND_INTEGER and column.choices is None:
            column.choices = observed_choices(cells)
