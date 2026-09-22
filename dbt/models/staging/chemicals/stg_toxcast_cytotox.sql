-- Cytotoxicity "burst" per chemical. In-vitro hits at or above this concentration may
-- reflect a cell dying rather than a specific receptor effect.
select
    dsstox_substance_id as dtxsid,
    casn as casrn,
    chnm as chemical_name,
    try_cast(cytotox_median_um as double) as cytotox_median_um,
    try_cast(cytotox_lower_bound_um as double) as cytotox_lower_bound_um,
    try_cast(cytotox_mad as double) as cytotox_mad,
    try_cast(ntested as integer) as n_cytotox_assays_tested,
    try_cast(nhit as integer) as n_cytotox_assays_hit,
    version as invitrodb_version
from {{ source('raw_toxcast', 'cytotox') }}
