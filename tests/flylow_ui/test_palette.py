"""Guard the house colours: magenta stays legible and stays contained."""
from flylow_ui import palette

ICON_MIN = 3.0     # WCAG 2.1 SC 1.4.11, non-text contrast
TEXT_MIN = 4.5     # WCAG 2.1 SC 1.4.3, normal-size text


def _luminance(hex_color):
    h = hex_color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
           for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_icons_readable_on_their_ribbon():
    for theme in ("dark", "light"):
        ratio = contrast(palette.MAGENTA[theme], palette.RIBBON_BG[theme])
        assert ratio >= ICON_MIN, (theme, ratio)


def test_icon_files_map_to_the_right_theme():
    assert palette.ICON_COLORS["icon.dark.png"] == palette.MAGENTA["dark"]
    assert palette.ICON_COLORS["icon.png"] == palette.MAGENTA["light"]


def test_tagline_readable_on_window_backgrounds():
    for theme, colors in palette.PALETTES.items():
        for bg in ("Bg", "Panel"):
            ratio = contrast(colors["Tagline"], colors[bg])
            assert ratio >= TEXT_MIN, (theme, bg, ratio)


def test_themes_have_identical_keys():
    assert set(palette.PALETTES["dark"]) == set(palette.PALETTES["light"])


def test_magenta_only_on_the_tagline():
    for theme, colors in palette.PALETTES.items():
        uses = [k for k, v in colors.items()
                if v.upper() == palette.MAGENTA[theme].upper()]
        assert uses == ["Tagline"], (theme, uses)


def test_every_state_has_a_meaning():
    states = {k for k in palette.PALETTES["dark"] if k.startswith("State")}
    assert states == set(palette.STATE_MEANINGS)


def test_pane_edges_visible_on_their_section():
    for theme, colors in palette.PALETTES.items():
        for key in palette.PANE_EDGES:
            ratio = contrast(colors[key], colors["PaneSection"])
            assert ratio >= ICON_MIN, (theme, key, ratio)


def test_pane_text_readable_on_sections():
    for theme, colors in palette.PALETTES.items():
        for key in ("Fg", "FgMuted"):
            ratio = contrast(colors[key], colors["PaneSection"])
            assert ratio >= TEXT_MIN, (theme, key, ratio)

