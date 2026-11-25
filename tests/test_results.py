"""`converged` is a gate: a BKMR model that fails it is not reported as a result.

So the way that column is read is load-bearing, and the obvious way to read it fails open. These
tests are the cases that caught it -- all of them reproduced against the installed pandas before
being written down, not reasoned about.
"""

from __future__ import annotations

import io

import numpy as np
import pandas as pd

from body_burden.results import is_true, strictly_true


def test_only_an_unambiguous_true_is_true() -> None:
    assert is_true(True)
    assert is_true("TRUE")
    assert is_true("true")
    assert is_true(" True ")
    assert is_true(np.True_)


def test_everything_else_is_not_true() -> None:
    """Including the three that a permissive reader gets wrong."""
    assert not is_true(False)
    assert not is_true("FALSE")
    # A column the file does not have: .get returns None, and None is not a pass.
    assert not is_true(None)
    # A missing value in a column the file does have.
    assert not is_true(float("nan"))
    assert not is_true(np.nan)
    # Nothing is read as true just for being present and non-empty.
    assert not is_true(1)
    assert not is_true("yes")
    assert not is_true("")


def test_a_boolean_column_is_returned_unchanged() -> None:
    column = pd.Series([True, False, True])
    assert column.dtype == bool
    assert list(strictly_true(column)) == [True, False, True]


def test_a_missing_value_does_not_turn_a_failed_model_into_a_passing_one() -> None:
    """The actual trap, start to finish.

    One blank `converged` field is enough to turn the column to object dtype, and `astype(bool)`
    then reads the blank as True -- so a model with no diagnostics at all would be counted among
    the ones that passed them. The second assertion pins that behaviour down, so this test fails
    if a future pandas makes `astype(bool)` safe and the guard stops being necessary.
    """
    table = pd.read_csv(io.StringIO("model,converged\na,TRUE\nb,FALSE\nc,\n"))
    assert table["converged"].dtype == object

    assert list(table["converged"].astype(bool)) == [True, False, True]
    assert list(strictly_true(table["converged"])) == [True, False, False]


def test_a_quoted_column_does_not_read_every_model_as_passing() -> None:
    """If the flags are ever written quoted, `astype(bool)` passes all of them: both
    "TRUE" and "FALSE" are non-empty strings."""
    quoted = pd.Series(["TRUE", "FALSE"])

    assert list(quoted.astype(bool)) == [True, True]
    assert list(strictly_true(quoted)) == [True, False]
