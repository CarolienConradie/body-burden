# Target data model

**Built (Phases 2–5):**
- the raw layer and all staging models;
- entity resolution (`int_ingredient_strings`, `int_ingredient_resolution`);
- ToxCast endocrine evidence (`int_endocrine_endpoints`, `int_chemical_endpoint_activity`,
  `mart_chemical_endocrine_evidence`);
- the identity bridges (`int_cosing_dtxsid`, NHANES parent identity);
- the product marts (`dim_product`, `fct_product_ingredient`, `dim_chemical`,
  `mart_product_endocrine_profile`);
- the NHANES analytic tables, as **Python assets rather than dbt marts**: `derived/nhanes_analytic`
  (2013–16) and `derived/nhanes_thyroid` (2011–12).

Two differences from the design below, both deliberate:

- **The NHANES tables are not dbt models.** They need molar sums fetched from PubChem at build
  time, isomer sums, menopausal-status logic and drug-name matching - work that belongs in tested
  Python, not in SQL - and the survey analysis reads them from CSV in R. They are still assets with
  declared dependencies on every staging model they touch, so the lineage is unbroken; only the
  engine differs. The design called this `mart_nhanes_analytic`.
- **ER/AR model predictions are absent** (they need a CTX key), and bioactivity comes from
  ToxCast's keyless PubChem export.

Two halves meet at one table: **`dim_chemical`**, keyed on the EPA DSSTox substance ID (`dtxsid`).
Products reach it through ingredient-string resolution. NHANES biomarkers reach it through a
curated metabolite → parent-chemical map. Nothing joins products to people.

## 1. Lineage (raw → staging → intermediate → marts)

```mermaid
flowchart LR
  subgraph RAW["raw (parquet, partitioned by snapshot_date, never committed)"]
    OBF[Open Beauty Facts dump]
    OPF[Open Products Facts dump]
    CSCP[CSCP CSV]
    COS[CosIng search API]
    PC[PubChem PUG-REST]
    CTX[CTX API: chemical / bioactivity / models]
    TXC[ToxCast v4.3 annotations + cytotox]
    NH[NHANES .xpt: G / H / I]
  end

  subgraph STG["staging (dbt, 1:1 with source, typed + renamed)"]
    s_prod[stg_product]
    s_ing[stg_product_ingredient_raw]
    s_cscp[stg_cscp_report]
    s_cos[stg_cosing_ingredient]
    s_syn[stg_chemical_synonym]
    s_bio[stg_bioactivity_hit]
    s_mod[stg_er_ar_model]
    s_assay[stg_assay]
    s_cyto[stg_cytotox]
    s_nh[stg_nhanes_* per file]
  end

  subgraph INT["intermediate"]
    i_norm[int_ingredient_string_normalised]
    i_res[int_ingredient_resolution<br/>exact → synonym → fuzzy → embedding]
    i_chem[int_chemical_identity]
    i_bio[int_bioactivity_filtered<br/>cytotox-burst flags]
    i_part[int_nhanes_participant]
    i_meas[int_nhanes_measurement<br/>LOD flag, creatinine]
  end

  subgraph MART["marts (published parquet + DuckDB-WASM explorer)"]
    m_chem[dim_chemical]
    m_prod[dim_product]
    m_pi[fct_product_ingredient]
    m_card[mart_chemical_endocrine_evidence]
    m_prof[mart_product_endocrine_profile]
    m_res[resolution metrics<br/>docs/evidence/resolution_test.json]
    m_nh[derived/nhanes_analytic + nhanes_thyroid<br/>one row per SEQN x cycle, Python asset]
  end

  OBF --> s_prod & s_ing
  OPF --> s_prod & s_ing
  CSCP --> s_cscp
  COS --> s_cos
  PC --> s_syn
  CTX --> s_syn & s_bio & s_mod
  TXC --> s_assay & s_cyto
  NH --> s_nh

  s_ing --> i_norm --> i_res
  s_cos --> i_chem
  s_syn --> i_chem
  s_cscp --> i_chem
  i_chem --> i_res
  s_bio --> i_bio
  s_assay --> i_bio
  s_cyto --> i_bio
  s_nh --> i_part & i_meas

  i_chem --> m_chem
  s_prod --> m_prod
  i_res --> m_pi & m_res
  i_bio --> m_card
  s_mod --> m_card
  m_card --> m_prof
  m_pi --> m_prof
  i_part --> m_nh
  i_meas --> m_nh
  m_chem -. analyte_map .- m_nh
```

## 2. Entity-relationship model

