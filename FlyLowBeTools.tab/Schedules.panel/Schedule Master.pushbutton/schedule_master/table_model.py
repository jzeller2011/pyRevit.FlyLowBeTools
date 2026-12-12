"""The editable table: rows, cells, edits, undo, paste, fill, diff.

Pure Python, 2/3 compatible, no Revit or .NET imports, so it is unit-tested
outside Revit. Coordinates: `r` and `c` are model indexes. The UI works in
visible coordinates (`vr`, `vc`) because the grid can be sorted, filtered and
its columns are displayed in field order; it passes `vis_rows` / `vis_cols`
lists that map visible positions to model indexes.

A value spec describes what to write into a cell:
    ("text", text)                 typed or pasted text, parsed per cell kind
    ("raw", kind, raw, text)       an exact model value (copy, fill)
    None                           no single value (a grouped cell that
                                   varies); writing it is skipped

Rows and display rows: `self.rows` holds one Row per element and edits are
always stored per element, keyed (r, c). The grid shows display rows
(`g`): one per element when itemized, or one per group of elements that
share the schedule's sort/group values when not (like Revit's "Itemize
every instance" off). Public methods that take a row index take a display
row; the `_name` helpers work on element rows. Result.keys are element
keys; `display_keys()` maps them to grid rows.
"""
from schedule_master import config, qa
from schedule_master import values as V
from schedule_master.choices import suggestions
from schedule_master.series import line_filler

# Edit states
OK = "ok"
PENDING = "pending"      # double typed as text, waiting for Revit to parse
INVALID = "invalid"
CONFLICT = "conflict"    # model changed since the edit was made
SKIPPED = "skipped"      # a save skipped or failed it

SAVEABLE_STATES = (OK, PENDING, CONFLICT, SKIPPED)

# Shown in a grouped cell whose elements hold different values.
VARIES = u"<varies>"

# How a column's cells are edited, matching Revit's schedule:
EDITOR_TEXT = "text"        # plain typing (numbers, lengths)
EDITOR_SUGGEST = "suggest"  # text: values used in the column, or type any
EDITOR_LIST = "list"        # list only (Workset, Phase, Level, Material...)
EDITOR_CHECK = "check"      # Yes/No: a checkbox

DELETED_LOCK = (u"Marked for deletion. Press Delete again or Ctrl+Z to "
                u"restore it.")
GONE_LOCK = u"Deleted from the model."

# Which state a grouped cell shows when its elements differ. "deleted",
# "left" and "locked" show only when every element has them; the others
# show when any element does.
STATE_PRIORITY = (u"deleted", u"invalid", u"conflict", u"skipped",
                  u"pending", u"edited", u"left", u"locked", u"owned")
ALL_MEMBERS_STATES = (u"deleted", u"left", u"locked")


def full_rows(selected, n_cols):
    """Visible rows of a selection made only of whole rows, else [].

    A row counts as whole when every visible column in it is selected (the
    grid selects a whole row when you click its row header).
    """
    if not selected or n_cols <= 0:
        return []
    by_row = {}
    for vr, vc in selected:
        by_row.setdefault(vr, set()).add(vc)
    if all(len(cols) >= n_cols for cols in by_row.values()):
        return sorted(by_row)
    return []


class Column(object):
    """One grid column: a schedule field (visible or hidden), a parameter
    added from the pane (`extra`, tool only), or one of the tool's own
    read-only columns (`virtual`: In schedule, Scheme)."""

    def __init__(self, index, heading, field_id=None, param_id=None,
                 is_type=False, kind=V.KIND_NONE, lock_reason=None,
                 is_count=False, key=None):
        self.index = index
        # Identity across reloads (refresh, pane and filter changes).
        if key is None and field_id is not None:
            key = u"f{0}".format(field_id)
        self.key = key
        self.extra = False         # added from the parameter pane
        self.hidden_field = False  # a schedule field marked hidden
        self.virtual = False       # the tool's own column (In schedule...)
        self.shown = True          # shown in the grid (pane check)
        self.is_count = is_count  # Revit "Count" field: shows the group size
        self.spec = None          # unit spec TypeId for doubles (set by reader)
        self.field_type = u""     # ScheduleFieldType name (set by reader)
        self.heading = heading
        self.field_id = field_id
        self.param_id = param_id
        self.is_type = is_type
        self.kind = kind
        self.lock_reason = lock_reason
        # List-only values (choices.Choices) for Workset, Phase, Level...
        # Set by the reader; None for every other column.
        self.choices = None


class Cell(object):
    """A model value: raw value, display text, kind, lock reason."""

    __slots__ = ("raw", "text", "kind", "lock")

    def __init__(self, raw=None, text=u"", kind=V.KIND_NONE, lock=None):
        self.raw = raw
        self.text = text if text is not None else u""
        self.kind = kind
        self.lock = lock


