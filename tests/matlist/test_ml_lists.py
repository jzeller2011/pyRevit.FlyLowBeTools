# -*- coding: utf-8 -*-
from flylow_matlist import lists as L


def test_split_used_and_unused_sorted():
    names = [u"Wood 10", u"wood 2", u"Concrete", u"Glass"]
    used, unused = L.split_materials(names, {u"Glass", u"Wood 10"})
    assert used == [u"Glass", u"Wood 10"]
    assert unused == [u"Concrete", u"wood 2"]


def test_takeoff_rows_that_are_not_materials_are_ignored():
    used, unused = L.split_materials([u"A", u"B"], {u"A", u"Material: Name",
                                                    u""})
    assert used == [u"A"]
    assert unused == [u"B"]


def test_natural_sort():
    assert L.sorted_names([u"Oak 10", u"Oak 2", u"oak 1"]) == \
        [u"oak 1", u"Oak 2", u"Oak 10"]


def test_favorites_in_model_first_then_missing():
    rows = L.favorite_rows([u"Zinc", u"Ash", u"Brick", u"Ash"],
                           [u"Brick", u"Zinc"])
    assert rows == [(u"Brick", True), (u"Zinc", True), (u"Ash", False)]


def test_search_words_any_order_any_case():
    words = L.query_words(u"  OAK   vert ")
    assert words == [u"oak", u"vert"]
    assert L.matches(u"Casework - Oak Vertical Grain", words)
    assert not L.matches(u"Casework - Oak Horizontal", words)
    assert L.matches(u"Anything", [])


def test_toggle():
    assert L.toggle([u"A"], u"B") == [u"A", u"B"]
    assert L.toggle([u"A", u"B"], u"A") == [u"B"]


def test_favorites_round_trip_and_bad_data():
    favs = [u"Oak – vertical", u"Brick"]
    assert L.load_favorites(L.dump_favorites(favs)) == favs
    assert L.load_favorites(u"") == []
    assert L.load_favorites(u"not json") == []
    assert L.load_favorites(u'{"a": 1}') == []
    assert L.load_favorites(u'["A", 3, "", "A", "B"]') == [u"A", u"B"]


def test_unused_starts_collapsed():
    assert L.START_EXPANDED[L.UNUSED] is False
    assert L.START_EXPANDED[L.USED] and L.START_EXPANDED[L.FAVORITES]


def test_expanded_defaults_when_nothing_saved():
    assert L.load_expanded(u"") == L.START_EXPANDED
    assert L.load_expanded(None) == L.START_EXPANDED


def test_expanded_round_trip():
    for state in ({L.FAVORITES: True, L.USED: False, L.UNUSED: True},
                  {L.FAVORITES: False, L.USED: False, L.UNUSED: False},
                  {L.FAVORITES: True, L.USED: True, L.UNUSED: True}):
        assert L.load_expanded(L.dump_expanded(state)) == state


def test_empty_list_text_says_why_and_what_to_do():
    from flylow_matlist import hints
    assert hints.empty_text(L.USED, True, True) == hints.NO_MATCHES
    for key in L.SECTIONS:
        text = hints.empty_text(key, False, False)
        assert text and text != u"None."
    assert u"star" in hints.empty_text(L.FAVORITES, True, False)
