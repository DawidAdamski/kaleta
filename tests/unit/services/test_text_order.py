# SPDX-License-Identifier: AGPL-3.0-or-later
"""The order of names a person reads."""

from __future__ import annotations

from kaleta.services.text_order import text_key


def test_polish_letters_stand_after_the_ones_they_are_written_like() -> None:
    names = ["Cukiernia", "Ćwiartka", "Delikatesy", "Lidl", "Łakocie", "Media", "Zoo", "Źródło"]
    names += ["Żabka", "Żubr"]
    assert sorted(names, key=text_key) == names


def test_a_polish_letter_is_a_letter_of_its_own() -> None:
    assert sorted(["łan", "lż", "la", "LZ"], key=text_key) == ["la", "LZ", "lż", "łan"]


def test_other_accents_and_the_case_do_not_move_a_name() -> None:
    assert sorted(["Cafg", "Café", "cafe", "CAFD"], key=text_key) == [
        "CAFD",
        "cafe",
        "Café",
        "Cafg",
    ]


def test_nothing_stands_first() -> None:
    assert sorted(["a", ""], key=text_key) == ["", "a"]
    assert text_key(None) == text_key("")
