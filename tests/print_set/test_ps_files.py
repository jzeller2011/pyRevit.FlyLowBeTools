# -*- coding: utf-8 -*-
import datetime
import os

from flylow_printset import files


def test_backup_keeps_newest(tmp_path):
    master = str(tmp_path / u"2417 CDs - Current.pdf")
    with open(master, "wb") as handle:
        handle.write(b"%PDF-1.4\n")
    base = datetime.datetime(2026, 12, 11, 14, 0, 0)
    for i in range(5):
        files.backup(master, 3, base + datetime.timedelta(minutes=i))
    kept = sorted(os.listdir(files.history_dir(master)))
    assert kept == [u"2417 CDs - Current 2026-12-11 14{0:02d}00.pdf".format(i)
                    for i in (2, 3, 4)]
    assert files.backup(master, 0) is None


def test_replace_and_lock_check(tmp_path):
    a, b = str(tmp_path / "a.pdf"), str(tmp_path / "b.pdf")
    for p, text in ((a, b"new"), (b, b"old")):
        with open(p, "wb") as handle:
            handle.write(text)
    assert not files.is_locked(b)
    assert not files.is_locked(str(tmp_path / "missing.pdf"))
    files.replace(a, b)
    assert not os.path.exists(a)
    with open(b, "rb") as handle:
        assert handle.read() == b"new"
    assert files.temp_beside(b).endswith(u"b.writing.pdf")
