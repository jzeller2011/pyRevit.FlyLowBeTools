# -*- coding: utf-8 -*-
"""Search ranking: whole-word name matches come before part-word ones."""
from valet_model import NOT_IN_NAME, rank_key, word_tier


def test_tiers():
    assert word_tier(u"gate", u"gate - fence") == 1
    assert word_tier(u"gate", u"gate") == 1
    assert word_tier(u"gate", u"covrit-gate") == 2
    assert word_tier(u"gate", u"fence_gate_double") == 2
    assert word_tier(u"gate", u"fence (gate)") == 2
    assert word_tier(u"gate", u"gateway arch") == 3
    assert word_tier(u"gate", u"arch gateway") == 3
    assert word_tier(u"gate", u"corrugated panel") == 4
    assert word_tier(u"gate", u"door") == NOT_IN_NAME


def test_best_occurrence_wins():
    # A part-word hit earlier in the name doesn't hide a whole word later.
    assert word_tier(u"gate", u"corrugated gate") == 2
    assert word_tier(u"gate", u"corrugated gateway") == 3


def test_digits_are_word_characters():
    assert word_tier(u"36", u"door 36x84") == 3
    assert word_tier(u"36", u"door 36") == 2


def _order(words, names):
    return sorted(names, key=lambda n: rank_key(words, n.lower()))


def test_gate_example():
    names = [u"Corrugated Metal Panel", u"Gateway Arch", u"Covrit-Gate",
             u"Gate - Fence", u"Abc Corrugated", u"Swing Gate"]
    assert _order([u"gate"], names) == [
        u"Gate - Fence", u"Covrit-Gate", u"Swing Gate", u"Gateway Arch",
        u"Abc Corrugated", u"Corrugated Metal Panel"]


def test_name_matches_before_other_fields():
    # "Door" matched only on its category: after any name match.
    assert _order([u"gate"], [u"Door", u"Corrugated"]) == [u"Corrugated", u"Door"]


def test_several_words():
    names = [u"Gate Corrugated", u"Gate Fence", u"Fence Corrugated"]
    assert _order([u"gate", u"fence"], names)[0] == u"Gate Fence"
