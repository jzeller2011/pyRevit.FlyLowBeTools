# -*- coding: utf-8 -*-
"""Find the image a material's appearance shows: which texture slot to
use and where its file is on disk. Pure Python.

The preview is the image linked in the appearance (Generic "Image", the
colour map of an Advanced or class-specific appearance), shown flat. It is
not Revit's rendered sphere or cube.

revit.py walks an appearance asset and hands this module every image it
found as (slot name, path text). This module picks the colour image and
turns the stored path into a file that exists, the same way Revit does:
the stored full path first, then the Autodesk material library, then each
"Additional render appearance path" (docs/capabilities/revit-materials.md
section 4).
"""
import ntpath
import re

# Colour (diffuse) slots, best first. Generic, the Advanced (physically
# based) appearances, then the class-specific legacy ones.
COLOR_SLOTS = (
    u"generic_diffuse",
    u"opaque_albedo",
    u"surface_albedo",
    u"layered_diffuse",
    u"wood_albedo",
    u"hardwood_color",
    u"ceramic_color",
    u"concrete_color",
    u"masonry_color",
    u"stone_color",
    u"wallpaint_color",
    u"plasticvinyl_color",
    u"metallicpaint_base_color",
    u"metal_color",
    u"glazing_transmittance_map",
    u"solidglass_transmittance_custom_color",
)

# Slots that hold something other than the colour: never a preview.
NOT_COLOR = (u"bump", u"normal", u"rough", u"gloss", u"cutout", u"reflect",
             u"transparen", u"opacity", u"selfillum", u"luminance",
             u"aniso", u"rotation", u"displace", u"height", u"pattern",
             u"finish", u"translucen", u"emission", u"f0")

IMAGE_EXTS = (u".jpg", u".jpeg", u".png", u".bmp", u".tif", u".tiff",
              u".gif")


def _slot_rank(slot):
    low = (slot or u"").lower()
    if low in COLOR_SLOTS:
        return COLOR_SLOTS.index(low)
    if any(word in low for word in NOT_COLOR):
        return None
    return len(COLOR_SLOTS)  # unknown slot: usable, after the known ones


def pick_image(found):
    """The path text of the colour image among found [(slot, path)], or
    None. Known colour slots win in COLOR_SLOTS order; unknown slots come
    next, in the order found; bump, roughness and the like never count."""
    best = None
    for order, (slot, path) in enumerate(found):
        if not path or not path.strip():
            continue
        rank = _slot_rank(slot)
        if rank is None:
            continue
        key = (rank, order)
        if best is None or key < best[0]:
            best = (key, path)
    return best[1] if best else None


def candidates(path_text):
    """Paths stored in one bitmap's path text. Revit can store more than
    one, separated by "|"; forward slashes become backslashes."""
    out = []
    for part in (path_text or u"").split(u"|"):
        part = part.strip().strip(u'"').replace(u"/", u"\\")
        if part and part not in out:
            out.append(part)
    return out


def is_absolute(path):
    return bool(re.match(r"^[A-Za-z]:\\", path)) or path.startswith(u"\\\\")


def resolve(path_text, roots, exists):
    """The first file that exists for this bitmap, or None.

    path_text: the bitmap's stored path text.
    roots: folders to try a relative (or moved) path against, in order:
        the Autodesk material library, then the additional render
        appearance paths.
    exists: function(path) -> bool (os.path.isfile in Revit, a fake in
        tests).
    A full path that is missing is also looked for by file name in each
    root, as Revit does when a texture folder moves.
    """
    for path in candidates(path_text):
        if is_absolute(path):
            if exists(path):
                return path
            tails = [ntpath.basename(path)]
        else:
            tails = [path.lstrip(u"\\")]
            name = ntpath.basename(path)
            if name not in tails:
                tails.append(name)
        for root in roots:
            for tail in tails:
                full = ntpath.join(root, tail)
                if exists(full):
                    return full
    return None


def file_name(path_text):
    """The image's file name, for "image not found" text."""
    paths = candidates(path_text)
    return ntpath.basename(paths[0]) if paths else u""


def ini_render_paths(text, base):
    """Additional render appearance paths from Revit.ini text.

    The setting is AdditionalRenderAppearancePaths in the [Directories]
    section, several folders separated by "|". Relative entries are
    relative to base (the folder Revit.exe is in).
    """
    out = []
    for line in (text or u"").splitlines():
        key, sep, value = line.partition(u"=")
        if not sep or key.strip().lower() != u"additionalrenderappearancepaths":
            continue
        for part in value.split(u"|"):
            part = part.strip().strip(u'"').replace(u"/", u"\\")
            if not part:
                continue
            if not is_absolute(part):
                part = ntpath.normpath(ntpath.join(base or u"", part))
            if part not in out:
                out.append(part)
    return out


def is_image(path):
    return ntpath.splitext(path or u"")[1].lower() in IMAGE_EXTS
