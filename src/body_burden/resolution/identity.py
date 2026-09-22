"""Chemical identity for a matched CosIng entry: its CAS numbers -> PubChem -> DTXSID.

This is the same route the gold-label verification uses (scripts/verify_gold_drafts.py),
so a predicted entity and a gold entity that are the same substance get the same DTXSID.
"""

from __future__ import annotations

from dataclasses import replace

from body_burden.resolution.dictionary import Dictionary
from body_burden.resolution.matchers import Prediction, PubChemLike


def entity_dtxsid(d: Dictionary, substance_id: int, pubchem: PubChemLike) -> str | None:
    for cas in d.entities[substance_id].casrns:
        dtxsids = pubchem.identity(cas).get("dtxsids") or []
        if dtxsids:
            return str(next(iter(dtxsids)))
    return None


def attach_dtxsids(
    d: Dictionary, preds: list[Prediction], pubchem: PubChemLike
) -> list[Prediction]:
    return [
        replace(p, dtxsid=entity_dtxsid(d, p.substance_id, pubchem))
        if p.substance_id is not None and p.dtxsid is None
        else p
        for p in preds
    ]
