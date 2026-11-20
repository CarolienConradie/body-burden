"""BODY_BURDEN_DATA has to be absolute, because dbt bakes it into every view it builds.

A relative value used to be accepted silently: it resolved against whatever directory a command
ran from, so the same setting pointed at the warehouse from one directory and at nothing from
another, with no error.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest

import body_burden.settings as settings


@pytest.fixture
def reload_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Callable[[str | None], ModuleType]]:
    def reload(value: str | None) -> ModuleType:
        if value is None:
            monkeypatch.delenv("BODY_BURDEN_DATA", raising=False)
        else:
            monkeypatch.setenv("BODY_BURDEN_DATA", value)
        return importlib.reload(settings)

    yield reload
    monkeypatch.undo()
    importlib.reload(settings)


@pytest.mark.parametrize("value", ["data", "./data", "../body-burden/data", "~/data"])
def test_a_relative_data_path_fails_loudly(
    reload_settings: Callable[[str | None], ModuleType], value: str
) -> None:
    with pytest.raises(ValueError, match="must be an absolute path"):
        reload_settings(value)


def test_an_absolute_data_path_is_used(
    reload_settings: Callable[[str | None], ModuleType], tmp_path: Path
) -> None:
    module = reload_settings(str(tmp_path))
    assert tmp_path == module.DATA_DIR


@pytest.mark.parametrize("value", [None, ""])
def test_unset_or_empty_falls_back_to_the_project_data_folder(
    reload_settings: Callable[[str | None], ModuleType], value: str | None
) -> None:
    module = reload_settings(value)
    assert module.DATA_DIR == module.ROOT / "data"
    assert module.DATA_DIR.is_absolute()
