import pytest


@pytest.fixture(autouse=True)
def _isolated_data_dir(tmp_path, monkeypatch):
    """No test may touch the real data/ directory."""
    monkeypatch.setattr("body_burden.storage.RAW_DIR", tmp_path / "raw")
