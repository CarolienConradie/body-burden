"""Dictionary, matcher stages and the evaluation arithmetic."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import yaml

from body_burden.resolution import dictionary, evaluate, matchers
from body_burden.resolution.embedding import EmbeddingIndex

ROOT = Path(__file__).resolve().parents[1]


def cosing_frame() -> pd.DataFrame:
    rows = [
        (1, "AQUA", "WATER", None, None, None, ["7732-18-5"]),
        (2, "GLYCERIN", None, None, None, "propane-1,2,3-triol", ["56-81-5"]),
        (3, "BENZOPHENONE-3", None, "OXYBENZONE", None, None, ["131-57-7"]),
        (4, "BUTYROSPERMUM PARKII BUTTER", "SHEA BUTTER", None, None, None, []),
        (5, "PEG-7", None, None, None, None, []),
        (6, "XANTHAN GUM", None, None, None, None, ["11138-66-2"]),
        (7, "PARFUM", "FRAGRANCE", None, None, None, []),
        (8, "TITANIUM DIOXIDE", None, None, None, None, ["13463-67-7"]),
        (9, "CI 77891", None, None, None, None, ["13463-67-7"]),
    ]
    cols = [
        "substance_id",
        "inci_name",
        "inci_usa_name",
        "inn_name",
        "ph_eur_name",
        "chemical_name",
        "casrn_list",
    ]
    return pd.DataFrame(rows, columns=cols)


@pytest.fixture
def d() -> dictionary.Dictionary:
    return dictionary.build(cosing_frame())


@pytest.mark.parametrize(
    ("inci", "cls"),
    [
        ("ACACIA SENEGAL GUM", "botanical_extract"),
        ("XANTHAN GUM", "polymer_or_UVCB"),
        ("PEG-7", "polymer_or_UVCB"),
        ("SODIUM LAURETH SULFATE", "polymer_or_UVCB"),
        ("SODIUM LAURYL SULFATE", "defined_chemical"),
        ("LAURETH-7", "polymer_or_UVCB"),
        ("COCOS NUCIFERA OIL", "botanical_extract"),
        ("SODIUM COCOYL GLUTAMATE", "polymer_or_UVCB"),
        ("PARFUM", "undisclosed_mixture"),
        ("BENZOPHENONE-3", "defined_chemical"),
        ("CI 77891", "defined_chemical"),
    ],
)
def test_entity_class_rules(inci: str, cls: str) -> None:
    assert dictionary.entity_class(inci) == cls


def test_exact_synonym_and_cas_lookup(d: dictionary.Dictionary) -> None:
    assert d.lookup(d.exact, "aqua") == (1, False)
    assert d.lookup(d.exact, "131-57-7") == (3, False)
    assert d.lookup(d.synonym, "oxybenzone") == (3, False)
    assert d.lookup(d.synonym, "shea butter") == (4, False)


def test_entries_sharing_one_cas_count_as_one_substance(d: dictionary.Dictionary) -> None:
    sid, ambiguous = d.lookup(d.exact, "13463-67-7")
    assert sid == 8 and not ambiguous


def test_curated_synonyms_all_name_real_cosing_entries() -> None:
    """Every value in the curated table must be an exact CosIng INCI name. Checked against
    the warehouse when it exists; the fixture can't cover the whole table."""
    table = yaml.safe_load((ROOT / "config" / "resolution_synonyms.yaml").read_text())
    assert all(isinstance(v, list) and v for v in table.values())
    warehouse = ROOT / "data" / "warehouse.duckdb"
    if not warehouse.exists():
        pytest.skip("warehouse not built")
    import duckdb

    with duckdb.connect(str(warehouse), read_only=True) as con:
        names = {
            r[0].upper()
            for r in con.execute("select inci_name from staging.stg_cosing_ingredients").fetchall()
        }
    assert {k.upper() for k in table} <= names


def test_stages_in_order(d: dictionary.Dictionary) -> None:
    cfg = matchers.MatcherConfig(fuzzy_min_score=90)
    texts = ["aqua (water)", "oxybenzone", "glycerinn", "sodium xyz nonsense", "fragrance"]
    preds = matchers.resolve(d, texts, cfg)
    assert [p.stage for p in preds] == ["exact", "synonym", "fuzzy", None, "synonym"]
    assert preds[2].inci == "GLYCERIN" and preds[4].inci == "PARFUM"


def test_fuzzy_abstains_when_two_entities_are_equally_close() -> None:
    frame = pd.DataFrame(
        [
            (1, "ABCDEFGHI", None, None, None, None, []),
            (2, "ABCDEFGHJ", None, None, None, None, []),
        ],
        columns=cosing_frame().columns,
    )
    d2 = dictionary.build(frame)
    cfg = matchers.MatcherConfig(fuzzy_min_score=80, fuzzy_margin=1.0)
    assert matchers.fuzzy_stage(d2, matchers.FuzzyIndex(d2), "abcdefghk", cfg) is None


