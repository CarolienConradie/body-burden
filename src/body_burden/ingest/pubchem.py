"""PubChem PUG-REST lookups with an on-disk cache.

Usage policy: at most 5 requests/s and 400/min. We pace at about 4/s and cache every
response (including "not found"), so reruns cost nothing and the cache doubles as an
incremental store for the matcher's synonym stage.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from body_burden.http import PoliteClient
from body_burden.settings import DATA_DIR

BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
CACHE_DIR = DATA_DIR / "cache" / "pubchem"
DTXSID = re.compile(r"^DTXSID\d+$")
CAS = re.compile(r"^\d{2,7}-\d{2}-\d$")


class PubChem:
    def __init__(self, client: PoliteClient | None = None, cache_dir: Path = CACHE_DIR) -> None:
        self.client = client or PoliteClient(min_interval_s=0.26)
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _get(self, path: str) -> dict[str, Any] | None:
        key = hashlib.sha256(path.encode()).hexdigest()[:32]
        cached = self.cache_dir / f"{key}.json"
        if cached.exists():
            payload: dict[str, Any] | None = json.loads(cached.read_text())["response"]
            return payload
        try:
            response: dict[str, Any] | None = self.client.get(f"{BASE}/{path}").json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code >= 500:
                # PubChem answers some malformed names with a persistent 500 even after
                # retries. Treat it as "no answer" but don't cache it, so a later run retries.
                return None
            if e.response.status_code not in (400, 404):  # 404 = no match, a valid answer
                raise
            response = None
        cached.write_text(json.dumps({"path": path, "response": response}))
        return response

    def cids_by_name(self, name: str) -> list[int]:
        """Name or CAS -> CIDs. PubChem resolves synonyms, so trade and INCI names often work."""
        data = self._get(f"compound/name/{quote(name, safe='')}/cids/JSON")
        return list(data.get("IdentifierList", {}).get("CID", [])) if data else []

    def synonyms(self, cid: int) -> list[str]:
        data = self._get(f"compound/cid/{cid}/synonyms/JSON")
        if not data:
            return []
        info = data.get("InformationList", {}).get("Information", [])
        return list(info[0].get("Synonym", [])) if info else []

    def registry_ids(self, cid: int) -> list[str]:
        """Cross-referenced registry ids. DTXSIDs appear here for some compounds whose
        synonym list lacks them."""
        data = self._get(f"compound/cid/{cid}/xrefs/RegistryID/JSON")
        info = data.get("InformationList", {}).get("Information", []) if data else []
        return list(info[0].get("RegistryID", [])) if info else []

    def title(self, cid: int) -> str | None:
        data = self._get(f"compound/cid/{cid}/property/Title/JSON")
        props = data.get("PropertyTable", {}).get("Properties", []) if data else []
        return str(props[0]["Title"]) if props and "Title" in props[0] else None

    def molar_mass(self, name: str) -> dict[str, Any]:
        """{cid, name, molar_mass} for a compound name, from PubChem's MolecularWeight."""
        cids = self.cids_by_name(name)
        if not cids:
            return {"cid": None, "name": name, "molar_mass": None}
        data = self._get(f"compound/cid/{cids[0]}/property/MolecularWeight/JSON")
        props = data.get("PropertyTable", {}).get("Properties", []) if data else []
        mw = float(props[0]["MolecularWeight"]) if props and "MolecularWeight" in props[0] else None
        return {"cid": cids[0], "name": name, "molar_mass": mw}

    def identity(self, name: str, with_title: bool = False) -> dict[str, Any]:
        """First CID for a name, with its DTXSIDs and CAS numbers taken from its synonyms.
        The title costs an extra request, so it is fetched only on demand."""
        cids = self.cids_by_name(name)
        if not cids:
            return {"cid": None, "title": None, "dtxsids": [], "casrns": [], "n_cids": 0}
        syns = self.synonyms(cids[0])
        dtxsids = [s for s in syns if DTXSID.match(s)]
        if not dtxsids:
            dtxsids = [s for s in self.registry_ids(cids[0]) if DTXSID.match(s)]
        return {
            "cid": cids[0],
            "title": self.title(cids[0]) if with_title else None,
            "dtxsids": dtxsids,
            "casrns": [s for s in syns if CAS.match(s)],
            "n_cids": len(cids),
        }
