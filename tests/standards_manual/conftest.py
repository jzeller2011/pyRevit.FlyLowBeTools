"""Put the extension lib/ folder on sys.path so `flylow_manual` imports,
and build small sample manuals (real .docx via python-docx, real PDF with
bookmarks via reportlab) to read back."""
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "..", "lib")
sys.path.insert(0, os.path.normpath(LIB))


@pytest.fixture
def sample_docx(tmp_path):
    docx = pytest.importorskip("docx")
    d = docx.Document()
    d.core_properties.title = "Office Standards"
    d.add_paragraph("Intro text before any heading.")
    d.add_heading("Drawing Standards", level=1)
    d.add_paragraph("Sheets follow the firm titleblock.")
    d.add_heading("Wall Types", level=2)
    d.add_paragraph("Fire rated walls use the FR prefix.")
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Type", "Rating"
    t.cell(1, 0).text, t.cell(1, 1).text = "FR-1", "1 HR"
    d.add_heading("Skipped Level", level=4)
    d.add_paragraph("Deep detail.")
    # a custom style based on Heading 2, like many firm templates
    st = d.styles.add_style("Spec Heading", 1)   # 1 = paragraph
    st.base_style = d.styles["Heading 2"]
    d.add_paragraph("Door Hardware", style="Spec Heading")
    d.add_paragraph("Lever handles throughout.")
    d.add_heading("Project Delivery", level=1)
    d.add_paragraph("Milestones and deliverables.")
    path = str(tmp_path / "01 Standards.docx")
    d.save(path)
    return path


@pytest.fixture
def sample_pdf(tmp_path):
    pytest.importorskip("pypdf")
    canvas_mod = pytest.importorskip("reportlab.pdfgen.canvas")
    path = str(tmp_path / "02 Manual.pdf")
    c = canvas_mod.Canvas(path)
    c.setTitle("Project Manual")

    def heading(text, key, level, y):
        c.drawString(72, y, text)
        c.bookmarkPage(key, fit="XYZ", top=y + 20)
        c.addOutlineEntry(text, key, level=level)

    # page 1: two headings on one page
    heading("Division 01 General", "d01", 0, 750)
    c.drawString(72, 730, "Summary of work applies.")
    heading("Submittals", "sub", 1, 600)
    c.drawString(72, 580, "Shop drawings are required.")
    c.showPage()
    # page 2: continues submittals, then a new heading lower down
    c.drawString(72, 750, "Product data sheets as well.")
    heading("Division 08 Openings", "d08", 0, 500)
    c.drawString(72, 480, "Doors and frames.")
    c.showPage()
    c.save()
    return path


def _png(path, size=(120, 80), color=(40, 90, 160)):
    Image = pytest.importorskip("PIL.Image")
    Image.new("RGB", size, color).save(path)
    return path


@pytest.fixture
def docx_with_pictures(tmp_path):
    docx = pytest.importorskip("docx")
    from docx.shared import Inches
    img = _png(str(tmp_path / "exhibit.png"))
    d = docx.Document()
    d.add_heading("Exhibits", level=1)
    d.add_paragraph("See the exhibit below.")
    d.add_picture(img, width=Inches(2))
    d.add_paragraph("Figure 1 - Wall section", style="Caption")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "Detail"
    t.cell(0, 1).paragraphs[0].add_run().add_picture(img, width=Inches(1))
    path = str(tmp_path / "pictures.docx")
    d.save(path)
    return path


@pytest.fixture
def pdf_with_pictures(tmp_path):
    pytest.importorskip("pypdf")
    canvas_mod = pytest.importorskip("reportlab.pdfgen.canvas")
    Image = pytest.importorskip("PIL.Image")
    import random
    rnd = random.Random(1)
    big = str(tmp_path / "big.png")      # noisy, so it isn't tiny
    im = Image.new("RGB", (200, 150))
    im.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256))
                for _ in range(200 * 150)])
    im.save(big)
    logo = str(tmp_path / "logo.png")
    im.resize((100, 75)).save(logo)
    path = str(tmp_path / "pics.pdf")
    c = canvas_mod.Canvas(path)
    for n in range(3):
        c.drawImage(logo, 500, 780, 40, 30)      # header logo, every page
        c.drawString(72, 750, "Heading {0}".format(n + 1))
        c.bookmarkPage("h{0}".format(n), fit="XYZ", top=770)
        c.addOutlineEntry("Heading {0}".format(n + 1), "h{0}".format(n),
                          level=0)
        if n == 1:
            c.drawImage(big, 72, 400, 200, 150)  # exhibit on page 2
        c.showPage()
    c.save()
    return path
