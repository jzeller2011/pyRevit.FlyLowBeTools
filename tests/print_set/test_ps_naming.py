# -*- coding: utf-8 -*-
import datetime

from flylow_printset import naming

DAY = datetime.date(2026, 12, 11)


def test_render_tokens_and_date_formats():
    v = {"number": "A2.01", "name": "Floor Plan", "description": "Bulletin 2"}
    assert naming.render(u"{number} - {name}", v) == u"A2.01 - Floor Plan"
    assert naming.render(u"{date} {description}", v, DAY) == \
        u"2026-12-11 Bulletin 2"
    assert naming.render(u"{date:%Y%m%d}_{DESCRIPTION}", v, DAY) == \
        u"20261211_Bulletin 2"
    assert naming.render(u"{nope}{number}", v) == u"A2.01"


def test_clean_names_for_windows():
    assert naming.clean(u'A1/01: "Plan"?') == u"A1-01- -Plan"
    assert naming.clean(u"A1.01 -  - ") == u"A1.01"
    assert naming.clean(u"  Bulletin   2. ") == u"Bulletin 2"
    assert u"/" not in naming.clean(u"a/b")
    assert len(naming.clean(u"x" * 400)) == naming.MAX_NAME


def test_file_name_drops_empty_tokens():
    v = {"number": "A2.01", "name": "Plan", "rev": ""}
    assert naming.file_name(u"{number} - {name} - R{rev}", v) == \
        u"A2.01 - Plan - R"
    assert naming.file_name(u"{number} - {name} - {rev}", v) == \
        u"A2.01 - Plan"


def test_pattern_problems():
    assert naming.pattern_problems(u"{number} - {name}", True) == []
    assert naming.pattern_problems(u"{name}", True)
    assert naming.pattern_problems(u"{number} {bogus}")
    assert naming.pattern_problems(u"  ")


def test_matcher_prefers_pattern_then_prefix():
    m = naming.SheetMatcher([u"A1", u"A1.01", u"A1.02", u"S-101"],
                            u"{number} - {name}")
    assert m.match(u"A1.01 - Floor Plan.pdf") == u"A1.01"
    assert m.match(u"a1.02 - Plan.PDF") == u"A1.02"
    assert m.match(u"A1 - Cover.pdf") == u"A1"
    assert m.match(u"S-101_Framing.pdf") == u"S-101"     # prefix rule
    assert m.match(u"S-101.pdf") == u"S-101"
    assert m.match(u"A1.03 - Not a sheet.pdf") is None   # not "A1"
    assert m.match(u"2417 Bulletin 2 2026-12-11.pdf") is None


def test_matcher_cleans_numbers_like_file_names():
    m = naming.SheetMatcher([u"A1/01"], u"{number} - {name}")
    assert m.match(u"A1-01 - Plan.pdf") == u"A1/01"


def test_matcher_pattern_with_prefix_text():
    m = naming.SheetMatcher([u"A2.01"], u"{project}_{number}_{rev}")
    assert m.match(u"2417_A2.01_3.pdf") == u"A2.01"


def test_exclude_wildcards():
    m = naming.SheetMatcher([u"A1.01"], u"{number}",
                            u"*Combined*; *Rev ? Set*")
    assert m.excluded(u"A1.01 Combined.pdf")
    assert m.excluded(u"A1.01 rev 4 set.pdf")
    assert not m.excluded(u"A1.01 - Plan.pdf")


def test_natural_key():
    nums = [u"A10.01", u"A2.01", u"A1.10", u"A1.2"]
    assert sorted(nums, key=naming.natural_key) == \
        [u"A1.2", u"A1.10", u"A2.01", u"A10.01"]


def test_project_date_format_and_typed_dates():
    import datetime
    day = datetime.date(2026, 12, 12)
    assert naming.file_name(u"{date} {description}", {u"description": u"IFP"},
                            day, u"%Y%m%d") == u"20261212 IFP"
    assert naming.file_name(u"{date:%Y-%m-%d}", {}, day, u"%Y%m%d") == \
        u"2026-12-12"                        # a pattern's own format wins
    assert naming.file_name(u"{number} - {name}", {u"number": u"A1",
                            u"name": u"Plan"}, day) == u"A1 - Plan"
    assert naming.show_date(day, u"%Y%m%d") == u"20261212"
    for typed in (u"20261212", u"2026-12-12", u" 20261212 "):
        assert naming.parse_date(typed, u"%Y%m%d") == day
    assert naming.parse_date(u"12-12-2026", u"%m-%d-%Y") == day
    assert naming.parse_date(u"next week", u"%Y%m%d") is None
    fmts = [f for f, _ in naming.DATE_CHOICES]
    from flylow_printset import config
    assert config.normalise({})["date_format"] == u"%Y%m%d" == fmts[0]

