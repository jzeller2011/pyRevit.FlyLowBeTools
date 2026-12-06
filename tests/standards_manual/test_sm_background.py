import os
import shutil

from flylow_manual import index as I


def _folder(tmp_path, sample_docx):
    root = str(tmp_path / "manual")
    for sub in ("", "Archive", "Old Versions", "Current", "_manual_index_images",
                ".git"):
        os.makedirs(os.path.join(root, sub)) if sub else os.makedirs(root)
    for n, sub in enumerate(("", "Archive", "Old Versions", "Current",
                             "_manual_index_images", ".git")):
        shutil.copy(sample_docx, os.path.join(root, sub,
                                              "{0:02d}.docx".format(n)))
    return root


def test_skip_rules(tmp_path, sample_docx):
    root = _folder(tmp_path, sample_docx)
    every = I.list_sources(root)
    assert every == ["00.docx", os.path.join("Archive", "01.docx"),
                     os.path.join("Current", "03.docx"),
                     os.path.join("Old Versions", "02.docx")]
    skip = I.Skip.from_text(u"archive", u"OLD")
    assert I.list_sources(root, skip) == [
        "00.docx", os.path.join("Current", "03.docx")]
    assert I.split_rules(u"Archive, _old; Superseded\n") == [
        u"archive", u"_old", u"superseded"]


def test_limit_and_stop(tmp_path, sample_docx):
    root = _folder(tmp_path, sample_docx)
    assert len(I.list_sources(root, limit=1)) == 2      # "more than 1"
    assert I.list_sources(root, should_stop=lambda: True) == []


def test_build_saves_as_it_goes_and_stops_cleanly(tmp_path, sample_docx):
    root = _folder(tmp_path, sample_docx)
    seen = []
    idx, problems = I.build(root, on_doc=seen.append)
    assert problems == [] and len(idx["docs"]) == 4 and not idx["partial"]
    assert [len(s["docs"]) for s in seen] == [1, 2, 3, 4]
    assert [s["partial"] for s in seen] == [True, True, True, False]

    # stop after the first file: the second run keeps the old entries of
    # files it didn't reach, so nothing disappears from the viewer
    calls = []

    def stop():
        calls.append(1)
        return len(calls) > 1                  # after the first file

    for d in idx["docs"]:
        d["mtime"] = 0                         # force a re-read
    part, _ = I.build(root, idx, should_stop=stop,
                      sources=I.list_sources(root))
    assert part["partial"] is True
    assert [d["file"] for d in part["docs"]] == [d["file"] for d in idx["docs"]]
    assert part["docs"][0]["mtime"] != 0       # the one it re-read
    assert part["docs"][1]["mtime"] == 0       # kept from before


def test_stop_during_scan_keeps_old_index(tmp_path, sample_docx):
    root = _folder(tmp_path, sample_docx)
    idx, _ = I.build(root)
    part, _ = I.build(root, idx, should_stop=lambda: True)
    assert part["partial"] and part["docs"] == idx["docs"]


def test_windows_dont_hide_wpfwindow_methods():
    """pyRevit's forms.WPFWindow has show(), show_dialog() etc.; a method
    of the same name in a tool window silently replaces it (v0.3 bug:
    win.show() called the reader's show(doc_no, node))."""
    import ast
    import os
    reserved = {"show", "show_dialog", "close", "hide", "Show", "Close",
                "Hide", "ShowDialog", "Activate", "load_xaml"}
    here = os.path.dirname(os.path.abspath(__file__))
    lib = os.path.join(here, "..", "..", "lib", "flylow_manual")
    for name in ("viewer_window.py", "settings_window.py"):
        with open(os.path.join(lib, name)) as f:
            tree = ast.parse(f.read())
        for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
            defined = {n.name for n in cls.body
                       if isinstance(n, ast.FunctionDef)}
            assert not defined & reserved, (name, defined & reserved)
