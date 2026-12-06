"""Word documents laid out like the firm's procedures (sample: 2.02 Sheet
Numbering): a header table of "label: | value" rows, the whole body in
one table cell, typed bold headings, indents and tabs, no Heading
styles."""
import zipfile

from flylow_manual import docx_reader, model, search as S, textfmt

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"')
TABSTOPS = u'<w:tabs><w:tab w:val="left" w:pos="720"/></w:tabs>'


def p(text, left=None, hanging=None, bold=False, num=None, style=None):
    ppr = TABSTOPS                     # tab stops must not become tabs
    if style:
        ppr = u'<w:pStyle w:val="{0}"/>'.format(style) + ppr
    if num:
        ppr += (u'<w:numPr><w:ilvl w:val="0"/><w:numId w:val="{0}"/>'
                u'</w:numPr>').format(num)
    if left is not None:
        ppr += u'<w:ind w:left="{0}"{1}/>'.format(
            left, u' w:hanging="{0}"'.format(hanging) if hanging else u"")
    rpr = u"<w:rPr><w:b/></w:rPr>" if bold else u""
    runs = []
    for i, part in enumerate(text.split(u"\t")):
        if i:
            runs.append(u"<w:r>{0}<w:tab/></w:r>".format(rpr))
        if part:
            runs.append(u'<w:r>{0}<w:t xml:space="preserve">{1}</w:t></w:r>'
                        .format(rpr, part))
    return u"<w:p><w:pPr>{0}</w:pPr>{1}</w:p>".format(ppr, u"".join(runs))


def cell(*paras):
    return u"<w:tc>{0}</w:tc>".format(u"".join(paras))


def sdt(*paras):
    return u"<w:sdt><w:sdtPr/><w:sdtContent>{0}</w:sdtContent></w:sdt>" \
        .format(u"".join(paras))


NUMBERING = u"""<w:numbering {0}>
 <w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/>
  <w:numFmt w:val="upperLetter"/><w:lvlText w:val="%1."/>
  <w:pPr><w:ind w:left="682" w:hanging="360"/></w:pPr></w:lvl></w:abstractNum>
 <w:abstractNum w:abstractNumId="1"><w:lvl w:ilvl="0"><w:start w:val="1"/>
  <w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/>
  <w:pPr><w:ind w:left="1935" w:hanging="360"/></w:pPr></w:lvl></w:abstractNum>
 <w:num w:numId="20"><w:abstractNumId w:val="0"/></w:num>
 <w:num w:numId="25"><w:abstractNumId w:val="1"/></w:num>
</w:numbering>""".format(NS)


def sample(path):
    header = [
        u"<w:tr>" + cell(p(u"procedure for:", bold=True)) +
        cell(p(u"Sheet Numbering", left=316)) + u"</w:tr>",
        u"<w:tr>" + cell(p(u"approved by:", bold=True)) +
        cell(u'<w:p><w:r><w:t xml:space="preserve">Amanda P</w:t></w:r>'
             u'<w:r><w:sym w:font="Wingdings" w:char="F0FE"/></w:r>'
             u'<w:r><w:t xml:space="preserve">        Scott E </w:t></w:r>'
             u'<w:r><w:sym w:font="Wingdings" w:char="F0FE"/></w:r></w:p>')
        + u"</w:tr>",
        u"<w:tr>" + cell(p(u"description:", bold=True),
                         p(u"goals:", bold=True)) +
        cell(sdt(p(u"To establish a standard."), p(u"To keep it."))) +
        u"</w:tr>",
        u"<w:tr>" + cell(p(u"")) + cell(
            p(u".01\tGENERAL - ARCHITECTURAL", 855, 533, bold=True),
            p(u"All sheets get a letter.", 855, 355, num=20),
            p(u"", 322),
            p(u"G000\tGeneral Sheets", 1040),
            p(u"000\tCover Sheet", 1940),
            p(u"A010\tOverall plans", 1935, 895),
            p(u"The floor level is the third digit.", num=25,
              style=u"ListParagraph"),
            p(u"", 322),
            p(u".02\tGENERAL – INTERIOR DESIGN", 322, bold=True),
            p(u"Interiors use I.", 855, num=20),
            p(u"I000\tFinish Schedules", 1935, 900),
            p(u"\tCommon areas first.", 1935, 900),
        ) + u"</w:tr>",
    ]
    doc = (u"<w:document {0}><w:body><w:tbl><w:tblPr/>{1}</w:tbl>"
           u"<w:p/></w:body></w:document>").format(NS, u"".join(header))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", doc.encode("utf-8"))
        z.writestr("word/numbering.xml", NUMBERING.encode("utf-8"))
    return path


def test_header_block_becomes_info_card(tmp_path):
    tree = docx_reader.read(sample(str(tmp_path / "2.02 Sheet Numbering.docx")))
    assert tree["t"] == u"2.02 Sheet Numbering"
    assert tree["m"] == [
        [u"procedure for", u"Sheet Numbering"],
        [u"approved by", u"Amanda P☒   Scott E ☒"],
        [u"description", u"To establish a standard."],
        [u"goals", u"To keep it."],
    ]
    assert tree["x"] == u""          # nothing of the header leaks into text


def test_body_in_a_table_cell_keeps_lines_indents_and_columns(tmp_path):
    tree = docx_reader.read(sample(str(tmp_path / "s.docx")))
    assert [(n["l"], n["t"]) for _, n in model.walk(tree)][1:] == [
        (1, u".01 GENERAL - ARCHITECTURAL"),
        (1, u".02 GENERAL – INTERIOR DESIGN")]
    lines = tree["c"][0]["x"].split(u"\n")
    got = [textfmt.split(l) for l in lines]
    assert got == [
        (0, u"A.", u"All sheets get a letter."),
        (0, None, u""),                                  # the gap
        (2, u"G000", u"General Sheets"),
        (4, u"000", u"Cover Sheet"),
        (2, u"A010", u"Overall plans"),
        (3, u"1.", u"The floor level is the third digit."),  # list indent
    ]
    two = [textfmt.split(l) for l in tree["c"][1]["x"].split(u"\n")]
    assert two[0] == (0, u"B.", u"Interiors use I.")     # list continues
    assert two[-1] == (2, u"", u"Common areas first.")   # aligned, no lead


def test_search_and_copy_use_plain_text(tmp_path):
    tree = docx_reader.read(sample(str(tmp_path / "s.docx")))
    rows = S.entries({"docs": [{"tree": tree}]})
    hits = S.search(rows, u"general sheets")
    assert hits[0][3]["t"].startswith(u".01")
    assert u" " not in hits[0][4]
    assert S.search(rows, u"scott")[0][3] is tree        # info card searchable
    copy = textfmt.for_copy(tree["c"][0]["x"])
    assert u"        G000\tGeneral Sheets" in copy


def test_split_and_tidy():
    assert textfmt.split(u"  D110 \tDemolition") == \
        (2, u"D110", u"Demolition")
    assert textfmt.split(u"A long sentence that has a tab\there") == \
        (0, None, u"A long sentence that has a tab\there")
    assert textfmt.tidy([u"", u"a", u"", u" ", u"b", u""]) == \
        [u"a", u"", u"b"]