class Row(object):
    """One element."""

    def __init__(self, element_id, unique_id=None, type_id=None, cells=None,
                 owner=None, in_group=False, group_key=None):
        self.element_id = element_id
        self.unique_id = unique_id if unique_id is not None else element_id
        self.type_id = type_id
        self.cells = cells or []
        self.owner = owner
        self.in_group = in_group
        self.left = False  # not listed by the Revit schedule
        # Why the schedule doesn't list it (filter labels, other scheme).
        self.excluded = []
        self.gone = False  # deleted from the model by a save
        # Values of the schedule's sort/group fields; rows with equal keys
        # share a display row when the grid isn't itemized.
        self.group_key = group_key


class Edit(object):
    """A pending change to one cell."""

    __slots__ = ("raw", "text", "state", "message", "base_raw")

    def __init__(self, raw, text, state=OK, message=u"", base_raw=None):
        self.raw = raw
        self.text = text
        self.state = state
        self.message = message
        self.base_raw = base_raw

    def same_as(self, other):
        return (other is not None and self.raw == other.raw
                and self.text == other.text and self.state == other.state
                and self.message == other.message)

    def copy(self, **changes):
        clone = Edit(self.raw, self.text, self.state, self.message,
                     self.base_raw)
        for key, value in changes.items():
            setattr(clone, key, value)
        return clone


class Result(object):
    """What an operation changed, for the UI to redraw and report."""

    def __init__(self):
        self.keys = set()
        self.counts = {"changed": 0, "locked": 0, "overflow": 0,
                       "not_cleared": 0, "type_rows": 0, "varies": 0,
                       "deleted": 0, "restored": 0, "in_group": 0}

    def summary(self):
        """Short status-bar text, or empty when nothing worth saying."""
        parts = []
        c = self.counts
        if c["locked"]:
            parts.append(u"{0} locked cell(s) skipped".format(c["locked"]))
        if c["overflow"]:
            parts.append(u"{0} value(s) past the grid edge dropped".format(
                c["overflow"]))
        if c["not_cleared"]:
            parts.append(u"{0} number or Yes/No cell(s) can't be blank, "
                         u"left unchanged".format(c["not_cleared"]))
        if c["type_rows"]:
            parts.append(u"type values also applied to {0} other row(s)"
                         .format(c["type_rows"]))
        if c["varies"]:
            parts.append(u"{0} cell(s) with differing values not copied"
                         .format(c["varies"]))
        if c["deleted"]:
            parts.append(u"{0} element(s) marked for deletion; Save & Update "
                         u"deletes them".format(c["deleted"]))
        if c["restored"]:
            parts.append(u"{0} element(s) restored".format(c["restored"]))
        if c["in_group"]:
            parts.append(u"{0} element(s) in model groups can't be deleted "
                         u"here".format(c["in_group"]))
        return u"; ".join(parts)


def plan_paste(block_h, block_w, selected, n_rows, n_cols):
    """Map a pasted block onto visible cells.

    Returns (targets, overflow): targets is a list of (vr, vc, br, bc).
    Rules: one value fills every selected cell; a block tiles the selection
    when the selection is an exact multiple of it; otherwise it pastes once
    from the selection's top-left cell, dropping what falls off the grid.
    """
    if not selected or block_h == 0 or block_w == 0:
        return [], 0
    if block_h == 1 and block_w == 1:
        return [(vr, vc, 0, 0) for vr, vc in selected], 0

    top = min(vr for vr, _ in selected)
    left = min(vc for _, vc in selected)
    sel_h = max(vr for vr, _ in selected) - top + 1
    sel_w = max(vc for _, vc in selected) - left + 1
    full_rect = len(set(selected)) == sel_h * sel_w

    targets, overflow = [], 0
    if (full_rect and (sel_h > block_h or sel_w > block_w)
            and sel_h % block_h == 0 and sel_w % block_w == 0):
        for dr in range(sel_h):
            for dc in range(sel_w):
                targets.append((top + dr, left + dc,
                                dr % block_h, dc % block_w))
        return targets, 0

    for br in range(block_h):
        for bc in range(block_w):
            vr, vc = top + br, left + bc
            if vr >= n_rows or vc >= n_cols:
                overflow += 1
            else:
                targets.append((vr, vc, br, bc))
    return targets, overflow


