import os
import zipfile

from flylow_manual import docx_reader, images as IMG, model, pdf_reader, \
    search as S
from flylow_manual.docx_numbering import Numbering, fmt_number

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'

NUMBERING = u"""<w:numbering {ns}>
 <w:abstractNum w:abstractNumId="0">
  <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/>
   <w:pStyle w:val="Heading1"/><w:lvlText w:val="PART %1"/></w:lvl>
  <w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="decimal"/>
   <w:pStyle w:val="Heading2"/><w:lvlText w:val="%1.%2"/></w:lvl>
  <w:lvl w:ilvl="2"><w:start w:val="1"/><w:numFmt w:val="upperLetter"/>
   <w:lvlText w:val="%3."/></w:lvl>
 </w:abstractNum>
 <w:abstractNum w:abstractNumId="1">
  <w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/><w:lvlText w:val="o"/></w:lvl>
 </w:abstractNum>
 <w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
 <w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>
</w:numbering>""".format(ns=W_NS)

STYLES = u"""<w:styles {ns}>
 <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/>
  <w:pPr><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr></w:style>
 <w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/>
  <w:basedOn w:val="Heading1"/>
  <w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="1"/></w:numPr></w:pPr>
 </w:style>
</w:styles>""".format(ns=W_NS)


def _p(text, style=None, num=None):
    ppr = u""
    if style or num:
        ppr = u"<w:pPr>"
        if style:
            ppr += u'<w:pStyle w:val="{0}"/>'.format(style)
        if num:
            ppr += (u'<w:numPr><w:ilvl w:val="{1}"/><w:numId w:val="{0}"/>'
                    u'</w:numPr>').format(*num)
        ppr += u"</w:pPr>"
    return u"<w:p>{0}<w:r><w:t>{1}</w:t></w:r></w:p>".format(ppr, text)


def _docx(path, body):
    doc = u"<w:document {0}><w:body>{1}</w:body></w:document>".format(
        W_NS, u"".join(body))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", doc.encode("utf-8"))
        z.writestr("word/styles.xml", STYLES.encode("utf-8"))
        z.writestr("word/numbering.xml", NUMBERING.encode("utf-8"))
    return path


def test_multilevel_heading_numbers(tmp_path):
    path = _docx(str(tmp_path / "spec.docx"), [
        _p(u"GENERAL", "Heading1"),
        _p(u"SUMMARY", "Heading2"),
        _p(u"Section includes doors.", num=("1", 2)),
        _p(u"Section includes frames.", num=("1", 2)),
        _p(u"SUBMITTALS", "Heading2"),
        _p(u"Product data.", num=("1", 2)),
        _p(u"a bullet", num=("2", 0)),
        _p(u"PRODUCTS", "Heading1"),
        _p(u"MANUFACTURERS", "Heading2"),
    ])
    tree = docx_reader.read(path)
    got = [n["t"] for _, n in model.walk(tree)][1:]
    assert got == [u"PART 1 GENERAL", u"1.1 SUMMARY", u"1.2 SUBMITTALS",
                   u"PART 2 PRODUCTS", u"2.1 MANUFACTURERS"]
    summary = tree["c"][0]["c"][0]["x"]
    assert summary == u"A.\tSection includes doors.\nB.\tSection includes frames."
    assert tree["c"][0]["c"][1]["x"] == u"A.\tProduct data.\na bullet"


def test_number_formats_and_overrides():
    assert [fmt_number(n, "upperRoman") for n in (1, 4, 9, 14)] == \
        [u"I", u"IV", u"IX", u"XIV"]
    assert fmt_number(28, "lowerLetter") == u"bb"
    assert fmt_number(3, "decimalZero") == u"03"
    xml = NUMBERING.replace(
        u'<w:num w:numId="2">',
        u'<w:num w:numId="3"><w:abstractNumId w:val="0"/>'
        u'<w:lvlOverride w:ilvl="0"><w:startOverride w:val="5"/>'
        u'</w:lvlOverride></w:num><w:num w:numId="2">')
    n = Numbering(xml.encode("utf-8"))
    assert n.label("3", 0) == u"PART 5"
    assert n.label("3", 1) == u"5.1"
    assert n.label("9", 0) == u""             # unknown list


def test_docx_pictures_saved_with_markers(tmp_path, docx_with_pictures):
    root = str(tmp_path / "imgs")
    sink = IMG.Sink(root, u"sub/pictures.docx")
    tree = docx_reader.read(docx_with_pictures, sink=sink)
    text = tree["c"][0]["x"]
    lines = text.split(u"\n")
    marks = [IMG.parse(l) for l in lines if IMG.parse(l)]
    assert len(marks) == 2
    rel, width = marks[0]
    assert width == 192                      # 2 inches at 96 px
    assert os.path.isfile(os.path.join(root, *rel.split(u"/")))
    assert lines.index(u"Figure 1 - Wall section") > 0
    assert IMG.strip(text) == (u"See the exhibit below.\n"
                               u"Figure 1 - Wall section\nDetail |")
    rows = S.entries({"docs": [{"tree": tree}]})
    assert S.search(rows, "img") == []       # markers aren't searchable


def test_pdf_pictures_skip_repeated_logo(tmp_path, pdf_with_pictures):
    root = str(tmp_path / "imgs")
    tree = pdf_reader.read(pdf_with_pictures,
                           sink=IMG.Sink(root, u"pics.pdf"))
    counts = [IMG.count(n["x"]) for n in tree["c"]]
    assert counts == [0, 1, 0]               # exhibit only, no logos
    rel, width = IMG.parse(tree["c"][1]["x"].split(u"\n")[-1])
    assert rel.startswith(IMG.doc_key(u"pics.pdf") + u"/p2_")
    assert width is None
