"""Phase 1 source verification for body-burden.

Probes every data source listed in config/sources.yaml and writes what it
found to docs/evidence/source_verification.json. The Phase 1 report quotes
numbers only from that file.

Stdlib only, so it runs before the project environment exists:
    python3.12 scripts/verify_sources.py

Reads NHANES codebooks (variable names and labels) only. It never opens
outcome values, so the analysis plan can still be pre-registered blind.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import html
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "evidence" / "source_verification.json"
LOCAL_OUT = ROOT / "data" / "results" / "source_verification_local.json"
UA = {"User-Agent": "body-burden-verify/0.1 (research; open-source)"}
TIMEOUT = 120

csv.field_size_limit(sys.maxsize)


class _StripDefaultPort(urllib.request.HTTPRedirectHandler):
    """CHHS redirects to a presigned S3 URL written as host:443. S3 signs the bare
    host, so urllib's literal Host header breaks the signature (403). curl drops it."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return super().redirect_request(
            req, fp, code, msg, headers, newurl.replace(".amazonaws.com:443/", ".amazonaws.com/")
        )


urllib.request.install_opener(urllib.request.build_opener(_StripDefaultPort))


def fetch(
    url: str,
    *,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    method: str | None = None,
) -> tuple[int, dict[str, str], bytes]:
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def head(url: str) -> dict[str, Any]:
    status, hdrs, _ = fetch(url, method="HEAD")
    return {
        "status": status,
        "bytes": int(hdrs.get("Content-Length", 0) or 0),
        "last_modified": hdrs.get("Last-Modified"),
    }


def profile_off_dump(url: str) -> dict[str, Any]:
    """Row counts for an Open*Facts TSV dump (streamed, never written to disk)."""
    info = head(url)
    req = urllib.request.Request(url, headers=UA)
    n = with_ing = 0
    countries: Counter[str] = Counter()
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        text = io.TextIOWrapper(gzip.GzipFile(fileobj=r), encoding="utf-8", errors="replace")
        reader = csv.DictReader(text, delimiter="\t", quoting=csv.QUOTE_NONE)
        columns = reader.fieldnames or []
        for row in reader:
            n += 1
            if (row.get("ingredients_text") or "").strip():
                with_ing += 1
            countries.update(c for c in (row.get("countries_en") or "").split(",") if c)
    return {
        **info,
        "rows": n,
        "rows_with_ingredients_text": with_ing,
        "share_with_ingredients_text": round(with_ing / n, 4) if n else None,
        "top_countries": countries.most_common(6),
        "has_columns": {
            c: c in columns
            for c in [
                "code",
                "product_name",
                "brands",
                "categories_tags",
                "ingredients_text",
                "countries_en",
                "last_modified_t",
            ]
        },
    }


def verify_cscp(url: str) -> dict[str, Any]:
    status, _, body = fetch(url)
    rows = list(csv.DictReader(io.StringIO(body.decode("utf-8", errors="replace"))))

    def parse(s: str) -> dt.date | None:
        try:
            return dt.datetime.strptime(s, "%m/%d/%Y").date()
        except ValueError:
            return None

    reported = [d for r in rows if (d := parse(r["InitialDateReported"]))]
    names = Counter(r["ChemicalName"] for r in rows)
    edc_pat = re.compile(r"paraben|phthal|benzophenone|triclosan|bisphenol", re.I)
    edc_products: dict[str, set[str]] = {}
    for r in rows:
        if edc_pat.search(r["ChemicalName"]):
            edc_products.setdefault(r["ChemicalName"], set()).add(r["CDPHId"])
    return {
        "status": status,
        "rows": len(rows),
        "columns": list(rows[0].keys()),
        "distinct_products": len({r["CDPHId"] for r in rows}),
        "distinct_chemicals": len(names),
        "share_rows_missing_cas": round(sum(not r["CasNumber"] for r in rows) / len(rows), 4),
        "initial_report_date_range": [str(min(reported)), str(max(reported))],
        "top_chemicals": names.most_common(5),
        "titanium_dioxide_row_share": round(names["Titanium dioxide"] / len(rows), 4),
        "edc_like_products": {k: len(v) for k, v in sorted(edc_products.items())},
    }


