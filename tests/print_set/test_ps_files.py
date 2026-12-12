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


class FakeFile(object):
    """Stands in for System.IO.File, refusing Replace like a share can."""

    def __init__(self, refuse_replace):
        self.refuse = refuse_replace
        self.calls = []

    def Exists(self, p):
        return os.path.exists(p)

    def SetAttributes(self, p, a):
        self.calls.append("attrs")

    def Move(self, a, b):
        self.calls.append("move")
        os.rename(a, b)

    def Replace(self, a, b, backup):
        self.calls.append("replace")
        if self.refuse:
            raise EnvironmentError("Access to the path is denied.")
        os.remove(b)
        os.rename(a, b)

    def Copy(self, a, b, overwrite):
        self.calls.append("copy")
        with open(a, "rb") as x, open(b, "wb") as y:
            y.write(x.read())

    def Delete(self, p):
        self.calls.append("delete")
        os.remove(p)


def _pair(tmp_path):
    a, b = str(tmp_path / "log.tmp"), str(tmp_path / "log.json")
    with open(a, "wb") as h:
        h.write(b"new")
    with open(b, "wb") as h:
        h.write(b"old")
    return a, b


def test_dotnet_replace_falls_back_to_copy(tmp_path):
    a, b = _pair(tmp_path)
    fake = FakeFile(refuse_replace=True)
    files.replace_dotnet(a, b, fake, type("A", (), {"Normal": 0}))
    assert fake.calls == ["attrs", "replace", "copy", "delete"]
    assert not os.path.exists(a)
    with open(b, "rb") as h:
        assert h.read() == b"new"


def test_dotnet_replace_and_move(tmp_path):
    a, b = _pair(tmp_path)
    fake = FakeFile(refuse_replace=False)
    files.replace_dotnet(a, b, fake, type("A", (), {"Normal": 0}))
    assert fake.calls == ["attrs", "replace"]
    a2 = str(tmp_path / "x.tmp")
    open(a2, "wb").close()
    files.replace_dotnet(a2, str(tmp_path / "new.json"), fake, None)
    assert fake.calls[-1] == "move"
