# -*- coding: utf-8 -*-
"""File helpers: locked-file check, master backups, safe replace.
Pure Python (2/3, IronPython)."""
import datetime
import os
import shutil

from flylow_printset import HISTORY_DIRNAME


def is_locked(path):
    """True when a file exists but can't be opened for writing, e.g. a
    master PDF open in Bluebeam or Acrobat (GUESS: both lock it)."""
    if not os.path.isfile(path):
        return False
    try:
        with open(path, "r+b"):
            pass
        return False
    except (IOError, OSError):
        return True


def replace(src, dst):
    """Move src over dst (same folder), as atomically as the OS allows."""
    try:
        os.replace(src, dst)            # CPython 3
        return
    except AttributeError:
        pass
    try:                                # IronPython: .NET File.Replace
        from System.IO import File
        if File.Exists(dst):
            File.Replace(src, dst, None)
        else:
            File.Move(src, dst)
        return
    except ImportError:
        pass
    if os.path.exists(dst):
        os.remove(dst)
    os.rename(src, dst)


def history_dir(master):
    return os.path.join(os.path.dirname(master), HISTORY_DIRNAME)


def backup(master, keep, now=None):
    """Copy the current master into _history\\ beside it (stamped), keep
    the newest `keep` copies of that master. Returns the copy's path."""
    if keep <= 0 or not os.path.isfile(master):
        return None
    now = now or datetime.datetime.now()
    folder = history_dir(master)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    stem = os.path.splitext(os.path.basename(master))[0]
    target = os.path.join(folder, u"{0} {1}.pdf".format(
        stem, now.strftime("%Y-%m-%d %H%M%S")))
    shutil.copy2(master, target)
    prune(master, keep)
    return target


def prune(master, keep):
    folder = history_dir(master)
    stem = os.path.splitext(os.path.basename(master))[0]
    try:
        names = [n for n in os.listdir(folder)
                 if n.startswith(stem + u" ") and n.lower().endswith(u".pdf")
                 and len(n) == len(stem) + len(u" 2026-12-11 140200.pdf")]
    except OSError:
        return
    for n in sorted(names)[:-keep] if keep else names:
        try:
            os.remove(os.path.join(folder, n))
        except OSError:
            pass


def temp_beside(path):
    """A temporary name in the same folder (so the final move is local)."""
    stem, ext = os.path.splitext(path)
    return u"{0}.writing{1}".format(stem, ext)
