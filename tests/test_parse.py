"""Parser and normaliser behaviour on real-world patterns seen in the Open*Facts dumps."""

from __future__ import annotations

import pytest

from body_burden.resolution.parse import candidate_keys, normalise, split_ingredients


def texts(text: str) -> list[str]:
    return [m.raw_text for m in split_ingredients(text)]


def test_basic_comma_list_keeps_order() -> None:
    assert texts("Aqua, Glycerin, Parfum") == ["Aqua", "Glycerin", "Parfum"]


def test_does_not_split_inside_parentheses() -> None:
    assert texts("alcohol denat. (sd alcohol 39C), aqua (water), parfum (fragrance)") == [
        "alcohol denat. (sd alcohol 39C)",
        "aqua (water)",
        "parfum (fragrance)",
    ]


def test_header_and_batch_code_removed() -> None:
    assert texts("G951293 - AQUA / WATER, BUTYLENE GLYCOL")[0] == "AQUA / WATER"
    assert texts("161624 F-INGREDIENTS: AQUA/WATER, GLYCERIN")[0] == "AQUA/WATER"
    assert texts("Ingrédients : eau, glycérine") == ["eau", "glycérine"]


def test_ocr_hyphenation_is_undone() -> None:
    assert texts("Aqua, Alco - hol Denat., Aluminum Chlo - rohydrate, PPG-5-CETETH - 20") == [
        "Aqua",
        "Alcohol Denat",
        "Aluminum Chlorohydrate",
        "PPG-5-CETETH-20",
    ]
    assert texts("CAPRYLIC/CAPRIC TRI - GLYCERIDE, GLYCERIN")[0] == "CAPRYLIC/CAPRIC TRIGLYCERIDE"


def test_full_stops_separate_only_comma_free_lists() -> None:
    assert texts("WATER (AQUA). GLYCERIN. ZINC OXIDE.") == [
        "WATER (AQUA)",
        "GLYCERIN",
        "ZINC OXIDE",
    ]
    assert texts("Aqua, Alcohol denat., Tocopherol 0.5%") == [
        "Aqua",
        "Alcohol denat",
        "Tocopherol 0.5%",
    ]


def test_may_contain_section_is_flagged() -> None:
    ms = split_ingredients("Aqua, Talc, [+/-: CI 77491, CI 77891]")
    assert [(m.raw_text, m.may_contain) for m in ms] == [
        ("Aqua", False),
        ("Talc", False),
        ("CI 77491", True),
        ("CI 77891", True),
    ]
    glued = split_ingredients(
        "SILICA, BUTYLPARABEN[+/- MAY CONTAIN : CI 77499, CI 77491 / IRON OXIDES]"
    )
    assert [(m.raw_text, m.may_contain) for m in glued] == [
        ("SILICA", False),
        ("BUTYLPARABEN", False),
        ("CI 77499", True),
        ("CI 77491 / IRON OXIDES", True),
    ]


def test_numeric_only_fragments_dropped() -> None:
    assert texts("Aqua, 1234, Glycerin") == ["Aqua", "Glycerin"]


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        ("GLYCÉRINE", "glycerine"),
        ("ŽINC SULFATE", "zinc sulfate"),
        ("CI77891", "ci 77891"),
        ("Octocrylene 10%", "octocrylene"),
        ("Butyrospermum Parkii Butter*", "butyrospermum parkii butter"),
        ("PPG - 5 - Ceteth – 20", "ppg-5-ceteth-20"),
        ("Aqua / Water", "aqua/water"),
        ("Parfum ( Fragrance )", "parfum (fragrance)"),
        ("CL 15985", "ci 15985"),
        ("C19140", "ci 19140"),
    ],
)
def test_normalise(raw: str, key: str) -> None:
    assert normalise(raw) == key


def test_candidate_keys_order() -> None:
    assert candidate_keys("aqua (water)") == ["aqua (water)", "aqua", "water"]
    assert candidate_keys("aqua/water/eau") == ["aqua/water/eau", "aqua", "water", "eau"]
    assert candidate_keys("glycerin") == ["glycerin"]


def test_dash_separated_lists_are_split_not_glued() -> None:
    assert texts("eau - glycérine - parfum - limonène") == [
        "eau",
        "glycérine",
        "parfum",
        "limonène",
    ]


def test_locant_commas_stay_inside_names() -> None:
    assert texts("1,2-Hexanediol, Toluene-2,5-Diamine, 2-Oleamido-1,3-Octadecanediol, Aqua") == [
        "1,2-Hexanediol",
        "Toluene-2,5-Diamine",
        "2-Oleamido-1,3-Octadecanediol",
        "Aqua",
    ]
    assert texts("Hydroxyethylidene-1, 1-diphosphonic acid, Menthol") == [
        "Hydroxyethylidene-1, 1-diphosphonic acid",
        "Menthol",
    ]
    # An ordinary list item that starts with a number is still split off.
    assert texts("Glycerin 2, Aqua") == ["Glycerin 2", "Aqua"]


def test_trailing_sentences_are_split_off() -> None:
    assert texts("Aqua, Tocopherol (Vitamine E). Non testé sur les animaux.") == [
        "Aqua",
        "Tocopherol (Vitamine E)",
        "Non testé sur les animaux",
    ]
    assert texts("Alcohol Denat. Aqua, Glycerin")[0] == "Alcohol Denat. Aqua"


def test_glued_full_stops_in_comma_free_lists() -> None:
    assert texts("DIMETHICONE.PARAFFINUM LIQUIDUM.CETYL ALCOHOL.") == [
        "DIMETHICONE",
        "PARAFFINUM LIQUIDUM",
        "CETYL ALCOHOL",
    ]
