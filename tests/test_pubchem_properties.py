"""Molar masses for the Σ DEHP sum, without touching the network."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from body_burden.ingest.pubchem_properties import PubChemProperties


@pytest.fixture
def pubchem(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> PubChemProperties:
    pc = PubChemProperties(cache_dir=tmp_path)
    responses: dict[str, dict[str, Any]] = {
        "compound/cid/20393/property/MolecularWeight/JSON": {
            "PropertyTable": {"Properties": [{"CID": 20393, "MolecularWeight": "278.34"}]}
        }
    }
    monkeypatch.setattr(pc, "cids_by_name", lambda name: [20393] if "MEHP" in name else [])
    monkeypatch.setattr(pc, "_get", lambda path: responses.get(path))
    return pc


def test_molar_mass_is_read_from_pubchem(pubchem: PubChemProperties) -> None:
    assert pubchem.molar_mass("MEHP") == {"cid": 20393, "name": "MEHP", "molar_mass": 278.34}


def test_unknown_compound_has_no_molar_mass(pubchem: PubChemProperties) -> None:
    assert pubchem.molar_mass("not a chemical") == {
        "cid": None,
        "name": "not a chemical",
        "molar_mass": None,
    }