```mermaid
erDiagram
  dim_product ||--o{ fct_product_ingredient : lists
  fct_product_ingredient }o--|| ingredient_string : "raw text normalises to"
  ingredient_string ||--o| ingredient_resolution : "resolved by"
  ingredient_resolution }o--o| dim_chemical : "maps to (nullable)"
  dim_chemical ||--o{ chemical_synonym : has
  dim_chemical ||--o| cosing_ingredient : "INCI entry"
  dim_chemical ||--o{ cscp_report : "reported in"
  dim_chemical ||--o{ bioactivity_hit : tested
  bioactivity_hit }o--|| assay : in
  dim_chemical ||--o| chemical_cytotox : "cytotox burst"
  dim_chemical ||--o{ er_ar_model_prediction : predicted
  dim_chemical ||--o{ nhanes_analyte_map : "parent of"
  nhanes_analyte_map ||--o{ nhanes_measurement : "measured as"
  nhanes_participant ||--o{ nhanes_measurement : gives
  nhanes_participant ||--o| nhanes_hormone : has

  dim_product {
    string product_id PK "source || ':' || code"
    string source "obf | opf"
    string code "barcode, unique only within a source"
    string product_name
    string brand
    string[] categories_tags
    string[] countries
    date snapshot_date
  }
  fct_product_ingredient {
    string product_id FK
    int position "label order; rank, not a dose"
    string raw_text
    string normalised_text FK
  }
  ingredient_string {
    string normalised_text PK
    int n_products
    string language_guess
  }
  ingredient_resolution {
    string normalised_text PK
    string dtxsid FK "null if unresolved"
    string resolution_class "chemical | undisclosed_mixture (parfum) | botanical | polymer | non_chemical | unresolved"
    string stage "exact | synonym | fuzzy | embedding"
    float score
    string matched_on
    string resolver_version
  }
  dim_chemical {
    string dtxsid PK
    string preferred_name
    string casrn
    string inchikey
    int pubchem_cid
    string inci_name
  }
  chemical_synonym {
    string dtxsid FK
    string synonym
    string source "ctx | pubchem | cosing"
    string quality "valid | good | other (CTX rank)"
  }
  cosing_ingredient {
    string inci_name PK
    string casrn
    string[] functions
    string annex_ref
    string status
  }
  cscp_report {
    int cdph_id
    string casrn
    string chemical_name
    string primary_category
    date initial_report_date
    date discontinued_date
  }
  assay {
    int aeid PK
    string endpoint_name
    string gene_symbol
    string intended_target_family
    string signal_direction
  }
  bioactivity_hit {
    string dtxsid FK
    int aeid FK
    float hitcall
    float ac50_um
    float acc_um
    string[] flags
    bool below_cytotox_burst
    string invitrodb_version
  }
  chemical_cytotox {
    string dtxsid PK
    float cytotox_median_um
    float cytotox_lower_bound_um
  }
  er_ar_model_prediction {
    string dtxsid FK
    string model "CERAPP | COMPARA | ToxCast Pathway AUC"
    string receptor "ER | AR"
    string agonist
    string antagonist
    string binding
  }
  nhanes_participant {
    int seqn PK
    string cycle "G | H | I"
    int sex
    int age_years
    int race_eth
    float pir
    float bmi
    float cotinine
    string menopausal_status "derived; rules pre-registered"
    int exam_session
    float wt_mec
    float wt_subsample "WTSB2YR / WTSA2YR / WTSSBH2Y"
    int sdmvpsu
    int sdmvstra
  }
  nhanes_analyte_map {
    string nhanes_variable PK "e.g. URXMHH"
    string analyte_name "MEHHP"
    string parent_dtxsid FK "DEHP"
    string matrix "urine | serum"
    string unit
  }
  nhanes_measurement {
    int seqn FK
    string nhanes_variable FK
    float value "NHANES LOD/sqrt(2) fill kept"
    bool below_lod
    float urine_creatinine_mg_dl
  }
  nhanes_hormone {
    int seqn FK
    float testosterone_ng_dl
    float estradiol_pg_ml
    float shbg_nmol_l
    bool any_below_lod
  }
```

## 3. Join keys and where they break

| Join | Key | Known failure mode | Handling |
|---|---|---|---|
| Product → ingredient | `product_id` + position | 80% of products have no ingredient text (20,610 of 105,370 do) | Excluded from profiles; the share is reported in `docs/evidence/phase4.json` |
| Ingredient string → chemical | normalised text → `dtxsid` | INCI vs trade names, typos, languages, "parfum", botanicals, polymers | 5-stage matcher (exact, synonym, fuzzy, embedding, PubChem - the last disabled in the frozen config), each match stamped with stage and score; precision and recall per stage on the sealed test split, in `docs/evidence/resolution_test.json` |
| CosIng / CSCP → chemical | CAS → `dtxsid` via CTX | One CAS maps to several substances; CAS missing on some CSCP rows | CTX exact CAS search; one-to-many kept, flagged ambiguous |
| Chemical → bioactivity | `dtxsid` | Many cosmetic ingredients never tested in ToxCast | "Not tested" shown explicitly, **never** read as "inactive" |
| Biomarker → parent chemical | `nhanes_variable` → `parent_dtxsid` | Many metabolites per parent (DEHP → MEHP, MEHHP, MEOHP, MECPP); some metabolites come from several parents | Curated seed table (`seeds/nhanes_analyte_map.csv`) with a citation per row; many-to-one allowed |
| Participant ↔ labs | `SEQN` within a cycle | Subsample membership differs by lab, and a lab can move between files across cycles (2013–14 PFOA/PFOS live in SSPFAS, not PFAS) | Analytic subsample defined once in `derived/nhanes_analytic`, with explicit `wt_pooled` and `wt_cycle` columns and a column layout read off the raw files per cycle |

## 4. Profile design (no single score)

`mart_product_endocrine_profile` has one row per **product × resolved ingredient × endpoint
family** (ER agonist, ER antagonist, AR agonist, AR antagonist, steroidogenesis, thyroid). Each row
carries the evidence as columns: tested yes/no, n active of n tested, lowest AC50, whether that AC50
sits below the cytotox burst, CERAPP/CoMPARA call, pathway AUC, and whether NHANES measures this
chemical or a metabolite. The explorer shows which ingredients drive each endpoint and links out to
the assay evidence. **It never adds rows into a score, and it never labels a product "toxic".**
