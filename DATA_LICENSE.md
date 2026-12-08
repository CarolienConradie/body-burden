# Data licences and attribution

The code in this repository is MIT-licensed ([`LICENSE`](LICENSE)). The **data** it builds is
not the project's to license freely: each file inherits terms from the sources it is made from.
This file records those terms and how this project meets them. It is a record, not legal advice.

## Sources

| Source | Terms | What this project must do |
|---|---|---|
| [Open Beauty Facts](https://world.openbeautyfacts.org/) and [Open Products Facts](https://world.openproductsfacts.org/) | Database: [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Contents: [DbCL 1.0](https://opendatacommons.org/licenses/dbcl/1-0/) | Attribute, and offer any derived database that is shared publicly under ODbL 1.0 (share-alike) |
| [EU CosIng](https://ec.europa.eu/growth/tools-databases/cosing/) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (Commission Decision 2011/833/EU) | Attribute: © European Union, CosIng database |
| [US EPA ToxCast invitrodb v4.3](https://www.epa.gov/comptox-tools/exploring-toxcast-data) | [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/) | Nothing required; credited as a courtesy |
| [PubChem](https://pubchem.ncbi.nlm.nih.gov/) | US Government work, public domain; some deposited synonyms carry their depositors' terms | Credited; only identifiers, synonyms used for matching, and molar masses are used |
| [CDC NHANES 2011–16](https://www.cdc.gov/nchs/nhanes/) | US Government work, public domain | Credited (National Center for Health Statistics). No participant-level data is redistributed |
| [California Safe Cosmetics Program](https://data.chhs.ca.gov/dataset/596b5eed-31de-4fd8-a645-249f3f9b19c4) (California Department of Public Health, via the CHHS Open Data Portal) | **No licence stated** on the data portal; a California public record | Used locally only: **left out of every public build** (see below) |

## Files a data release would carry

`publish.yml` attaches these to a GitHub Release. It has not been run yet.

| File | Built from | Licence it carries |
|---|---|---|
| `products.parquet`, `ingredients.parquet` | Open Beauty Facts / Open Products Facts, matched to CosIng | **ODbL 1.0**, as derived databases of the Open Facts databases. Contains information from Open Beauty Facts and Open Products Facts, made available under the ODbL |
| `chemicals.parquet` | CosIng, ToxCast, PubChem identifiers | CC BY 4.0 attribution to CosIng applies |
| `evidence.parquet` | ToxCast invitrodb v4.3 | CC0 |
| `regulation.parquet` | CosIng annex status (CSCP report counts in local builds only; empty in public ones) | CC BY 4.0 attribution to CosIng |
| `phase4.json`, `resolution_test.json` | This project's own evidence summaries | MIT, as part of this repository |

## Decided: CSCP stays out of public releases

The CSCP portal says "No License Provided". California public records are generally reusable,
but no licence grants it explicitly, so the owner decided (1 December 2026) to keep the CSCP
report counts for local use only.

- The hosted explorer ([body-burden-explorer.vercel.app](https://body-burden-explorer.vercel.app))
  is built with `make explorer-site`, which exports with `--public`: the `cscp_products`,
  `cscp_companies` and `cscp_chemical_name` columns of `regulation.parquet` are empty, a chemical
  known only from CSCP reports is dropped, and `manifest.json` lists what was withheld and why.
- `make explorer-data` (local use) still carries them.
- The evidence files in `docs/evidence/` and the reports quoting them carry no CSCP figures
  either. `verify_sources.py` and `phase2_quality_report.py` write theirs to
  `data/results/*_local.json`, which is git-ignored. On 8 December 2026 they were also taken out
  of this repository's history.
- `publish.yml` has not been run. It builds the release and Pages from the same `--public` export, and stops if a withheld column carries any value.