class TableModel(object):
    """Rows x columns of model values plus the user's pending edits."""

    def __init__(self, columns, rows, schedule_name=u"", schedule_id=None):
        self.columns = columns
        self.rows = rows
        self.schedule_name = schedule_name
        self.schedule_id = schedule_id
        self.edits = {}
        self.deleted = set()       # element rows marked for deletion
        self.delete_notes = {}     # element row -> why a save skipped it
        self.undo_stack = []
        self.redo_stack = []
        self._type_rows = {}
        for r, row in enumerate(rows):
            if row.type_id is not None:
                self._type_rows.setdefault(row.type_id, []).append(r)
        self.schedule_uid = None   # the schedule's UniqueId
        # QA/QC view (set by the reader; see qa.py).
        self.filters = []          # [{"index", "label"}] schedule filters
        self.disabled = set()      # filter indexes switched off
        self.available = []        # parameters the pane can add
        self.is_area = False       # an Areas schedule
        self.all_areas = False     # showing every area, across schemes
        self.area_scheme = u""
        self.listed_count = None   # elements the Revit schedule lists
        # Builder mode (see builder.py): the working view, its filters for
        # the pane, and saved parameters this model doesn't have.
        self.builder = None
        self.rules = []
        self.sorts = []            # [{"index", "label", "desc", "missing"}]
        self.missing = []
        self.category_count = None
        self.itemized = True
        self.groups = []
        self._group_of = []
        self.set_itemized(True)

    # ----- display rows -----------------------------------------------------

    def set_itemized(self, itemized):
        """One display row per element, or one per sort/group key."""
        self.itemized = bool(itemized)
        if self.itemized:
            groups = [[r] for r in range(len(self.rows))]
        else:
            index, groups = {}, []
            for r, row in enumerate(self.rows):
                # Rows the schedule doesn't list never merge with rows it
                # does.
                key = (row.group_key, row.left)
                if key not in index:
                    index[key] = len(groups)
                    groups.append([])
                groups[index[key]].append(r)
        self.groups = groups
        self._group_of = [0] * len(self.rows)
        for g, members in enumerate(groups):
            for r in members:
                self._group_of[r] = g

    def members(self, g):
        """Element rows shown in display row g."""
        return self.groups[g]

    def group_of(self, r):
        return self._group_of[r]

    def display_keys(self, keys):
        """Element keys (r, c) -> display keys (g, c)."""
        return set((self._group_of[r], c) for r, c in keys)

    def display_count(self):
        return len(self.groups)

    # ----- element-level reading --------------------------------------------

    def cell(self, r, c):
        return self.rows[r].cells[c]

    def _text(self, r, c):
        edit = self.edits.get((r, c))
        return edit.text if edit is not None else self.cell(r, c).text

    def _lock(self, r, c):
        """Why an element's cell can't be edited, or None."""
        column, cell, row = self.columns[c], self.cell(r, c), self.rows[r]
        if column.lock_reason:
            return column.lock_reason
        if row.gone:
            return GONE_LOCK
        if r in self.deleted:
            return DELETED_LOCK
        if cell.lock:
            return cell.lock
        if cell.kind not in V.EDITABLE_KINDS:
            return u"This kind of value can't be edited in v1."
        return None

    def _state(self, r, c):
        if r in self.deleted:
            return u"deleted"
        edit = self.edits.get((r, c))
        if edit is not None:
            return u"edited" if edit.state == OK else edit.state
        row = self.rows[r]
        if row.left or row.gone:
            return u"left"
        if self._lock(r, c):
            return u"locked"
        if row.owner:
            return u"owned"
        return u""

    def type_row_count(self, r):
        row = self.rows[r]
        if row.type_id is None:
            return 1
        return len(self._type_rows.get(row.type_id, [r]))

    def _tooltip(self, r, c):
        lines = []
        row, column = self.rows[r], self.columns[c]
        if r in self.deleted:
            lines.append(u"Marked for deletion: Save & Update deletes this "
                         u"element. Press Delete again or Ctrl+Z to restore "
                         u"it.")
            if r in self.delete_notes:
                lines.append(u"Last save skipped it: " + self.delete_notes[r])
        edit = self.edits.get((r, c))
        if edit is not None:
            cell = self.cell(r, c)
            if edit.state == OK:
                lines.append(u"Edited (was: {0})".format(cell.text or u"blank"))
            elif edit.message:
                lines.append(edit.message)
            elif edit.state == PENDING:
                lines.append(u"Checking this value with Revit...")
        reason = self._lock(r, c)
        if reason and reason != DELETED_LOCK:
            lines.append(u"Locked: " + reason)
        if row.owner:
            lines.append(u"Owned by {0}. Edits may be skipped at save."
                         .format(row.owner))
        if row.left and not row.gone:
            lines.append(qa.exclusion_text(row.excluded))
        if column.is_type and not reason:
            count = self.type_row_count(r)
            lines.append(u"Type parameter: affects {0} row(s) here and every "
                         u"instance of this type.".format(count))
        return u"\n".join(lines) if lines else None

    # ----- display-level reading --------------------------------------------

    def cell_text(self, g, c):
        members = self.groups[g]
        if self.columns[c].is_count:
            return u"{0}".format(len(members))
        first = self._text(members[0], c)
        for r in members[1:]:
            if self._text(r, c) != first:
                return VARIES
        return first

    def lock_reason(self, g, c):
        """Why a display cell can't be edited (every element locked), or
        None. Elements locked inside an editable group are skipped."""
        reasons = [self._lock(r, c) for r in self.groups[g]]
        return reasons[0] if all(reasons) else None

    def cell_state(self, g, c):
        """'', edited, locked, owned, invalid, conflict, pending, skipped,
        left, deleted."""
        members = self.groups[g]
        if len(members) == 1:
            return self._state(members[0], c)
        states = [self._state(r, c) for r in members]
        present = set(states)
        for state in STATE_PRIORITY:
            if state in ALL_MEMBERS_STATES:
                if all(s == state for s in states):
                    return state
            elif state in present:
                return state
        return u""

    def tooltip(self, g, c):
        """Hover text explaining a cell's state, or None."""
        members = self.groups[g]
        if len(members) == 1:
            return self._tooltip(members[0], c)
        n = len(members)
        column = self.columns[c]
        lines = [u"{0} elements share this row.".format(n)]
        if self.cell_text(g, c) == VARIES:
            lines.append(u"Their values differ. Typing or pasting a value "
                         u"sets it on all of them.")
        edited = [r for r in members if (r, c) in self.edits]
        if edited:
            lines.append(u"Edited on {0} of {1}.".format(len(edited), n))
            messages = set(self.edits[(r, c)].message for r in edited)
            messages.discard(u"")
            lines.extend(sorted(messages)[:3])
        reasons = [self._lock(r, c) for r in members]
        locked = [x for x in reasons if x]
        if locked and len(locked) == n:
            if locked[0] != DELETED_LOCK:
                lines.append(u"Locked: " + locked[0])
        elif locked:
            lines.append(u"{0} of {1} locked and left unchanged: {2}".format(
                len(locked), n, locked[0]))
        deleted = sum(1 for r in members if r in self.deleted)
        if deleted:
            lines.append(u"{0} of {1} marked for deletion.".format(deleted, n))
        owners = sorted(set(self.rows[r].owner for r in members
                            if self.rows[r].owner))
        if owners:
            lines.append(u"Some owned by {0}. Edits to them may be skipped "
                         u"at save.".format(u", ".join(owners)))
        if column.is_type and len(locked) < n:
            lines.append(u"Type parameter: also changes every instance of "
                         u"these types.")
        return u"\n".join(lines)

    def row_label(self, r):
        """Short text naming an element row (first non-blank value)."""
        for c, column in enumerate(self.columns):
            if column.virtual:
                continue
            text = self.cell(r, c).text
            if text and not column.is_count and text != u"(calculated)":
                return text
        return u"{0}".format(self.rows[r].element_id)

    # ----- edit construction ------------------------------------------------

    def _make_edit(self, r, c, spec):
        """Edit for writing `spec` into a cell, or None if it equals the model."""
        cell = self.cell(r, c)
        kind = cell.kind
        choices = self.columns[c].choices
        if choices is not None and kind in (V.KIND_INTEGER, V.KIND_ELEMENT):
            return self._choice_edit(cell, choices, spec)
        if spec[0] == "raw" and spec[1] == kind:
            raw, text = spec[2], spec[3]
            if V.values_equal(kind, raw, cell.raw):
                return None
            if kind == V.KIND_YESNO:
                text = V.yesno_text(raw)
            return Edit(raw, text, OK, base_raw=cell.raw)

        text = spec[3] if spec[0] == "raw" else spec[1]
        text = text if text is not None else u""
        parsed = V.parse_local(kind, text)
        if parsed is None:  # double: Revit parses it
            if text.strip() == cell.text.strip():
                return None
            return Edit(None, text, PENDING, base_raw=cell.raw)
        if not parsed.ok:
            return Edit(None, text, INVALID, parsed.message, base_raw=cell.raw)
        if V.values_equal(kind, parsed.raw, cell.raw):
            return None
        return Edit(parsed.raw, parsed.text, OK, base_raw=cell.raw)

    @staticmethod
    def _choice_edit(cell, choices, spec):
        """Edit for a list-only cell: the value must be on the list. A
        copied value is taken when it names a list item exactly; anything
        else is matched by name, and a name that isn't on the list becomes
        an invalid (red) edit that is never saved."""
        exact = choices.accepts_spec(spec)
        if exact is not None:
            raw, text = exact
        else:
            text = spec[3] if spec[0] == "raw" else spec[1]
            parsed = choices.match(text)
            if not parsed.ok:
                return Edit(None, text if text is not None else u"",
                            INVALID, parsed.message, base_raw=cell.raw)
            raw, text = parsed.raw, parsed.text
        if V.values_equal(cell.kind, raw, cell.raw):
            return None
        return Edit(raw, text, OK, base_raw=cell.raw)

    # ----- editors ----------------------------------------------------------

    def editor(self, c):
        """How column c is edited (EDITOR_*), or None when it's locked."""
        column = self.columns[c]
        if column.lock_reason or column.virtual:
            return None
        if column.choices is not None and column.kind in (
                V.KIND_INTEGER, V.KIND_ELEMENT):
            return EDITOR_LIST
        if column.kind == V.KIND_YESNO:
            return EDITOR_CHECK
        if column.kind == V.KIND_STRING:
            return EDITOR_SUGGEST
        if column.kind in (V.KIND_INTEGER, V.KIND_DOUBLE):
            return EDITOR_TEXT
        return None

    def dropdown(self, c):
        """Items for column c's dropdown: the list for list-only columns,
        Yes and No for Yes/No, the values already used for text columns,
        else []."""
        editor = self.editor(c)
        if editor == EDITOR_LIST:
            return self.columns[c].choices.labels()
        if editor == EDITOR_CHECK:
            return [V.yesno_text(1), V.yesno_text(0)]
        if editor == EDITOR_SUGGEST:
            return suggestions(self._text(r, c) for r in range(len(self.rows))
                               if not self.rows[r].gone)
        return []

    def accepts(self, c, text):
        """False when typed text would be refused outright: list-only and
        Yes/No columns take only values on their list, and Revit reverts
        anything else, so the editor does too. Other columns accept any
        text (bad numbers show red, as before)."""
        if text == VARIES:
            return True
        editor = self.editor(c)
        if editor == EDITOR_LIST:
            return self.columns[c].choices.match(text).ok
        if editor == EDITOR_CHECK:
            return V.parse_yesno(text).ok
        return True

    def reject_message(self, c, text):
        """Status text for typed text that accepts() refused."""
        column = self.columns[c]
        if column.choices is not None:
            return column.choices.reject_message(text) + u" Kept the " \
                u"original value."
        return (u"Use Yes or No (also Y/N, 1/0, True/False). Kept the "
                u"original value.")

    def toggle_yesno(self, g, c):
        """Checkbox click: flip a Yes/No display cell. A cell whose
        elements differ turns Yes, like ticking a part-filled box."""
        current = self.cell_text(g, c)
        return self.set_text(g, c, V.yesno_text(0) if current
                             == V.yesno_text(1) else V.yesno_text(1))

    def toggle_yesno_cells(self, selected, vis_rows, vis_cols):
        """Space: tick every selected Yes/No cell, or untick them all when
        every one is already ticked. Other cells are left alone. One undo
        step."""
        result, changes = Result(), {}
        cells = [(vis_rows[vr], vis_cols[vc]) for vr, vc in selected
                 if self.editor(vis_cols[vc]) == EDITOR_CHECK]
        cells = [(g, c) for g, c in cells if not self.lock_reason(g, c)]
        if not cells:
            return result
        yes = V.yesno_text(1)
        value = V.yesno_text(0) if all(
            self.cell_text(g, c) == yes for g, c in cells) else yes
        for g, c in cells:
            self._assign(g, c, ("text", value), changes, result)
        self._commit(changes)
        return result

    def _targets(self, r, c):
        """Element rows a write to (r, c) affects: all rows of the type for
        type parameters, otherwise just r."""
        row = self.rows[r]
        if self.columns[c].is_type and row.type_id is not None:
            return self._type_rows.get(row.type_id, [r])
        return [r]

    def _assign_element(self, r, c, spec, changes, result):
        targets = self._targets(r, c)
        new = self._make_edit(r, c, spec)
        for rr in targets:
            if rr != r and self._lock(rr, c):
                continue
            key = (rr, c)
            old = self.edits.get(key)
            if new is None:
                if old is None:
                    continue
                self.edits.pop(key)
            else:
                if new.same_as(old):
                    continue
                self.edits[key] = new.copy()
            first = key not in changes
            if first:
                changes[key] = old
            if rr != r:
                if first:
                    result.counts["type_rows"] += 1
            else:
                result.counts["changed"] += 1
            result.keys.add(key)

    def _assign(self, g, c, spec, changes, result):
        """Write a spec into display cell (g, c): every unlocked element."""
        if spec is None:
            result.counts["varies"] += 1
            return
        if self.lock_reason(g, c):
            result.counts["locked"] += 1
            return
        for r in self.groups[g]:
            if self._lock(r, c):
                result.counts["locked"] += 1
                continue
            self._assign_element(r, c, spec, changes, result)

    def _current(self, key):
        if key[0] == "del":
            return key[1] in self.deleted
        return self.edits.get(key)

    def _commit(self, changes):
        if not changes:
            return
        op = [(key, old, self._current(key)) for key, old in changes.items()]
        self.undo_stack.append(op)
        if len(self.undo_stack) > config.UNDO_DEPTH:
            self.undo_stack.pop(0)
        self.redo_stack = []

    def _row_keys(self, r):
        return [(r, c) for c in range(len(self.columns))]

    # ----- user operations --------------------------------------------------

    def set_text(self, g, c, text):
        """User typed into one display cell."""
        result, changes = Result(), {}
        if text == VARIES and self.cell_text(g, c) == VARIES:
            return result  # opened and closed the editor without typing
        self._assign(g, c, ("text", text), changes, result)
        self._commit(changes)
        return result

    def paste(self, block, selected, vis_rows, vis_cols):
        """Paste a block of specs (rows of value specs) onto visible cells."""
        result, changes = Result(), {}
        if not block or not block[0]:
            return result
        targets, overflow = plan_paste(len(block), len(block[0]), selected,
                                       len(vis_rows), len(vis_cols))
        result.counts["overflow"] = overflow
        for vr, vc, br, bc in targets:
            self._assign(vis_rows[vr], vis_cols[vc], block[br][bc], changes,
                         result)
        self._commit(changes)
        return result

    def _source_spec(self, r, c):
        cell = self.cell(r, c)
        edit = self.edits.get((r, c))
        if self.columns[c].choices is not None:
            # A list value copies by name: pasted back into a list column
            # it is matched to the item again, and anywhere else it lands
            # as the name the user saw, never as a bare id number.
            return ("text", edit.text if edit is not None else cell.text)
        if edit is not None:
            if edit.raw is not None and edit.state != INVALID:
                return ("raw", cell.kind, edit.raw, edit.text)
            return ("text", edit.text)
        if cell.kind in V.EDITABLE_KINDS and cell.raw is not None:
            return ("raw", cell.kind, cell.raw, cell.text)
        return ("text", cell.text)

    def source_spec(self, g, c):
        """Value spec that copies a display cell exactly (raw value when
        known), or None when its elements differ."""
        members = self.groups[g]
        if self.columns[c].is_count:
            return ("text", self.cell_text(g, c))
        first = self._source_spec(members[0], c)
        for r in members[1:]:
            if self._source_spec(r, c) != first:
                return None
        return first

    def fill(self, selected, vis_rows, vis_cols, direction):
        """Ctrl+D (direction 'down') or Ctrl+R ('right')."""
        result, changes = Result(), {}
        groups = {}
        for vr, vc in selected:
            line = vc if direction == "down" else vr
            groups.setdefault(line, []).append((vr, vc))
        for cells in groups.values():
            cells.sort()
            if direction == "right":
                cells.sort(key=lambda p: p[1])
            src_vr, src_vc = cells[0]
            spec = self.source_spec(vis_rows[src_vr], vis_cols[src_vc])
            for vr, vc in cells[1:]:
                self._assign(vis_rows[vr], vis_cols[vc], spec, changes,
                             result)
        self._commit(changes)
        return result

    def fill_drag(self, source, target, vis_rows, vis_cols, invert=False):
        """Excel fill handle: extend the source block across the target.

        `source` and `target` are visible rectangles (top, left, bottom,
        right); target contains source and extends it in one direction.
        Each line along that direction continues as an Excel series where
        it can (see series.py) and otherwise repeats the source pattern,
        copying raw values. `invert` is the Ctrl modifier. One undo step.
        """
        result, changes = Result(), {}
        s_top, s_left, s_bottom, s_right = source
        t_top, t_left, t_bottom, t_right = target
        vertical = t_top < s_top or t_bottom > s_bottom
        if vertical:
            lines = [[(vr, vc) for vr in range(s_top, s_bottom + 1)]
                     for vc in range(s_left, s_right + 1)]
        else:
            lines = [[(vr, vc) for vc in range(s_left, s_right + 1)]
                     for vr in range(s_top, s_bottom + 1)]
        for line in lines:
            first_vr, first_vc = line[0]
            g0, c0 = vis_rows[first_vr], vis_cols[first_vc]
            specs = [self.source_spec(vis_rows[vr], vis_cols[vc])
                     for vr, vc in line]
            if vertical:
                cells = [(vr, first_vc) for vr in range(t_top, t_bottom + 1)
                         if not s_top <= vr <= s_bottom]
            else:
                cells = [(first_vr, vc) for vc in range(t_left, t_right + 1)
                         if not s_left <= vc <= s_right]
            if any(spec is None for spec in specs):
                result.counts["varies"] += len(cells)
                continue
            kind = self.cell(self.groups[g0][0], c0).kind
            if self.columns[c0].choices is not None:
                kind = V.KIND_NONE  # list values repeat, never count up
            value_at = line_filler(specs, kind, invert)
            for vr, vc in cells:
                k = (vr - first_vr) if vertical else (vc - first_vc)
                self._assign(vis_rows[vr], vis_cols[vc], value_at(k), changes,
                             result)
        self._commit(changes)
        return result

    def clear(self, selected, vis_rows, vis_cols):
        """Delete key on cells: blank text cells; other kinds can't be blank."""
        result, changes = Result(), {}
        for vr, vc in selected:
            g, c = vis_rows[vr], vis_cols[vc]
            if self.lock_reason(g, c):
                result.counts["locked"] += 1
            elif self.cell(self.groups[g][0], c).kind != V.KIND_STRING:
                result.counts["not_cleared"] += 1
            else:
                self._assign(g, c, ("text", u""), changes, result)
        self._commit(changes)
        return result

    def toggle_delete(self, display_rows):
        """Delete key on whole rows: mark their elements for deletion, or
        restore them when every one is already marked. One undo step."""
        result, changes = Result(), {}
        members = [r for g in display_rows for r in self.groups[g]
                   if not self.rows[r].gone]
        restore = bool(members) and all(r in self.deleted for r in members)
        for r in members:
            key = ("del", r)
            if restore:
                self.deleted.discard(r)
                result.counts["restored"] += 1
            elif r in self.deleted:
                continue
            elif self.rows[r].in_group:
                result.counts["in_group"] += 1
                continue
            else:
                self.deleted.add(r)
                result.counts["deleted"] += 1
            changes[key] = restore
            result.keys.update(self._row_keys(r))
        self._commit(changes)
        return result

    def copy_block(self, selected, vis_rows, vis_cols):
        """Bounding block of the selection as (texts, specs). Cells whose
        elements differ copy as blank text and paste as nothing."""
        if not selected:
            return [], []
        top = min(vr for vr, _ in selected)
        left = min(vc for _, vc in selected)
        bottom = max(vr for vr, _ in selected)
        right = max(vc for _, vc in selected)
        chosen = set(selected)
        texts, specs = [], []
        for vr in range(top, bottom + 1):
            text_row, spec_row = [], []
            for vc in range(left, right + 1):
                if (vr, vc) in chosen:
                    g, c = vis_rows[vr], vis_cols[vc]
                    text = self.cell_text(g, c)
                    text_row.append(u"" if text == VARIES else text)
                    spec_row.append(self.source_spec(g, c))
                else:
                    text_row.append(u"")
                    spec_row.append(("text", u""))
            texts.append(text_row)
            specs.append(spec_row)
        return texts, specs

    def _replay(self, op, use_new):
        result = Result()
        for key, old, new in op:
            target = new if use_new else old
            if key[0] == "del":
                if target:
                    self.deleted.add(key[1])
                else:
                    self.deleted.discard(key[1])
                result.keys.update(self._row_keys(key[1]))
                continue
            if target is None:
                self.edits.pop(key, None)
            else:
                self.edits[key] = target.copy()
            result.keys.add(key)
        result.counts["changed"] = len(op)
        return result

    def undo(self):
        if not self.undo_stack:
            return Result()
        op = self.undo_stack.pop()
        self.redo_stack.append(op)
        return self._replay(op, use_new=False)

    def redo(self):
        if not self.redo_stack:
            return Result()
        op = self.redo_stack.pop()
        self.undo_stack.append(op)
        return self._replay(op, use_new=True)

    def clear_history(self):
        self.undo_stack = []
        self.redo_stack = []

    # ----- parsing through Revit --------------------------------------------

    def pending_parses(self):
        """[(r, c, text)] for doubles waiting to be parsed by Revit
        (element keys)."""
        return [(r, c, e.text) for (r, c), e in self.edits.items()
                if e.state == PENDING]

    def apply_parse(self, parsed):
        """Apply {(r, c): (ok, raw, text, message)} from Revit's parser.

        Keys are element keys. Ignores results for cells edited again since
        the request.
        """
        result = Result()
        for key, (ok, raw, text, message) in parsed.items():
            edit = self.edits.get(key)
            if edit is None or edit.state != PENDING:
                continue
            cell = self.cell(*key)
            if not ok:
                self.edits[key] = edit.copy(state=INVALID, message=message)
            elif V.values_equal(cell.kind, raw, cell.raw):
                self.edits.pop(key)
            else:
                self.edits[key] = edit.copy(raw=raw, text=text, state=OK,
                                            message=u"")
            result.keys.add(key)
        # Undo history holds the pre-parse edits; refresh it so undo/redo
        # restore parsed values rather than re-queuing parses.
        for op in self.undo_stack + self.redo_stack:
            for i, (key, old, new) in enumerate(op):
                if key in result.keys and new is not None \
                        and new.state == PENDING:
                    op[i] = (key, old, self.edits.get(key))
        return result

    # ----- saving -----------------------------------------------------------

    def _skips_save(self, r):
        return r in self.deleted or self.rows[r].gone

    def invalid_count(self):
        return sum(1 for (r, _), e in self.edits.items()
                   if e.state == INVALID and not self._skips_save(r))

    def save_items(self):
        """Edits to write, one per (target element, column).

        A type parameter edited on several rows of one type is one item.
        Edits on rows marked for deletion are left out.
        """
        items, by_key = [], {}
        for (r, c) in sorted(self.edits):
            edit = self.edits[(r, c)]
            if edit.state not in SAVEABLE_STATES or self._skips_save(r):
                continue
            row, column, cell = self.rows[r], self.columns[c], self.cell(r, c)
            is_type = column.is_type and row.type_id is not None
            target = row.type_id if is_type else row.element_id
            key = u"{0}:{1}".format(target, c)
            if key in by_key:
                by_key[key]["rows"].append(r)
                continue
            item = {
                "key": key, "target_id": target, "is_type": is_type,
                "element_id": row.element_id, "col": c,
                "param_id": column.param_id, "heading": column.heading,
                "kind": cell.kind, "raw": edit.raw, "text": edit.text,
                "base_raw": edit.base_raw, "old_text": cell.text,
                "state": edit.state, "rows": [r],
            }
            by_key[key] = item
            items.append(item)
        return items

    def delete_items(self):
        """Elements to delete, one item per marked row."""
        items = []
        for r in sorted(self.deleted):
            row = self.rows[r]
            if row.gone:
                continue
            items.append({"key": u"del:{0}".format(row.element_id),
                          "element_id": row.element_id,
                          "unique_id": row.unique_id,
                          "label": self.row_label(r), "rows": [r]})
        return items

    def pending_count(self):
        """What the counter shows: save items, deletions, invalid cells."""
        return (len(self.save_items()) + len(self.delete_items())
                + self.invalid_count())

    def apply_save_results(self, results, present_ids=None):
        """Apply writer results {item key: dict(status, reason, raw, text)}.

        Saved items update the model value and drop their edits; skipped or
        failed items keep their edits, marked with the reason. Deleted
        elements become read-only "gone" rows; skipped deletions stay
        marked, with the reason in the tooltip.
        """
        result = Result()
        for item in self.save_items():
            outcome = results.get(item["key"])
            if outcome is None:
                continue
            for r in item["rows"]:
                key = (r, item["col"])
                if outcome["status"] in ("saved", "warning"):
                    cell = self.cell(*key)
                    cell.raw = outcome.get("raw", cell.raw)
                    cell.text = outcome.get("text", cell.text)
                    self.edits.pop(key, None)
                else:
                    edit = self.edits.get(key)
                    if edit is not None:
                        self.edits[key] = edit.copy(
                            state=SKIPPED, message=outcome.get("reason", u""))
                result.keys.add(key)
        for item in self.delete_items():
            outcome = results.get(item["key"])
            if outcome is None:
                continue
            r = item["rows"][0]
            if outcome["status"] == "deleted":
                self.rows[r].gone = True
                self.deleted.discard(r)
                self.delete_notes.pop(r, None)
                for key in self._row_keys(r):
                    self.edits.pop(key, None)
            else:
                self.delete_notes[r] = outcome.get("reason", u"")
            result.keys.update(self._row_keys(r))
        if present_ids is not None:
            for r, row in enumerate(self.rows):
                left = row.element_id not in present_ids
                if left != row.left:
                    self.set_left(r, left)
                    result.keys.update(self._row_keys(r))
        self.clear_history()
        return result

    def in_schedule_column(self):
        for c, column in enumerate(self.columns):
            if column.key == qa.IN_SCHEDULE_KEY:
                return c
        return None

    def set_left(self, r, left, reasons=None):
        """Mark whether the Revit schedule lists element row r, keeping the
        In schedule column in step."""
        row = self.rows[r]
        row.left = bool(left)
        row.excluded = list(reasons or []) if left else []
        c = self.in_schedule_column()
        if c is not None:
            row.cells[c].text = u"No" if left else u"Yes"

    def mark_conflicts(self, conflicts):
        """Mark items as conflicts: {item key: current model text}."""
        result = Result()
        for item in self.save_items():
            if item["key"] not in conflicts:
                continue
            message = (u"Changed in the model to '{0}' since you edited it. "
                       u"Skipped unless you choose to keep your values."
                       .format(conflicts[item["key"]]))
            for r in item["rows"]:
                key = (r, item["col"])
                self.edits[key] = self.edits[key].copy(state=CONFLICT,
                                                       message=message)
                result.keys.add(key)
        return result

    # ----- refresh ----------------------------------------------------------

    def carry_edits_from(self, old):
        """Re-apply `old` model's edits and deletion marks to this freshly
        read model.

        Edits whose model value is unchanged carry over as they were; edits
        whose model value changed become conflicts. Returns (kept, conflicts,
        dropped) counts.
        """
        rows_by_uid = dict((row.unique_id, r) for r, row in enumerate(self.rows))
        cols_by_key = dict((col.key, c) for c, col in enumerate(self.columns)
                           if col.key is not None)
        kept = conflicts = dropped = 0
        for (r, c), edit in old.edits.items():
            new_r = rows_by_uid.get(old.rows[r].unique_id)
            new_c = cols_by_key.get(old.columns[c].key)
            if new_r is None or new_c is None or self._lock(new_r, new_c):
                dropped += 1
                continue
            cell = self.cell(new_r, new_c)
            if V.values_equal(cell.kind, cell.raw, edit.base_raw):
                self.edits[(new_r, new_c)] = edit.copy()
                kept += 1
            else:
                self.edits[(new_r, new_c)] = edit.copy(
                    state=CONFLICT,
                    message=(u"Changed in the model to '{0}' since you edited "
                             u"it. Skipped unless you choose to keep your "
                             u"values.".format(cell.text)))
                conflicts += 1
        # After the edits: a marked row locks its cells.
        for r in old.deleted:
            new_r = rows_by_uid.get(old.rows[r].unique_id)
            if new_r is None or old.rows[r].gone or self.rows[new_r].in_group:
                dropped += 1
                continue
            self.deleted.add(new_r)
            if r in old.delete_notes:
                self.delete_notes[new_r] = old.delete_notes[r]
            kept += 1
        return kept, conflicts, dropped
