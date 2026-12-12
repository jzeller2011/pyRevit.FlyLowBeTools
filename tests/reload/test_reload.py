# -*- coding: utf-8 -*-
import io
import os

import flylow_session as fs

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
TAB = os.path.join(ROOT, "FlyLowBeTools.tab")


class _Window(object):
    def __init__(self, loaded):
        self.IsLoaded = loaded


class _Broken(object):
    @property
    def IsLoaded(self):
        raise RuntimeError("engine gone")


def _read(*parts):
    with io.open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


# ----- open window check -------------------------------------------------

def test_no_windows_open():
    assert fs.open_windows(lambda slot: None) == []
    assert fs.blocking_message([]) is None


def test_open_windows_in_display_order():
    slots = {fs.SCHEDULE_MASTER_SLOT: _Window(True),
             fs.VALET_LITE_SLOT: _Window(True)}
    assert fs.open_windows(slots.get) == ["Valet Lite", "Schedule Master"]


def test_closed_or_broken_windows_do_not_block():
    slots = {fs.SCHEDULE_MASTER_SLOT: _Window(False),
             fs.VALET_LITE_SLOT: _Broken()}
    assert fs.open_windows(slots.get) == []


def test_a_failing_lookup_does_not_block():
    def boom(slot):
        raise RuntimeError("no AppDomain")
    assert fs.open_windows(boom) == []


def test_messages():
    assert fs.blocking_message(["Schedule Master"]) == (
        u"Schedule Master is open. Close it first (save any edits), "
        u"then click Update & Reload again.")
    assert fs.blocking_message(["Valet Lite", "Schedule Master"]) == (
        u"Valet Lite and Schedule Master are open. Close them first "
        u"(save any edits), then click Update & Reload again.")


# ----- the tools really publish to these slots ---------------------------

def test_valet_lite_uses_the_slot():
    src = _read("FlyLowBeTools.tab", "Library.panel", "ValetLite.pushbutton",
                "script.py")
    assert u'APPDOMAIN_KEY = "{0}"'.format(fs.VALET_LITE_SLOT) in src


def test_schedule_master_publishes_and_clears_the_slot():
    src = _read("FlyLowBeTools.tab", "Schedules.panel",
                "Schedule Master.pushbutton", "schedule_master", "app.py")
    assert u"SCHEDULE_MASTER_SLOT" in src
    assert u"_publish(_window)" in src
    assert u"_publish(None)" in src


def test_matlist_uses_the_slot():
    src = _read("lib", "flylow_matlist", "app.py")
    assert u'APPDOMAIN_KEY = "{0}"'.format(fs.MATLIST_SLOT) in src
    assert u"MatList" in [name for name, _ in fs.WINDOWS]


# ----- ribbon layout ------------------------------------------------------

def _layout():
    items = []
    in_layout = False
    for line in _read("FlyLowBeTools.tab", "bundle.yaml").splitlines():
        stripped = line.strip()
        if stripped.startswith(u"layout:"):
            in_layout = True
        elif in_layout and stripped.startswith(u"- "):
            items.append(stripped[2:].strip())
        elif in_layout and stripped and not stripped.startswith(u"#"):
            break
    return items


def test_flylow_panel_is_first():
    assert _layout()[0] == u"FlyLow"


def test_layout_lists_every_panel_exactly_once():
    panels = sorted(name[:-len(".panel")] for name in os.listdir(TAB)
                    if name.endswith(".panel"))
    layout = _layout()
    assert len(layout) == len(set(layout))
    assert sorted(layout) == panels


def test_reload_button_has_both_icons_and_works_without_a_model():
    folder = os.path.join(TAB, "FlyLow.panel", "Reload.pushbutton")
    for name in ("icon.png", "icon.dark.png", "script.py", "bundle.yaml"):
        assert os.path.isfile(os.path.join(folder, name)), name
    assert u"context: zero-doc" in _read("FlyLowBeTools.tab", "FlyLow.panel",
                                         "Reload.pushbutton", "bundle.yaml")
