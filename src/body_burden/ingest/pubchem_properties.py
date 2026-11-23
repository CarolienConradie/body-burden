"""Compound properties from PubChem, kept out of pubchem.py on purpose.

pubchem.py is one of the files the ingredient matcher was frozen on (config/resolution.frozen.json,
deviation 3), so any edit to it after the freeze breaks that record, even an unrelated one.
Molar masses are needed by the NHANES analysis (the Σ DEHP molar sum), not by the matcher, so
they live here on a subclass that reuses the same cached, rate-limited client.
"""

from __future__ import annotations

from typing import Any

from body_burden.ingest.pubchem import PubChem


class PubChemProperties(PubChem):
    def molar_mass(self, name: str) -> dict[str, Any]:
        """{cid, name, molar_mass} for a compound name, from PubChem's MolecularWeight."""
        cids = self.cids_by_name(name)
        if not cids:
            return {"cid": None, "name": name, "molar_mass": None}
        data = self._get(f"compound/cid/{cids[0]}/property/MolecularWeight/JSON")
        props = data.get("PropertyTable", {}).get("Properties", []) if data else []
        mw = float(props[0]["MolecularWeight"]) if props and "MolecularWeight" in props[0] else None
        return {"cid": cids[0], "name": name, "molar_mass": mw}
