import os
import shutil

from flylow_manual import INDEX_FILENAME, index as I, search as S


def test_build_reuse_and_stale(tmp_path, sample_docx, sample_pdf):
    folder = str(tmp_path / "manual")
    os.makedirs(os.path.join(folder, "sub"))
    shutil.copy(sample_docx, folder)
    shutil.copy(sample_pdf, os.path.join(folder, "sub"))
    open(os.path.join(folder, "~$lock.docx"), "w").close()
    imgs = str(tmp_path / "imgs")
    idx, problems = I.build(folder, images_root=imgs)
    assert problems == []
    assert idx["docs"][0]["images"] == imgs
    assert [d["file"] for d in idx["docs"]] == [
        "01 Standards.docx", os.path.join("sub", "02 Manual.pdf")]
    path = os.path.join(folder, INDEX_FILENAME)
    I.save(idx, path)
    again = I.load(path)
    assert again["docs"][0]["tree"] == idx["docs"][0]["tree"]
    assert I.stale(again, folder) == []
    # touching a file marks it stale; IronPython mode can't re-read PDFs
    pdf = os.path.join(folder, "sub", "02 Manual.pdf")
    os.utime(pdf, (1, 1))
    assert I.stale(again, folder) == [os.path.join("sub", "02 Manual.pdf")]
    idx2, problems = I.build(folder, again, can_read_pdf=False)
    assert len(problems) == 1 and len(idx2["docs"]) == 2   # old kept


def _index(sample_docx, sample_pdf):
    from flylow_manual import docx_reader, pdf_reader
    return {"docs": [{"file": "a", "tree": docx_reader.read(sample_docx)},
                     {"file": "b", "tree": pdf_reader.read(sample_pdf)}]}


def test_search_ranks_titles_and_ands_terms(sample_docx, sample_pdf):
    rows = S.entries(_index(sample_docx, sample_pdf))
    hits = S.search(rows, "wall")
    assert hits[0][3]["t"] == "Wall Types"           # title beats body
    assert S.search(rows, "fire rated FR") and \
        S.search(rows, "fire rated FR")[0][3]["t"] == "Wall Types"
    assert S.search(rows, "fire doors") == []        # AND, not OR
    assert S.search(rows, '"shop drawings"')[0][3]["t"] == "Submittals"
    assert S.search(rows, '"drawings shop"') == []
    assert S.search(rows, "   ") == []


def test_snippet_and_spans():
    text = u"x" * 200 + u" Fire rated walls " + u"y" * 200
    s = S.snippet(text, [u"fire"])
    assert s.startswith(u"…") and u"Fire rated" in s
    assert S.spans(u"Fire fire fi", [u"fire", u"fi"]) == [(0, 4), (5, 9),
                                                          (10, 12)]
