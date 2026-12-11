# -*- coding: utf-8 -*-
import os

import pytest

from flylow_printset import pdf_ops


def test_merge_order_pages_and_bookmarks(tmp_path, make_pdf):
    pypdf = pytest.importorskip("pypdf")
    a = make_pdf(str(tmp_path / "B1" / "A2.01 - Plan.pdf"))
    b = make_pdf(str(tmp_path / "B2" / "S2.01 - Framing.pdf"), pages=2)
    bad = str(tmp_path / "B2" / "broken.pdf")
    with open(bad, "wb") as handle:
        handle.write(b"not a pdf")
    out = str(tmp_path / "master.pdf")
    res = pdf_ops.merge([(b, u"S2.01 - Framing"), (bad, u"X"),
                         (a, u"A2.01 - Plan")], out)
    assert res.pages == 3
    assert [os.path.basename(p) for p, _ in res.failed] == ["broken.pdf"]
    reader = pypdf.PdfReader(out)
    assert len(reader.pages) == 3
    assert "S2.01" in reader.pages[0].extract_text()
    assert "A2.01" in reader.pages[2].extract_text()
    titles = [o.title for o in reader.outline]
    assert titles == [u"S2.01 - Framing", u"A2.01 - Plan"]
    assert reader.get_destination_page_number(reader.outline[1]) == 2


def test_merge_nothing_writes_nothing(tmp_path):
    pytest.importorskip("pypdf")
    out = str(tmp_path / "m.pdf")
    assert pdf_ops.merge([], out).pages == 0
    assert not os.path.exists(out)


def test_bin_holds_mit_pdfsharp():
    names = set(os.listdir(pdf_ops.BIN))
    for dll in ("PdfSharp.dll", "PdfSharp.Shared.dll",
                "Microsoft.Extensions.Logging.Abstractions.dll"):
        assert dll in names
    with open(os.path.join(pdf_ops.BIN, "README.md")) as handle:
        assert "6.2.4" in handle.read()
