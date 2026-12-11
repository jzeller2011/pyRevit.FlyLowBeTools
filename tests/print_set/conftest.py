"""Put the extension lib/ folder on sys.path so `flylow_printset` imports,
and make small one-page PDFs (reportlab) to scan and merge."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "..", "lib")
sys.path.insert(0, os.path.normpath(LIB))


@pytest.fixture
def make_pdf():
    canvas = pytest.importorskip("reportlab.pdfgen.canvas")

    def _make(path, text=None, pages=1):
        folder = os.path.dirname(path)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        c = canvas.Canvas(path)
        for i in range(pages):
            c.drawString(72, 720, u"{0} p{1}".format(
                text or os.path.basename(path), i + 1))
            c.showPage()
        c.save()
        return path
    return _make
