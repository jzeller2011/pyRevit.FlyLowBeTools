from flylow_manual import docx_reader, model, pdf_reader


def titles(tree):
    return [(n["l"], n["t"]) for _, n in model.walk(tree)]


def test_docx_headings_tree(sample_docx):
    tree = docx_reader.read(sample_docx)
    assert tree["t"] == "Office Standards"
    assert tree["x"] == "Intro text before any heading."
    assert titles(tree) == [
        (0, "Office Standards"),
        (1, "Drawing Standards"),
        (2, "Wall Types"),
        (4, "Skipped Level"),
        (2, "Door Hardware"),        # custom style based on Heading 2
        (1, "Project Delivery"),
    ]
    walls = tree["c"][0]["c"][0]
    assert "FR prefix" in walls["x"]
    assert "FR-1 | 1 HR" in walls["x"]          # table row
    assert walls["c"][0]["t"] == "Skipped Level"  # H4 nests under H2


def test_pdf_bookmarks_split(sample_pdf):
    tree = pdf_reader.read(sample_pdf)
    assert tree["t"] == "Project Manual"
    got = titles(tree)
    assert got == [(0, "Project Manual"), (1, "Division 01 General"),
                   (2, "Submittals"), (1, "Division 08 Openings")]
    d01 = tree["c"][0]
    sub = d01["c"][0]
    assert "Summary of work" in d01["x"]
    assert "Shop drawings" not in d01["x"]
    assert "Shop drawings" in sub["x"] and "Product data" in sub["x"]
    assert "Doors and frames" not in sub["x"]
    assert sub["p"] == 1 and tree["c"][1]["p"] == 2


def test_split_pages_title_missing_drops_next_page():
    pages = [u"A heading\nalpha", u"Printed differently\nbeta"]
    flat = pdf_reader.split_pages(pages, [(1, u"A heading", 1),
                                          (1, u"B heading", 2)])
    assert flat[0][3] == u"alpha"
    assert u"beta" in flat[1][3]


def test_tree_from_flat_skipped_levels():
    t = model.tree_from_flat(u"Doc", [(2, u"a", None, u""),
                                      (1, u"b", None, u""),
                                      (3, u"c", None, u"")])
    assert [c["t"] for c in t["c"]] == [u"a", u"b"]
    assert t["c"][1]["c"][0]["t"] == u"c"
