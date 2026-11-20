# Phase 1: source verification

**Status:** complete, awaiting approval · **Run:** 2026-09-21 · **Evidence:** every number below is in
[`evidence/source_verification.json`](evidence/source_verification.json), written by
[`scripts/verify_sources.py`](../scripts/verify_sources.py). Re-run it with `python3.12 scripts/verify_sources.py`.

> Research and education only, not medical advice. Hazard is not risk: an assay hit tells us a
> chemical *can* act on a biological target at some concentration, not that a product harms people.

Blinding: the NHANES checks read codebooks only (variable names, labels, LOD notes, file existence).
No exposure or hormone values have been opened, so the analysis plan can still be pre-registered
before anyone looks at outcomes.

## 1. Verdict per source

| # | Source | Reachable | Licence | Key needed | Limits | Join key | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | Open Beauty Facts dump | ✅ 17.9 MB tsv.gz, refreshed daily | ODbL (db) / DbCL (contents) / CC BY-SA (images) | No | Dump has no limit. API: 15 req/min product reads, 10 req/min search | `code` (barcode) | **Use.** Main product source |
| 2 | Open Products Facts dump (household) | ✅ 6.1 MB, daily | ODbL / DbCL | No | as above | `code` | **Use.** Household products |
| 3 | Open Food Facts dump | ✅ 1.28 GB (S3 mirror) | ODbL / DbCL | No | as above | `code` | **Optional.** Low EDC relevance (see §2.3) |
| 4 | California Safe Cosmetics Program (CSCP) | ✅ CSV download | **None stated** ("No License Provided") | No | none | `CasNumber` | **Use, with caveats** (§2.4) |
| 5 | EU CosIng | ✅ through the public search API behind the official site | CC BY 4.0 (Commission reuse policy, Decision 2011/833/EU) | Public client key shipped in the site's own config | Undocumented; page politely | `casNo`, `inciName` | **Use.** The old data.europa.eu CSV no longer resolves (§2.5) |
| 6 | EPA CTX APIs (chemical, hazard, bioactivity, exposure) | ✅ specs v1.1.1; unauthenticated calls return **401** | US Gov work (public domain) | **Yes, free** | None published; batch POST endpoints exist | `dtxsid` | **Use. Needs your API key** (§3) |
| 7 | ToxCast invitrodb v4.3 (bulk) | ✅ anonymous download works | **CC0** | No | Summary zip is **7.5 GB** | `dtxsid`, `aeid` | **Use the small annotation and cytotox files**. Fallback if there's no API key |
| 8 | PubChem PUG-REST | ✅ oxybenzone → CID 4632, 209 synonyms | NCBI data is public domain; some depositor synonyms have their own terms | No | 5 req/s, 400 req/min, 300 s CPU/min, dynamic throttling (`X-Throttling-Control` header) | CID, InChIKey | **Use** for synonyms and identifiers |
| 9 | NHANES 2013–14 (H), 2015–16 (I) | ✅ all 23 needed files, no required variable missing | Public domain | No | none | `SEQN` | **Use** |
| 10 | NHANES thyroid | ❌ no THYROD_H/I/J. ✅ THYROD_G (2011–12) | Public domain | No | none | `SEQN` | **Only as a separate 2011–12 arm** (§4.3) |

## 2. Product side (Part A): what we found

### 2.1 Open Beauty Facts
- 64,237 products, but **only 17,626 (27.4%) have `ingredients_text`**. The other 73% cannot be profiled.
- Skewed towards Europe: France 21,781, Morocco 5,108, Germany 5,017, **US only 4,193**. The catalogue
  is crowd-sourced and not a sample of any market, and it doesn't match the US population NHANES
  describes. Part A and Part B join on *chemical*, never on "these people used these products".
- OBF ships a parsed `ingredients` array with `percent_estimate`. **That percentage is OBF's
  algorithmic guess from list position, not a measured concentration.** We won't use it as dose.
  At most it's a rank.
