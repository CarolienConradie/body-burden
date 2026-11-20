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
| [California Safe Cosmetics Program](https://data.chhs.ca.gov/dataset/596b5eed-31de-4fd8-a645-249f3f9b19c4) (California Department of Public Health, via the CHHS Open Data Portal) | **No licence stated** on the data portal; a California public record | Attributed. Whether its counts may be redistributed in a public release is **an open decision** (see below) |

## Files a data release would carry

`publish.yml` attaches these to a GitHub Release. It has not been run yet.

| File | Built from | Licence it carries |
|---|---|---|
| `products.parquet`, `ingredients.parquet` | Open Beauty Facts / Open Products Facts, matched to CosIng | **ODbL 1.0**, as derived databases of the Open Facts databases. Contains information from Open Beauty Facts and Open Products Facts, made available under the ODbL |
| `chemicals.parquet` | CosIng, ToxCast, PubChem identifiers | CC BY 4.0 attribution to CosIng applies |
| `evidence.parquet` | ToxCast invitrodb v4.3 | CC0 |
| `regulation.parquet` | CosIng annex status and CSCP report counts | CC BY 4.0 attribution to CosIng; CSCP attributed, terms not stated |
| `phase4.json`, `resolution_test.json` | This project's own evidence summaries | MIT, as part of this repository |

## Open decision: CSCP in a public release

The CSCP portal says "No License Provided". California public records are generally reusable,
but no licence grants it explicitly. Before a public release, the owner decides between:

1. ship the CSCP report counts in `regulation.parquet` with attribution, or
2. drop the CSCP columns from the released file and keep them for local use only.

Until then, nothing has been published: `publish.yml` runs only by hand.
