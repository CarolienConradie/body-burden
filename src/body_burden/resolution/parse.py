"""Ingredient-list parsing and string normalisation.

Two jobs, deliberately separate:

1. `split_ingredients(text)` turns one product's free-text ingredient list into ordered
   mentions. It undoes OCR hyphenation, drops headers and batch codes, and splits on list
   separators without cutting through parentheses.
2. `normalise(mention)` produces the matching key: casefolded, accents stripped,
   punctuation and spacing standardised. Distinct keys are the unit the gold set samples
   and the matcher resolves.

Nothing here decides *what* a string is. It only makes equal things look equal.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

PARSER_VERSION = "1.1.0"

# "Ingredients:" headers in the languages that dominate the catalogue.
_HEADER = re.compile(
    r"(?i)\b(?:ingr[eé]dients?|ingredientes|ingredienti|zutaten|inhaltsstoffe|"
    r"sk[lł]adniki|inci|composition|bestanddelen|ingredi[eë]nten)\s*[:：]"
)
# Leading batch or article codes, e.g. "G951293 - AQUA" or "161624 F-INGREDIENTS:".
_LEADING_CODE = re.compile(r"^\s*(?=[A-Z0-9-]*\d)[A-Z0-9][A-Z0-9-]{4,}\s*[-:]\s*")
# OCR line-break hyphenation: "Alco - hol" -> "Alcohol", "CETETH - 20" -> "CETETH-20".
_OCR_WORD_BREAK = re.compile(r"(?<=[a-zà-ÿ])\s+-\s+(?=[a-zà-ÿ])")
_OCR_WORD_BREAK_UPPER = re.compile(r"(?<=[A-Z])\s+-\s+(?=[A-Z]{2})")
_OCR_NUMBER_BREAK = re.compile(r"(?<=[A-Za-z0-9])\s+-\s+(?=\d)")
_DASH_SEPARATOR = re.compile(r"\s+[-–]\s+")
_SEPARATORS = ",;•·|\n\r\t"
_MAY_CONTAIN = re.compile(
    r"(?i)^(?:\[?\s*\+/-\s*:?|may contain\s*:?|peut contenir\s*:?|kann enthalten\s*:?|"
    r"puede contener\s*:?)\s*"
)
_MC_MARK = "\x01"
_MAY_CONTAIN_REGION = re.compile(
    r"(?i)\[\s*(?:\+\s*/\s*-|may contain|peut contenir|kann enthalten|puede contener)"
    r"(?:\s*(?:may contain|peut contenir))?\s*:?\s*(?P<body>[^\]]*)\]?"
)
_SENTENCE_BREAK = re.compile(
    r"(?<![Dd]enat)(?<![Ss]d)(?<![Aa]lc)(?<![Ee]xt)(?<=[a-zA-Z)])\.\s+(?=[A-Z][a-z])"
)
_GLUED_FULL_STOP = re.compile(r"(?<=[A-Za-z])\.(?=[A-Za-z]{3})")
_PERCENT = re.compile(r"\(?\s*\d+(?:[.,]\d+)?\s*%\s*\)?")
_FOOTNOTE = re.compile(r"[*°†‡¹²³⁴⁵]+")
_WS = re.compile(r"\s+")
# Look-alike dashes and quotes -> ASCII.
_LOOKALIKES = str.maketrans("\u2010\u2011\u2012\u2013\u2014\u2019\u2018\u00b4`", "-----" + "'" * 4)


@dataclass(frozen=True)
class Mention:
    position: int
    raw_text: str
    may_contain: bool


def split_ingredients(text: str) -> list[Mention]:
    if not text or not text.strip():
        return []
    t = unicodedata.normalize("NFKC", text)
    # Some lists use " - " as the separator ("eau - glycérine - parfum"). Treat it as one
    # before the OCR-hyphenation repair, which would otherwise glue the words together.
    if "," not in t and ";" not in t and len(_DASH_SEPARATOR.findall(t)) >= 3:
        t = _DASH_SEPARATOR.sub(", ", t)
    t = _OCR_WORD_BREAK.sub("", t)
    t = _OCR_WORD_BREAK_UPPER.sub("", t)
    t = _OCR_NUMBER_BREAK.sub("-", t)
    headers = list(_HEADER.finditer(t[:400]))
    if headers:
        t = t[headers[-1].end() :]
    t = _LEADING_CODE.sub("", t)
    t = _expand_may_contain(t)

    # Full stops act as separators only in lists that use no commas at all
    # ("WATER (AQUA). GLYCERIN. ..."); otherwise "alcohol denat." keeps its dot.
    # In comma lists, a full stop before a capitalised word ends the list ("...GLYCERIN.
    # Not tested on animals"), except after abbreviations such as "denat.". Comma-free
    # lists sometimes glue the full stop to the next name ("DIMETHICONE.PARAFFINUM").
    comma_list = "," in t or ";" in t
    t = _SENTENCE_BREAK.sub(",", t) if comma_list else _GLUED_FULL_STOP.sub(". ", t)
    seps = _SEPARATORS if comma_list else _SEPARATORS + "."
    parts = _split_outside_brackets(t, seps)

    mentions: list[Mention] = []
    in_may_contain = False
    for part in parts:
        cleaned = part.strip(" .:-_\"'")
        if cleaned.startswith(_MC_MARK):
            in_may_contain = True
            cleaned = cleaned.lstrip(_MC_MARK).strip(" .:-")
        elif _MAY_CONTAIN.match(cleaned):
            in_may_contain = True
            cleaned = _MAY_CONTAIN.sub("", cleaned).strip(" []:")
        cleaned = cleaned.strip(" []")
        if not cleaned or not any(ch.isalpha() for ch in cleaned):
            continue
        mentions.append(Mention(len(mentions) + 1, cleaned, in_may_contain))
    return mentions


def _expand_may_contain(text: str) -> str:
    """'BUTYLPARABEN[+/- MAY CONTAIN: CI 77499, CI 77491]' -> each coloured item becomes its
    own mention, tagged may-contain. The bracket otherwise hides its commas from the splitter."""

    def repl(m: re.Match[str]) -> str:
        items = [i.strip() for i in m.group("body").split(",") if i.strip()]
        return "".join(f", {_MC_MARK}{i}" for i in items)

    return _MAY_CONTAIN_REGION.sub(repl, text)


def _split_outside_brackets(text: str, seps: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for i, ch in enumerate(text):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        is_sep = ch in seps and depth == 0
        # A full stop inside a number ("0.5") or an abbreviation mid-word isn't a separator.
        if is_sep and ch == "." and (i + 1 < len(text) and not text[i + 1].isspace()):
            is_sep = False
        # Commas inside locants belong to the name: "1,2-hexanediol", "toluene-2,5-diamine",
        # "hydroxyethylidene-1, 1-diphosphonic acid".
        if is_sep and ch == "," and _is_locant_comma(text, i):
            is_sep = False
        if is_sep:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def _is_locant_comma(text: str, i: int) -> bool:
    before = text[i - 1] if i > 0 else ""
    after = text[i + 1 : i + 12]
    if not before.isdigit():
        return False
    if after[:1].isdigit():
        return True
    return re.match(r" \d+(?:,\d+)*-", after) is not None


def normalise(mention: str) -> str:
    """Matching key: casefold, strip accents, drop percentages and footnote marks,
    standardise hyphens, slashes and spacing. `CI77891` and `ci 77891` become equal."""
    s = unicodedata.normalize("NFKD", mention)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.casefold()
    s = s.translate(_LOOKALIKES)
    s = _PERCENT.sub(" ", s)
    s = _FOOTNOTE.sub("", s)
    s = re.sub(r"\s*-\s*", "-", s)
    s = re.sub(r"\s*/\s*", "/", s)
    s = re.sub(r"\(\s*", "(", s)
    s = re.sub(r"\s*\)", ")", s)
    # Colour Index numbers, including the OCR confusions "cl 15985" and "c19140".
    s = re.sub(r"\bc[il]?\s*(\d{5})\b", r"ci \1", s)
    s = _WS.sub(" ", s).strip(" .,;:-")
    return s


def candidate_keys(key: str) -> list[str]:
    """Alternative readings of one normalised mention, most specific first:
    the whole key, the text outside parentheses, the text inside them, and each side of
    a slash ('aqua/water'). The matcher tries them in this order."""
    out = [key]
    outside = re.sub(r"\([^)]*\)", " ", key)
    outside = _WS.sub(" ", outside).strip(" .,-")
    insides = [m.strip(" .,-") for m in re.findall(r"\(([^)]*)\)", key)]
    for cand in [outside, *insides]:
        if cand and cand not in out:
            out.append(cand)
    for cand in list(out):
        if "/" in cand:
            for part in cand.split("/"):
                part = part.strip(" .,-")
                if len(part) > 2 and part not in out:
                    out.append(part)
    return out
