# -*- coding: utf-8 -*-
"""Print Set window hints (docs/ui-standards.md section 5). Pure Python."""

PRINT_HINT = u"Space tick  ·  Ctrl+F filter  ·  Ctrl+Enter print  ·  Esc close"
PRINT_KEYS = u"\n".join([
    u"Space  tick or untick the selected rows",
    u"Ctrl+A  select every row shown",
    u"Ctrl+F  filter the sheet list",
    u"Ctrl+Enter  print",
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
