"""The receipt is only worth having if it fails when a number moves.

These tests are about the detector, not the artefacts: a drift check that quietly passes is
worse than none, because it is evidence that nothing changed when nothing was looked at.
"""

from __future__ import annotations

import math
from typing import Any

from scripts.reproducibility import numeric_differences


def diff(a: Any, b: Any, tolerance: float = 1e-6) -> list[str]:
    return [where for where, _, _ in numeric_differences(a, b, tolerance)]


def test_identical_payloads_have_no_differences() -> None:
    payload = {"a": 1.0, "b": [1, 2, {"c": "text"}], "d": True}
    assert diff(payload, payload) == []


def test_a_moved_number_is_found_and_named() -> None:
    assert diff({"m1": {"smallest_q": 0.22}}, {"m1": {"smallest_q": 0.23}}) == ["m1.smallest_q"]


def test_a_number_inside_a_list_is_found_with_its_index() -> None:
    before = {"rows": [{"pct": 1.0}, {"pct": 2.0}]}
    after = {"rows": [{"pct": 1.0}, {"pct": 2.5}]}
    assert diff(before, after) == ["rows[1].pct"]


def test_tolerance_lets_the_last_digits_move_but_not_the_number() -> None:
    """A rebuild on another platform moves the last digits; that must not fail the check, and a
    real change must not hide behind the same allowance."""
    assert diff({"q": 0.2200000001}, {"q": 0.22}, tolerance=1e-6) == []
    assert diff({"q": 0.2201}, {"q": 0.22}, tolerance=1e-6) == ["q"]


def test_a_value_near_zero_does_not_escape_through_a_relative_tolerance() -> None:
    assert diff({"beta": 0.0}, {"beta": 1.0}) == ["beta"]


def test_a_count_that_changes_is_found() -> None:
    assert diff({"survive_bh": 0}, {"survive_bh": 1}) == ["survive_bh"]


def test_a_flag_that_flips_is_found() -> None:
    assert diff({"passed": True}, {"passed": False}) == ["passed"]


def test_booleans_are_compared_exactly_rather_than_through_the_tolerance() -> None:
    """True == 1.0 in Python, so a check that ran booleans through the numeric path would let a
    flag flip to a near-1 value unnoticed. They take the exact path instead."""
    assert diff({"passed": False}, {"passed": 1.0}) == ["passed"]
    assert diff({"passed": True}, {"passed": 0.999999}) == ["passed"]


def test_text_that_changes_is_found() -> None:
    assert diff({"top_chemical": "BPS"}, {"top_chemical": "BPA"}) == ["top_chemical"]


def test_a_key_appearing_or_vanishing_is_found() -> None:
    assert diff({"a": 1}, {"a": 1, "b": 2}) == ["b (present in only one)"]
    assert diff({"a": 1, "b": 2}, {"a": 1}) == ["b (present in only one)"]


def test_a_list_that_changes_length_is_found_without_comparing_past_the_end() -> None:
    assert diff({"rows": [1, 2, 3]}, {"rows": [1, 2]}) == ["rows (length 3 -> 2)"]


def test_the_timestamp_is_allowed_to_move_because_it_is_not_a_published_number() -> None:
    before = {"generated_at": "2026-01-01", "q": 1}
    after = {"generated_at": "2026-11-24", "q": 1}
    assert diff(before, after) == []


def test_every_difference_carries_the_two_values_so_a_failure_can_be_read() -> None:
    (where, was, now) = numeric_differences({"q": 0.22}, {"q": 0.30}, 1e-6)[0]
    assert (where, was, now) == ("q", 0.22, 0.30)
    (_, was, now) = numeric_differences({"s": "a"}, {"s": "b"}, 1e-6)[0]
    assert math.isnan(was) and math.isnan(now)