class FakePubChem:
    def __init__(self, table: dict[str, dict[str, object]]) -> None:
        self.table = table
        self.calls: list[str] = []

    def identity(self, name: str) -> dict[str, Any]:
        self.calls.append(name)
        return self.table.get(name, {"cid": None, "casrns": [], "dtxsids": []})


def test_pubchem_route_maps_via_cas_and_respects_product_gate(d: dictionary.Dictionary) -> None:
    pc = FakePubChem(
        {
            "2-hydroxy-4-methoxybenzophenone": {
                "cid": 4632,
                "casrns": ["131-57-7"],
                "dtxsids": ["DTXSID3022405"],
            }
        }
    )
    cfg = matchers.MatcherConfig(pubchem_min_products=2)
    rare = matchers.resolve(d, ["2-hydroxy-4-methoxybenzophenone"], cfg, pc, n_products=[1])
    assert rare[0].stage != "synonym" and pc.calls == []
    common = matchers.resolve(d, ["2-hydroxy-4-methoxybenzophenone"], cfg, pc, n_products=[5])
    assert common[0].stage == "synonym" and common[0].inci == "BENZOPHENONE-3"
    assert common[0].dtxsid == "DTXSID3022405"


def test_pubchem_is_not_asked_about_sentences(d: dictionary.Dictionary) -> None:
    pc = FakePubChem({})
    matchers.resolve(
        d,
        ["keep out of reach of children. do not swallow!"],
        matchers.MatcherConfig(),
        pc,
        n_products=[10],
    )
    assert pc.calls == []


def test_embedding_stage_with_fake_encoder(d: dictionary.Dictionary) -> None:
    vocab = {
        "huile de karite": [1.0, 0.1],
        "butyrospermum parkii butter": [1.0, 0.12],
        "shea butter": [0.99, 0.1],
    }

    def encode(texts: list[str]) -> np.ndarray:
        return np.array([vocab.get(t, [0.0, 1.0]) for t in texts])

    idx = EmbeddingIndex(d, encode, margin=0.0)
    p = idx(d, "huile de karite", matchers.MatcherConfig(embedding_min_cosine=0.95))
    assert p is not None and p.stage == "embedding" and p.inci == "BUTYROSPERMUM PARKII BUTTER"


def test_evaluation_rules() -> None:
    gold = pd.DataFrame(
        {
            "normalised_text": ["a", "b", "c", "d", "e"],
            "label_class": ["defined_chemical"] * 3 + ["non_chemical", "defined_chemical"],
            "gold_inci": ["AQUA", "GLYCERIN", None, None, "UREA"],
            "gold_dtxsid": [None, "DTXSID1", "DTXSID9", None, None],
            "frequency_stratum": ["head", "head", "torso", "tail", "tail"],
            "n_mentions": [100, 50, 3, 1, 1],
        }
    )
    preds = pd.DataFrame(
        {
            "normalised_text": ["a", "b", "c", "d", "e"],
            "stage": ["exact", "synonym", "fuzzy", "fuzzy", None],
            "inci": ["AQUA", "GLYCEROL?", "X", "Y", None],
            "dtxsid": [None, "DTXSID1", "DTXSID8", None, None],
            "entity_class": ["defined_chemical"] * 4 + [None],
        }
    )
    s = evaluate.score_rows(gold, preds)
    # a: same INCI; b: same DTXSID; c: wrong DTXSID; d: prediction on non-resolvable; e: abstain
    assert s["correct"].tolist() == [True, True, False, False, False]
    m = evaluate._metrics(s, np.ones(len(s)))
    assert m["exact_precision"] == 1.0 and m["fuzzy_precision"] == 0.0
    assert m["fuzzy_cumulative_recall"] == pytest.approx(2 / 4)
    assert m["false_positive_on_unresolvable"] == 1.0
    assert m["abstention_rate"] == pytest.approx(1 / 5)


def test_embedding_vectors_are_cached_and_keyed(d: dictionary.Dictionary, tmp_path: Path) -> None:
    calls: list[int] = []

    def encode(texts: list[str]) -> np.ndarray:
        calls.append(len(texts))
        return np.ones((len(texts), 3))

    EmbeddingIndex(d, encode, cache=tmp_path, cache_key="model-a")
    EmbeddingIndex(d, encode, cache=tmp_path, cache_key="model-a")
    assert len(calls) == 1  # second build read the cache
    EmbeddingIndex(d, encode, cache=tmp_path, cache_key="model-b")
    assert len(calls) == 2  # a different model never reads another model's vectors
