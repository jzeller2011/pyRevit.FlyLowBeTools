# -*- coding: utf-8 -*-
"""Print Set window hints (docs/ui-standards.md section 5). Pure Python."""

PRINT_HINT = u"Shift/Ctrl-select rows, then click a box or Space to tick them all  ·  Ctrl+F filter  ·  Ctrl+Enter export PDF  ·  Esc close"
PRINT_KEYS = u"\n".join([
    u"Shift+click / Ctrl+click a row  select several rows",
    u"Click a tick box in a selected row  tick or untick every selected row",
    u"Shift+click a tick box  set every row from the last box clicked",
    u"Space  tick or untick the selected rows",
    u"Ctrl+A  select every row shown",
    u"Ctrl+F  filter the sheet list",
    u"Ctrl+Enter  export PDF",
    u"Esc  clear the filter, or close",
])

TOKENS_HELP = (u"Tokens: {number} {name} {rev} {revdate} {revdesc} {date} "
               u"{description} {project} {projectname} {set}. A date can "
               u"take a format: {date:%Y%m%d}.")

SPLIT_HINT = u"Edit a file name to fix it, clear it to skip the page  ·  Ctrl+Enter split  ·  Esc close"
SPLIT_KEYS = u"\n".join([
    u"F2 or double-click  edit a file name",
    u"Ctrl+Enter  split and rebuild",
    u"Esc  close without splitting",
])

RUN_HINT = u"Esc stop after this step  ·  the window catches up when Revit finishes a long export"
RUN_DONE_HINT = u"Ctrl+C copy log  ·  Ctrl+O open master  ·  Esc close"
RUN_KEYS = u"\n".join([
    u"While running:",
    u"Esc  stop after the step that's running now",
    u"",
    u"When done:",
    u"Ctrl+C  copy the log and comparison",
    u"Ctrl+O  open the rebuilt masters",
    u"Esc  close",
    u"",
    u"Revit can't redraw this window during one long export (a combined",
    u"export of many sheets): it catches up as soon as Revit is free.",
])
