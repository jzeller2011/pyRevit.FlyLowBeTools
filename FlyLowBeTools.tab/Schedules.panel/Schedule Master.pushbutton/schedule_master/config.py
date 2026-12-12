"""Every threshold, name and colour in one place. Pure Python."""

APP_NAME = "Schedule Master"

# pyRevit config option holding the UniqueId of the last schedule shown, so
# the window opens on it when Revit's active view isn't a schedule.
LAST_SCHEDULE_OPTION = "last_schedule"
# pyRevit config option holding the window's last position and size
# ("left,top,width,height[,max]", see flylow_ui.placement).
WINDOW_OPTION = "window_place"
WINDOW_MIN_SIZE = (400, 300)
# Prefix of every transaction the tool creates. doc_watch ignores commits
# that start with it, so the tool's own saves don't raise the stale banner.
TRANSACTION_PREFIX = "Schedule Master"

# Worksharing: suggest Synchronize with Central after a save that borrows
# more than this many elements.
SYNC_NUDGE_THRESHOLD = 25

# Warn before loading schedules with more rows than this.
LARGE_SCHEDULE_ROWS = 5000

# Review flags a length that changes by more than this factor.
LENGTH_CHANGE_FACTOR = 10.0

# Relative tolerance when comparing doubles (internal units).
DOUBLE_TOLERANCE = 1e-9

# Undo history depth (operations, not cells).
UNDO_DEPTH = 200

# Grid column width limits in px.
COLUMN_MIN_WIDTH = 70
COLUMN_MAX_WIDTH = 260
COLUMN_CHAR_WIDTH = 7.5

# Delay before parsing typed lengths through Revit, in ms.
PARSE_DELAY_MS = 150

# Theme palettes come from the house palette (flylow_ui, on every bundle's
# path via the extension lib/ folder). Keys match the brush resources in
# ui/styles.xaml; "Tagline" is the only magenta one.
from flylow_ui.palette import PALETTES, TAGLINE  # noqa: E402,F401

# Cell state -> brush key in PALETTES.
STATE_BRUSHES = {
    "edited": "StateEdited",
    "locked": "StateLocked",
    "owned": "StateOwned",
    "invalid": "StateInvalid",
    "conflict": "StateConflict",
    "pending": "StatePending",
    "skipped": "StateSkipped",
    "left": "StateLeft",
    "deleted": "StateDeleted",
}

# pyRevit config option listing the side-pane sections the user folded
# ("schedule,other"), so they open the same way next time.
SECTIONS_OPTION = "collapsed_sections"