def verify_cosing(cfg: dict[str, str]) -> dict[str, Any]:
    def search(text: str, item_type: str, size: int) -> dict[str, Any]:
        boundary = "bodyburden"
        query = json.dumps({"bool": {"must": [{"terms": {"itemType": [item_type]}}]}})
        body = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="query"\r\n'
            f"Content-Type: application/json\r\n\r\n{query}\r\n--{boundary}--\r\n"
        ).encode()
        url = (
            f"{cfg['url']}?apiKey={cfg['key']}&text={urllib.request.quote(text)}"
            f"&pageSize={size}&pageNumber=1"
        )
        _, _, raw = fetch(
            url,
            data=body,
            method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        return json.loads(raw)

    fields = [
        "inciName",
        "casNo",
        "ecNo",
        "innName",
        "chemicalName",
        "functionName",
        "annexNo",
        "status",
        "substanceId",
    ]
    bp3 = search('"BENZOPHENONE-3"', "ingredient", 1)["results"][0]["metadata"]
    return {
        "ingredient_records": search("*", "ingredient", 1)["totalResults"],
        "substance_records": search("*", "substance", 1)["totalResults"],
        "example_benzophenone_3": {k: bp3.get(k) for k in fields},
    }


def verify_ctx(base: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for part in ["chemical", "hazard", "bioactivity", "exposure"]:
        status, _, raw = fetch(f"{base}/docs/{part}.json")
        spec = json.loads(raw) if status == 200 else {}
        out[f"{part}_spec"] = {
            "status": status,
            "version": spec.get("info", {}).get("version"),
            "n_paths": len(spec.get("paths", {})),
        }
        if part == "bioactivity":
            op = spec["paths"]["/bioactivity/models/search/"]["get"]
            out["model_types_documented"] = op["description"]
            out["batch_bioactivity_endpoint"] = (
                "/bioactivity/data/search/by-dtxsid/" in spec["paths"]
            )
            out["auth_scheme"] = spec["components"]["securitySchemes"]["api_key"]
    status, _, _ = fetch(f"{base}/chemical/detail/search/by-dtxsid/DTXSID3022405")
    out["unauthenticated_status"] = status
    if key := os.environ.get("CTX_API_KEY"):
        status, _, raw = fetch(
            f"{base}/bioactivity/models/search/by-dtxsid/DTXSID3022405", headers={"x-api-key": key}
        )
        out["authenticated_models_oxybenzone"] = {"status": status, "n": len(json.loads(raw) or [])}
    else:
        out["authenticated_models_oxybenzone"] = "skipped: CTX_API_KEY not set"
    return out


def verify_toxcast() -> dict[str, Any]:
    _, _, raw = fetch("https://api.figshare.com/v2/articles/6062623")
    art = json.loads(raw)
    _, _, raw = fetch(
        "https://clowder.edap-cluster.com/api/datasets/687e392ae4b02565bc3e2914/files"
    )
    files = json.loads(raw)
    first = files[0]["id"]
    status, _, _ = fetch(
        f"https://clowder.edap-cluster.com/api/files/{first}/blob", headers={"Range": "bytes=0-100"}
    )
    return {
        "title": art["title"],
        "figshare_version": art["version"],
        "published": art["published_date"],
        "licence": art["license"]["name"],
        "summary_files": [{"name": f["filename"], "bytes": f.get("size")} for f in files],
        "anonymous_download_status": status,
    }


def verify_pubchem() -> dict[str, Any]:
    base = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/oxybenzone"
    _, _, raw = fetch(f"{base}/property/InChIKey/JSON")
    prop = json.loads(raw)["PropertyTable"]["Properties"][0]
    _, hdrs, raw = fetch(f"{base}/synonyms/JSON")
    syn = json.loads(raw)["InformationList"]["Information"][0]["Synonym"]
    return {
        "oxybenzone_cid": prop["CID"],
        "inchikey": prop["InChIKey"],
        "n_synonyms": len(syn),
        "first_synonyms": syn[:8],
        "throttling_header": hdrs.get("X-Throttling-Control"),
    }


NHANES_REQUIRED: dict[str, list[str]] = {
    "DEMO": [
        "SEQN",
        "RIAGENDR",
        "RIDAGEYR",
        "RIDRETH3",
        "INDFMPIR",
        "RIDEXPRG",
        "WTMEC2YR",
        "SDMVPSU",
        "SDMVSTRA",
    ],
    "EPHPP": [
        "SEQN",
        "WTSB2YR",
        "URXBP3",
        "URDBP3LC",
        "URXBPH",
        "URXBPF",
        "URXBPS",
        "URXTRS",
        "URXMPB",
        "URXEPB",
        "URXPPB",
        "URXBUP",
    ],
    "PHTHTE": [
        "SEQN",
        "WTSB2YR",
        "URXMEP",
        "URXMBP",
        "URXMIB",
        "URXMZP",
        "URXMHP",
        "URXMHH",
        "URXMOH",
        "URXECP",
        "URXMNP",
        "URXCOP",
        "URXCNP",
        "URXMC1",
    ],
    "PFAS": ["SEQN", "WTSB2YR", "LBXPFHS", "LBXPFNA", "LBXPFDE", "LBXPFUA"],
    "SSPFAS": ["SEQN", "WTSSBH2Y", "SSNPFOA", "SSBPFOA", "SSNPFOS", "SSMPFOS"],
    "TST": ["SEQN", "LBXTST", "LBDTSTLC", "LBXEST", "LBDESTLC", "LBXSHBG", "LBDSHGLC"],
    "ALB_CR": ["SEQN", "URXUCR"],
    "RHQ": ["SEQN", "RHQ031", "RHD043", "RHQ060", "RHD280", "RHQ305", "RHQ540"],
    "BMX": ["SEQN", "BMXBMI"],
    "COT": ["SEQN", "LBXCOT"],
    "FASTQX": ["SEQN", "PHDSESN"],
    "UCPREG": ["SEQN", "URXPREG"],
    "THYROD": [
        "SEQN",
        "WTSA2YR",
        "LBXTSH1",
        "LBXT4F",
        "LBXT3F",
        "LBXTT4",
        "LBXTT3",
        "LBXTPO",
        "LBXATG",
    ],
    "EPH": ["SEQN", "WTSA2YR", "URXBP3", "URXBPH", "URXTRS", "URXMPB", "URXPPB", "URXUCR"],
    "PP": ["SEQN", "WTSA2YR", "URX14D", "URXDCB"],
    "PFC": ["SEQN", "WTSA2YR", "LBXPFOA", "LBXPFOS", "LBXPFHS", "LBXPFNA"],
}
# PFOA/PFOS moved into PFAS_* from 2015-16; in 2013-14 they sit in SSPFAS_H.
NHANES_EXTRA = {"PFAS_I": ["LBXNFOA", "LBXBFOA", "LBXNFOS", "LBXMFOS"]}
# 2011-12 environmental labs used subsample A, so the weight name differs.
NHANES_OVERRIDE = {
    "PHTHTE_G": [
        "SEQN",
        "WTSA2YR",
        "URXMEP",
        "URXMBP",
        "URXMIB",
        "URXMZP",
        "URXMHP",
        "URXMHH",
        "URXMOH",
        "URXECP",
        "URXUCR",
    ]
}
NHANES_FILES = {
    "2011": ["DEMO_G", "THYROD_G", "EPH_G", "PP_G", "PHTHTE_G", "PFC_G", "TST_G"],
    "2013": [
        "DEMO_H",
        "EPHPP_H",
        "PHTHTE_H",
        "PFAS_H",
        "SSPFAS_H",
        "TST_H",
        "ALB_CR_H",
        "RHQ_H",
        "BMX_H",
        "COT_H",
        "FASTQX_H",
        "UCPREG_H",
        "THYROD_H",
    ],
    "2015": [
        "DEMO_I",
        "EPHPP_I",
        "PHTHTE_I",
        "PFAS_I",
        "SSPFAS_I",
        "TST_I",
        "ALB_CR_I",
        "RHQ_I",
        "BMX_I",
        "COT_I",
        "FASTQX_I",
        "UCPREG_I",
        "THYROD_I",
    ],
    "2017": ["TST_J", "THYROD_J"],
}


def verify_nhanes() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for year, files in NHANES_FILES.items():
        for f in files:
            base = f"https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/{year}/DataFiles/{f}"
            status, _, raw = fetch(f"{base}.htm")
            xpt = head(f"{base}.xpt")
            entry: dict[str, Any] = {
                "doc_status": status,
                "xpt_status": xpt["status"],
                "xpt_bytes": xpt["bytes"],
            }
            if status == 200:
                text = re.sub(
                    r"\s+",
                    " ",
                    html.unescape(re.sub(r"<[^>]+>", " ", raw.decode("utf-8", errors="replace"))),
                )
                found = dict(
                    re.findall(
                        r"Variable Name:\s*(\S+)\s*SAS Label:\s*(.*?)\s*(?:English Text:|Target:)",
                        text,
                    )
                )
                stem = f.rsplit("_", 1)[0]
                required = NHANES_OVERRIDE.get(f) or (
                    NHANES_REQUIRED.get(stem, []) + NHANES_EXTRA.get(f, [])
                )
                entry["n_variables"] = len(found)
                entry["variables"] = found
                entry["missing_required"] = [v for v in required if v not in found]
            out[f] = entry
    return out


def main() -> None:
    results: dict[str, Any] = {"run_at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds")}
    checks = {
        "open_beauty_facts": lambda: profile_off_dump(
            "https://static.openbeautyfacts.org/data/en.openbeautyfacts.org.products.csv.gz"
        ),
        "open_products_facts": lambda: profile_off_dump(
            "https://static.openproductsfacts.org/data/en.openproductsfacts.org.products.csv.gz"
        ),
        "open_food_facts": lambda: head(
            "https://openfoodfacts-ds.s3.eu-west-3.amazonaws.com/en.openfoodfacts.org.products.csv.gz"
        ),
        "cscp": lambda: verify_cscp(
            "https://data.chhs.ca.gov/dataset/596b5eed-31de-4fd8-a645-249f3f9b19c4/resource/"
            "57da6c9a-41a7-44b0-ab8d-815ff2cd5913/download/cscpopendata.csv"
        ),
        "cosing": lambda: verify_cosing(
            {
                "url": "https://webgate.ec.europa.eu/es/search-api/rest/search",
                "key": "285a77fd-1257-4271-8507-f0c6b2961203",
            }
        ),
        "ctx_api": lambda: verify_ctx("https://comptox.epa.gov/ctx-api"),
        "toxcast_invitrodb": verify_toxcast,
        "pubchem": verify_pubchem,
        "nhanes": verify_nhanes,
    }
    for name, check in checks.items():
        print(f"checking {name} ...", flush=True)
        try:
            results[name] = check()
        except Exception as e:  # record the failure and keep going: a failure is a finding
            results[name] = {"error": f"{type(e).__name__}: {e}"}
    # California (CSCP) figures stay local: its portal states no licence, so DATA_LICENSE.md
    # keeps them out of everything published, this repository's evidence files included.
    local = {"run_at_utc": results["run_at_utc"], "cscp": results.pop("cscp")}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(results, indent=2, default=str))
    LOCAL_OUT.parent.mkdir(parents=True, exist_ok=True)
    LOCAL_OUT.write_text(json.dumps(local, indent=2, default=str))
    print(f"wrote {OUT.relative_to(ROOT)} and {LOCAL_OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
