"""The target dictionary: CosIng entries, the names they go by, and their class.

Two indexes over normalised names:
- `exact`: each entry's INCI name, plus its CAS numbers.
- `synonym`: the other names CosIng records (INCI USA, INN, Ph. Eur., chemical name),
  plus the curated table in config/resolution_synonyms.yaml.

A name shared by several entries is ambiguous and never used to resolve a string on its
own (see `lookup`).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import yaml

from body_burden.resolution.parse import normalise

CAS_TOKEN = re.compile(r"\d{2,7}-\d{2}-\d")

_UNDISCLOSED = {"PARFUM", "AROMA", "FRAGRANCE"}
_PART = (
    r"\b(EXTRACT|OIL|BUTTER|WATER|JUICE|POWDER|WAX|CERA|FERMENT|LYSATE|FILTRATE|STEROLS|"
    r"GUM|FLOWER|LEAF|ROOT|SEED|FRUIT|BARK|PEEL|KERNEL|RESIN|CALLUS|STEM|HERB|SPROUT)\b"
)
_BOTANICAL = re.compile(rf"^[A-Z]+[ -][A-Z(]+.*{_PART}")
_UVCB = re.compile(
    r"COPOLYMER|CROSSPOLYMER|\bPOLYMER\b|\bPEG-|\bPPG-|POLYQUATERNIUM|DIMETHICONE|METHICONE|"
    r"SILOXANE|SILSESQUIOXANE|SILICATE|CARBOMER|POLOXAMER|POLYGLYCERYL|POLYETHYLENE|"
    r"POLYPROPYLENE|NYLON|ACRYLATES|ETH-\d+\b|\w{3,}ETH\b|HYDROLYZED|\bGUM\b|STARCH|"
    r"CELLULOSE|COCO|"
    r"GLYCERIDES?\b|TRIGLYCERIDE|LANOLIN|OZOKERITE|PETROLATUM|PARAFFIN|MICA\b|PERLITE|"
    r"CHARCOAL|CLAY|KAOLIN|ALGIN|COLLAGEN|SILK|KERATIN|ISOSTEAR|CI 77266"
)


def entity_class(inci: str) -> str:
    """Class of a CosIng entry from its INCI name. A heuristic, evaluated like the rest
    of the matcher: botanical first ("ACACIA SENEGAL GUM"), then polymer/UVCB
    ("XANTHAN GUM", "PEG-7"), else a defined chemical."""
    u = inci.upper().strip()
    if u in _UNDISCLOSED:
        return "undisclosed_mixture"
    if _BOTANICAL.search(u):
        return "botanical_extract"
    if _UVCB.search(u):
        return "polymer_or_UVCB"
    return "defined_chemical"


@dataclass(frozen=True)
class Entity:
    substance_id: int
    inci: str
    casrns: tuple[str, ...]
    entity_class: str


@dataclass
class Dictionary:
    entities: dict[int, Entity]
    exact: dict[str, set[int]] = field(default_factory=lambda: defaultdict(set))
    synonym: dict[str, set[int]] = field(default_factory=lambda: defaultdict(set))
    by_inci: dict[str, int] = field(default_factory=dict)
    by_cas: dict[str, set[int]] = field(default_factory=lambda: defaultdict(set))

    def lookup(self, index: dict[str, set[int]], key: str) -> tuple[int | None, bool]:
        """(substance_id, ambiguous). Several entries sharing one CAS set count as one
        substance (CosIng lists some chemicals under more than one INCI)."""
        ids = index.get(key)
        if not ids:
            return None, False
        if len(ids) == 1:
            return next(iter(ids)), False
        cas_sets = {self.entities[i].casrns for i in ids}
        if len(cas_sets) == 1 and next(iter(cas_sets)):
            return min(ids), False
        return None, True

    def names(self) -> list[tuple[str, int]]:
        """Every unambiguous (name, substance_id) pair, for fuzzy and embedding search."""
        out: list[tuple[str, int]] = []
        for index in (self.exact, self.synonym):
            for key, ids in index.items():
                if len(ids) == 1 and not CAS_TOKEN.fullmatch(key):
                    out.append((key, next(iter(ids))))
        return out


def _as_list(value: object) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, Iterable):
        return [str(v) for v in value]
    return [str(value)]


def build(cosing: pd.DataFrame, synonyms_path: Path | None = None) -> Dictionary:
    """`cosing` needs substance_id, inci_name, inci_usa_name, inn_name, ph_eur_name,
    chemical_name and casrn_list (staging columns)."""
    entities: dict[int, Entity] = {}
    d = Dictionary(entities=entities)
    for r in cosing.itertuples(index=False):
        sid = int(str(r.substance_id))
        inci = str(r.inci_name).strip()
        cas = tuple(_as_list(r.casrn_list))
        entities[sid] = Entity(sid, inci, cas, entity_class(inci))
        d.by_inci[inci.upper()] = sid
        d.exact[normalise(inci)].add(sid)
        for c in cas:
            d.exact[c].add(sid)
            d.by_cas[c].add(sid)
        for alt in (r.inci_usa_name, r.inn_name, r.ph_eur_name, r.chemical_name):
            for name in _as_list(alt):
                for part in str(name).split(" | "):
                    key = normalise(part)
                    if key and key not in d.exact:
                        d.synonym[key].add(sid)
    if synonyms_path is not None:
        table = yaml.safe_load(synonyms_path.read_text())
        for inci, names in table.items():
            sid_or_none = d.by_inci.get(str(inci).upper())
            if sid_or_none is None:
                raise ValueError(f"synonym table names {inci!r}, which is not a CosIng INCI name")
            for name in names:
                key = normalise(str(name))
                if key and key not in d.exact:
                    d.synonym[key].add(sid_or_none)
    # A key present in `exact` must not also resolve differently via `synonym`.
    for key in list(d.synonym):
        if key in d.exact:
            del d.synonym[key]
    return d