- Example of the parsing problem from a live sunscreen record: `"Inactive ingredients water"` was
  parsed as one ingredient. Real strings are this messy.

### 2.2 Open Products Facts (household)
- 41,133 products, **only 2,984 (7.3%) with ingredient text**. Household coverage will be thin. The
  report will say so and won't pad it out.

### 2.3 Open Food Facts
- 1.28 GB compressed. Food labels list additives (e.g. parabens E214–E219 and BHA), but **not
  packaging migrants like BPA or phthalates**, which are the food-side EDCs NHANES measures.
  **Recommendation: leave it out of v1.** Add an additives-only slice later if you want it.

### 2.4 CSCP (California Safe Cosmetics Program)
- Reports run **2009-06-17 → 2020-06-23**. The CSV was last modified in 2023, so it isn't a live
  feed. Its counts stay in local builds only (`DATA_LICENSE.md`), so this report quotes none.
- It only covers **Prop 65-listed chemicals that manufacturers chose to report**. It is not a list of
  ingredients, and titanium dioxide makes up most of it.
- EDC coverage is thin: the endocrine-relevant chemicals it lists appear in few products, and
  parabens and triclosan are absent (they're not Prop 65-listed). Its value is as a separate "reported
  chemical of concern" layer. Prop 65 listing (mostly cancer or reproductive toxicity) is **not**
  evidence of endocrine activity, and the explorer will keep the two apart.
- The portal gives no licence. As a California public record it's normally reusable with
  attribution. **We'll say this in the README rather than claim a licence.**

### 2.5 CosIng
- The data.europa.eu CSV distribution returns 404 (dataset "not found"). The live CosIng site gets
  its data from the EC search API with a **public client key published in the site's own
  `env-json-config.json`**. That key is not tied to an account, and nobody has to register.
- 33,654 ingredient records and 2,389 regulated-substance (annex) records. Benzophenone-3 check:
  INCI `BENZOPHENONE-3`, CAS 131-57-7, INN `oxybenzone`, functions UV filter / UV absorber / light
  stabiliser. That's exactly the INCI → CAS bridge the matcher needs.
- Risk: the API is undocumented and could change. Mitigation: snapshot it into raw parquet with
  version stamps, and fail loudly if the schema changes (data contract).

## 3. Bioactivity (EPA CTX + ToxCast)
- Base URL is now **`https://comptox.epa.gov/ctx-api`**. The older `api-ccte.epa.gov` host timed out
  from here. The key goes in header `x-api-key`.
- The bioactivity spec documents exactly the models we need at `/bioactivity/models/search/`:
  *CERAPP Potency Level (Consensus)*, *CERAPP Potency Level (From Literature)*, *COMPARA
  (Consensus)*, and *ToxCast Pathway Model (AUC)*. That last one is the ER/AR pathway model behind
  EDSP21. A batch endpoint (`POST /bioactivity/data/search/by-dtxsid/`) covers assay-level hit calls
  and AC50s.
- ToxCast invitrodb **v4.3** (Figshare v14, published 2025-09-03, CC0). We'll take the small files:
  assay annotations (1.1 MB), assay-target mappings (0.1 MB), **cytotoxicity (0.9 MB)**. The
  cytotoxicity file matters for honesty: many in-vitro "hits" happen only at concentrations that
  are already killing cells (the "cytotoxic burst"), and the profile will flag them.
- **No published rate limit** for CTX. We'll cap ourselves at about 2 req/s and cache every response.

## 4. Human biomonitoring (Part B): NHANES

### 4.1 Files and variables confirmed (2013–14 = H, 2015–16 = I)
| Domain | File | Variables (all confirmed present) | Weight |
|---|---|---|---|
| Demographics & design | DEMO | RIAGENDR, RIDAGEYR, RIDRETH3, INDFMPIR, RIDEXPRG, WTMEC2YR, SDMVPSU, SDMVSTRA | MEC |
| Phenols & parabens | EPHPP | URXBP3 (oxybenzone), URXBPH (BPA), URXBPF, URXBPS, URXTRS (triclosan), URXTLC, URXMPB/EPB/PPB/BUP (parabens), URX14D, URXDCB, plus `…LC` below-LOD flags | **WTSB2YR** |
| Phthalate metabolites | PHTHTE | URXMEP, URXMBP, URXMIB, URXMZP, URXMHP, URXMHH, URXMOH, URXECP, URXMNP, URXCOP, URXCNP, URXMC1 (+ URXHIBP, URXMHBP, URXMCOH in I) | WTSB2YR |
| Serum PFAS | PFAS | LBXPFHS, LBXPFNA, LBXPFDE, LBXPFUA, … ; **PFOA/PFOS isomers in PFAS_I only** (LBXNFOA, LBXBFOA, LBXNFOS, LBXMFOS) | WTSB2YR |
| PFOA/PFOS 2013–14 | **SSPFAS_H** (surplus serum) | SSNPFOA, SSBPFOA, SSNPFOS, SSMPFOS | **WTSSBH2Y** (its own weight) |
| Sex steroids | TST | LBXTST, LBXEST, LBXSHBG + LOD flags | MEC (no subsample) |
| Urine creatinine | ALB_CR (also in EPHPP_H) | URXUCR | — |
| Menopause | RHQ | RHQ031, RHD043, RHQ060, RHD280 (hysterectomy), RHQ305 (both ovaries removed), RHQ540 (hormone use) | — |
| Covariates | BMX, COT, FASTQX, UCPREG | BMXBMI, LBXCOT (serum cotinine), **PHDSESN (exam session, for diurnal hormone variation)**, URXPREG | — |

### 4.2 Design facts that shape the analysis
- Phenols, phthalates and PFAS were measured in a **one-third subsample B** (ages 6+ for urine, 12+
  for serum PFAS). Hormones were measured in the full MEC sample. So **the analytic weight is the
  subsample weight WTSB2YR, divided by 2 when pooling the two cycles.** Phase 2 will check at SEQN
  level that the three files share one subsample.
- **LOD handling:** NHANES has already replaced values below the LOD with LOD/√2 and set the `LC`
  flag. We'll keep that as the primary method, pre-register the approach, and run a sensitivity
  analysis (e.g. multiple imputation from a censored log-normal distribution).
- **2013–14 PFOA/PFOS** are in a separate surplus-specimen file with its own weight. Choices are:
  (a) analyse PFAS for 2015–16 only, or (b) use the SSPFAS subset with WTSSBH2Y. Decision needed
  below.
- **No sex-hormone panel after 2015–16** (TST_J doesn't exist), which confirms the 2013–2016 window.

### 4.3 Thyroid
- **Not measured in 2013–2016.** The latest thyroid panel is **THYROD_G (2011–12)**: TSH, free and
  total T4 and T3, TPO and TG antibodies, all on **subsample A**. EPH_G, PP_G, PHTHTE_G and PFC_G
  (which includes LBXPFOA and LBXPFOS) are also on subsample A (WTSA2YR), so a coherent secondary
  **2011–12 thyroid arm** is possible. TST_G has testosterone only, with no estradiol or SHBG.

### 4.4 Sunscreen deep-dive: what the FDA studies can and can't support
- Matta et al., *JAMA* 2019;321(21):2082–91 (PMID 31058986) and *JAMA* 2020;323(3):256–67
  (PMID 31961417, n = 48). Participants applied 2 mg/cm² to 75% of body surface area, 4 times a
  day, under **maximal-use** conditions. Geometric-mean Cmax for all six filters exceeded the FDA's
  **0.5 ng/mL** threshold after a single application on day 1.
- The 0.5 ng/mL figure is a **trigger for further toxicology testing, not a safety limit**. The
  studies show systemic absorption. They don't show harm.
- **Mismatch we must be honest about:** NHANES measures *spot-urine* benzophenone-3 in ng/mL, while
  the FDA threshold is for *plasma*. The two can't be compared directly. The pre-registered plan
  will put the two distributions side by side and label them clearly. Any urine-to-plasma
  back-calculation will be a clearly labelled sensitivity analysis with its assumptions sourced.
  NHANES 2013–16 also predates those studies and reflects ordinary use, not maximal use.

## 5. Toolchain check
| Tool | Available | Licence | Note |
|---|---|---|---|
| Python 3.12 | ✅ `/opt/homebrew/bin/python3.12` | PSF | |
| dbt-core 1.12.5 + dbt-duckdb 1.11.0, duckdb 1.5.5 | ✅ PyPI | Apache-2 / MIT | |
| dagster 1.13.23 + dagster-dbt 0.29.23 | ✅ PyPI | Apache-2 | |
| pandera 0.33.1 | ✅ PyPI | MIT | Chosen over Great Expectations: lighter, typed, pytest-friendly |
| samplics 0.6.1 | ✅ PyPI | MIT | Python survey-weighted estimation |
| gWQS 3.0.5, qgcomp 2.19.5, bkmr 0.2.2, survey 4.5 | ✅ CRAN | GPL | No maintained Python ports. **R is not installed on this Mac** (as of this report; R 4.6.1 was installed for Phase 5) |
| rpy2 3.6.8 | ✅ PyPI | GPL-2 | Bridge to R |
| Hosting | GitHub Releases (parquet), GitHub Pages (dbt docs + DuckDB-WASM explorer) | free | Cloudflare R2 appears to need a payment method on file (community reports from 2026), so we **won't use R2** under the free-only rule |

## 6. Decisions needed before Phase 2
1. **CTX API key.** Email `ccte_api@epa.gov` to request a free key, then set `CTX_API_KEY` (never
   committed; stored as a GitHub Actions secret for CI). Until then I can build against the CC0 bulk
   files.
2. **Install R** (`brew install r`) for WQS, quantile g-computation and BKMR through rpy2. The
   alternative is running R only in CI.
3. **Gold set labelling.** 500 "hand-labelled" strings should be labelled by a person. Proposal: I
   draft a candidate label with evidence links for each string, **you confirm or correct each one**,
   and the file records annotator and status. Or you label a subset blind to estimate agreement.
4. **Open Food Facts:** drop from v1 (recommended) or include an additives-only slice.
5. **2013–14 PFOA/PFOS:** use the SSPFAS surplus subset with its own weight, or limit PFOA/PFOS to
   2015–16.
6. **Thyroid:** add the 2011–12 subsample-A thyroid arm as a secondary analysis, or leave thyroid out.
7. **CosIng through its undocumented public API.** OK, given it's the only live bulk route?

Sources: [OBF data & licence](https://world.openbeautyfacts.org/data) ·
[OFF API rate limits](https://openfoodfacts.github.io/openfoodfacts-server/api/) ·
[CSCP on CHHS](https://data.chhs.ca.gov/dataset/chemicals-in-cosmetics) ·
[CosIng](https://ec.europa.eu/growth/tools-databases/cosing/) ·
[EC legal notice](https://commission.europa.eu/legal-notice_en) ·
[CTX APIs about](https://www.epa.gov/comptox-tools/computational-toxicology-and-exposure-apis-about) ·
[CTX API docs](https://comptox.epa.gov/ctx-api/docs/bioactivity.html) ·
[ToxCast invitrodb v4.3](https://epa.figshare.com/articles/dataset/ToxCast_Database_invitroDB_/6062623) ·
[PUG-REST policy (NAR 2018)](https://academic.oup.com/nar/article/46/W1/W563/4990016) ·
[NHANES 2013–14 EPHPP_H](https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2013/DataFiles/EPHPP_H.htm) ·
[Matta 2020 JAMA](https://pubmed.ncbi.nlm.nih.gov/31961417/) ·
[Matta 2019 JAMA](https://pubmed.ncbi.nlm.nih.gov/31058986/) ·
[R2 card requirement (community)](https://community.cloudflare.com/t/why-using-r2-free-tier-involves-giving-card-info/945179)
