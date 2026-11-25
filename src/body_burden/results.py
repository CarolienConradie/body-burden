"""Reading a result file's convergence flag, once, the same way everywhere.

`converged` in `data/results/m4_bkmr.csv` is a gate: a model that fails it is not reported as a
result. R writes TRUE and FALSE unquoted, so pandas normally hands back a real boolean column and
the obvious `astype(bool)` works. It stops working the moment one value is missing: the column
becomes object dtype, and `astype(bool)` then maps both the string "FALSE" and NaN to True --
marking every failed model reportable. A gate that fails open is worse than no gate, so this one
fails closed, and anything that is not certainly true is not true.

This module exists because the project had three readers of that one gate: two that were careful
about it in slightly different ways and one that was not careful at all. Three implementations of
a rule is two more than the rule deserves.
"""

from __future__ import annotations

from typing import Any

import pandas as pd


def is_true(value: Any) -> bool:
    """True only for an unambiguous true: a real `True`, or "TRUE" however it is cased.

    Everything else is not true -- `False`, a missing value, the `None` that comes back from a
    column the file does not have, a number, a string that is not "true". Nothing is resolved in
    the permissive direction, which is the whole point.
    """
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == "true"


def strictly_true(column: pd.Series[Any]) -> pd.Series[bool]:
    """`is_true` over a column. A column pandas already read as boolean is returned as it is."""
    if column.dtype == bool:
        return column
    return column.map(is_true).astype(bool)
