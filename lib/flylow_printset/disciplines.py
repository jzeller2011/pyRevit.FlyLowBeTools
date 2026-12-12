# -*- coding: utf-8 -*-
"""Discipline names for nesting a master's bookmarks. Pure Python.

A sheet's discipline comes from the letters at the front of its number
("A2.01" -> A, "FP-101" -> FP), matched against a user list such as
"A=Architectural; S=Structural". The longest matching code wins, so
"FP=Fire Protection" beats "F=..." for FP sheets. No match -> "Other".

The default list is the US National CAD Standard discipline designators
(level 1, one letter).
"""
import re

from flylow_printset import naming

DEFAULT = (u"G=General; H=Hazardous Materials; V=Survey / Mapping; "
           u"B=Geotechnical; W=Civil Works; C=Civil; L=Landscape; "
           u"S=Structural; A=Architectural; I=Interiors; Q=Equipment; "
           u"F=Fire Protection; P=Plumbing; D=Process; M=Mechanical; "
           u"E=Electrical; T=Telecommunications; R=Resource; "
           u"X=Other Disciplines; Z=Contractor / Shop Drawings; "
           u"O=Operations")
OTHER = u"Other"
LETTERS = re.compile(r"^\s*([A-Za-z]+)")


def parse(text):
    """'A=Architectural; S=Structural' -> {'A': 'Architectural', ...}."""
    out = {}
    for item in naming.split_list(text):
        if u"=" not in item:
            continue
        code, name = item.split(u"=", 1)
        code, name = code.strip().upper(), name.strip()
        if code and name:
            out[code] = name
    return out


def problems(text):
    bad = [i for i in naming.split_list(text) if u"=" not in i]
    if bad:
        return [u"Disciplines: write each as CODE=Name, e.g. A=Architectural "
                u"(check: {0}).".format(u", ".join(bad))]
    return []


def discipline(number, table):
    m = LETTERS.match(number or u"")
    if not m:
        return OTHER
    letters = m.group(1).upper()
    for size in range(len(letters), 0, -1):
        name = table.get(letters[:size])
        if name:
            return name
    return OTHER
