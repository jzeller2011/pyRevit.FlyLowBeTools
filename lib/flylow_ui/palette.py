# -*- coding: utf-8 -*-
"""FlyLowBeTools house colours: one source for every tool. Pure Python.

Rules live in docs/ui-standards.md. In short:
- Window UI is neutral and follows Revit's light or dark theme.
- Magenta appears in exactly two places: ribbon icons and the
  "Fly Low, Be Cool" tagline in a main window's bottom-right corner.

Works under IronPython 2.7 and CPython 3 (no .NET imports), so tests can
check the values off firm machines.
"""

TAGLINE = "Fly Low, Be Cool"

# Brand magenta, tuned per theme. Used ONLY for ribbon icons and the tagline.
# Dark: 3.6:1 on Revit's dark ribbon, 5.1:1 on the dark window background.
# Light: 5.3:1 on a light ribbon, 5.6:1 on the light window background.
MAGENTA = {
    "dark": "#FF5CD6",
    "light": "#B5158F",
}

# Ribbon icon file -> magenta to draw it in. pyRevit shows icon.dark.png on
# the dark ribbon and icon.png on the light one.
ICON_COLORS = {
    "icon.png": MAGENTA["light"],
    "icon.dark.png": MAGENTA["dark"],
}

# Window palettes, taken from Schedule Master (then Schedule Editor) v1.2.0,
# the baseline.
# Keys are WPF brush resource names. "Tagline" is the only magenta key.
PALETTES = {
    "dark": {
        "Bg": "#2B2D31", "Panel": "#1F2023", "Fg": "#E6E6E6",
        "FgMuted": "#A0A4AA", "FgLocked": "#C2C5CA", "Border": "#45484E",
        "Header": "#33363B", "GridLine": "#3A3D42", "AltRow": "#25272B",
        "Accent": "#4C8DD6",
        "AccentFg": "#FFFFFF", "ButtonBg": "#3A3D43",
        "ButtonHover": "#464A51", "ButtonPressed": "#2F6FB5",
        "Selection": "#2F5E8F", "ScrollThumb": "#5A5E66",
        "BannerInfo": "#24384F", "BannerWarn": "#4A3A1C",
        "StateEdited": "#203A57", "StateLocked": "#2D2E32",
        "StateOwned": "#3A2F45", "StateInvalid": "#5A2326",
        "StateConflict": "#55441B", "StatePending": "#26364A",
        "StateSkipped": "#4A2F1C", "StateLeft": "#1F3D3A",
        "StateDeleted": "#3D2A30",
        "InvalidBorder": "#E5534B",
        "PaneSection": "#27292D", "EdgeSchedule": "#4C8DD6",
        "EdgeHidden": "#7C8FA6", "EdgeFilters": "#D9A23A",
        "EdgeOther": "#6E737B",
        "Tagline": MAGENTA["dark"],
    },
    "light": {
        "Bg": "#F5F6F7", "Panel": "#FFFFFF", "Fg": "#1E1E1E",
        "FgMuted": "#5A5F66", "FgLocked": "#3F444A", "Border": "#C9CDD2",
        "Header": "#ECEEF0", "GridLine": "#E1E4E8", "AltRow": "#F8F9FA",
        "Accent": "#2F6FB5",
        "AccentFg": "#FFFFFF", "ButtonBg": "#FFFFFF",
        "ButtonHover": "#E9EDF2", "ButtonPressed": "#D5E3F3",
        "Selection": "#CFE3FA", "ScrollThumb": "#B5BAC1",
        "BannerInfo": "#E3EEFA", "BannerWarn": "#FCF0D8",
        "StateEdited": "#DCEBFB", "StateLocked": "#F0F1F2",
        "StateOwned": "#EFE6F7", "StateInvalid": "#FBE0E0",
        "StateConflict": "#FBEFCF", "StatePending": "#E8F0FA",
        "StateSkipped": "#FBE6D6", "StateLeft": "#DCF0EC",
        "StateDeleted": "#F4E3E8",
        "InvalidBorder": "#D1242F",
        "PaneSection": "#F5F6F7", "EdgeSchedule": "#2F6FB5",
        "EdgeHidden": "#5F7389", "EdgeFilters": "#B07A12",
        "EdgeOther": "#848A92",
        "Tagline": MAGENTA["light"],
    },
}

# Side-pane sections (Schedule Master): each section is a PaneSection panel
# with a thin left edge that names it at a glance. Edges are wayfinding only,
# never a state: blue = in the schedule, slate = hidden in the schedule,
# amber = filters, gray = everything else. Each edge keeps 3:1 against
# PaneSection (WCAG 2.1 SC 1.4.11).
PANE_EDGES = ("EdgeSchedule", "EdgeHidden", "EdgeFilters", "EdgeOther")

# What each state colour means. Every tool uses the same meaning, so a
# colour never means two things across the toolbar.
STATE_MEANINGS = {
    "StateEdited": "changed, not yet saved",
    "StateLocked": "read-only",
    "StateOwned": "owned by another user",
    "StateInvalid": "value fails validation",
    "StateConflict": "model changed since load",
    "StatePending": "queued, waiting on Revit",
    "StateSkipped": "save skipped this item",
    "StateLeft": ("not in the source: filtered out of the schedule, "
                  "or left it after a save (still editable)"),
    "StateDeleted": "marked for deletion, not yet saved (shown struck through)",
}

# Reference backgrounds for contrast checks in tests.
# Dark ribbon sampled from a Revit 2025 screenshot; light ribbon assumed.
RIBBON_BG = {
    "dark": "#3B4453",
    "light": "#F0F0F0",
}
