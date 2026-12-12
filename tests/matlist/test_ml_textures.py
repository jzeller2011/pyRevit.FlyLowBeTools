# -*- coding: utf-8 -*-
from flylow_matlist import textures as T


def test_generic_image_beats_glossiness():
    found = [(u"generic_glossiness", u"wood_Roughness.jpg"),
             (u"generic_diffuse", u"wood_BaseColor.jpg")]
    assert T.pick_image(found) == u"wood_BaseColor.jpg"


def test_advanced_albedo_and_no_bump():
    assert T.pick_image([(u"surface_normal", u"n.png"),
                         (u"opaque_albedo", u"c.png")]) == u"c.png"
    assert T.pick_image([(u"generic_bump_map", u"b.png")]) is None
    assert T.pick_image([(u"surface_roughness", u"r.png")]) is None


def test_unknown_slot_used_after_known():
    assert T.pick_image([(u"mystery_color", u"m.png")]) == u"m.png"
    assert T.pick_image([(u"mystery_color", u"m.png"),
                         (u"hardwood_color", u"h.png")]) == u"h.png"
    assert T.pick_image([]) is None
    assert T.pick_image([(u"generic_diffuse", u"  ")]) is None


def test_candidates_split_and_slashes():
    assert T.candidates(u"1/Mats/oak.jpg|C:\\Tex\\oak.jpg") == \
        [u"1\\Mats\\oak.jpg", u"C:\\Tex\\oak.jpg"]
    assert T.candidates(u"") == []


def test_resolve_order():
    files = {u"C:\\Lib\\1\\Mats\\oak.jpg", u"D:\\Extra\\brick.png",
             u"\\\\server\\tex\\tile.jpg"}
    exists = files.__contains__
    roots = [u"C:\\Lib", u"D:\\Extra"]
    # relative to the library
    assert T.resolve(u"1/Mats/oak.jpg", roots, exists) == \
        u"C:\\Lib\\1\\Mats\\oak.jpg"
    # full path that exists
    assert T.resolve(u"\\\\server\\tex\\tile.jpg", roots, exists) == \
        u"\\\\server\\tex\\tile.jpg"
    # full path that moved: found by file name in an extra path
    assert T.resolve(u"Q:\\old\\brick.png", roots, exists) == \
        u"D:\\Extra\\brick.png"
    # broken link
    assert T.resolve(u"Q:\\old\\gone.png", roots, exists) is None


def test_ini_render_paths():
    text = (u"[Directories]\r\n"
            u"ProjectPath=C:\\Projects\r\n"
            u"AdditionalRenderAppearancePaths=..\\..\\Textures|"
            u"\\\\server\\tex|C:\\Mats\\\r\n")
    base = u"C:\\Program Files\\Autodesk\\Revit 2025"
    assert T.ini_render_paths(text, base) == [
        u"C:\\Program Files\\Textures", u"\\\\server\\tex", u"C:\\Mats\\"]
    assert T.ini_render_paths(u"", base) == []


def test_file_name_and_is_image():
    assert T.file_name(u"C:/Tex/Poliigon_Wood_BaseColor.jpg") == \
        u"Poliigon_Wood_BaseColor.jpg"
    assert T.is_image(u"a.JPG") and not T.is_image(u"a.exr")
