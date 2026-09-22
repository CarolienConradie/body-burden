-- One row per tested sample x assay endpoint (ToxCast v4.3). Active = hitc >= 0.9, the
-- ToxCast research convention; negative hitc = response in the unintended direction.
select
    cast(aeid as integer) as aeid,
    spid,
    dtxsid,
    cast(pubchem_outcome as integer) as pubchem_outcome,
    ac50_um,
    hitc,
    bmd_um,
    hitc >= 0.9 as is_active,
    version as invitrodb_version
from {{ source('raw_toxcast', 'sample_hits') }}
