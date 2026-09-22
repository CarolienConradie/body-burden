-- Chemicals that link products, ToxCast and NHANES, keyed by DTXSID.
with toxcast as (
    select dtxsid, chemical_name, casrn, cytotox_median_um, cytotox_lower_bound_um
    from {{ ref('stg_toxcast_cytotox') }}
),
nhanes as (
    select i.dtxsid, string_agg(distinct m.analyte_abbrev, ', ') as nhanes_biomarkers,
           string_agg(distinct m.matrix, ', ') as nhanes_matrix
    from {{ source('derived', 'nhanes_parent_identity') }} i
    join {{ ref('nhanes_analyte_map') }} m using (parent_name)
    where i.dtxsid is not null
    group by i.dtxsid
)
select
    coalesce(t.dtxsid, n.dtxsid) as dtxsid,
    t.chemical_name,
    t.casrn,
    t.dtxsid is not null as in_toxcast_library,
    t.cytotox_median_um,
    t.cytotox_lower_bound_um,
    n.nhanes_biomarkers,
    n.nhanes_matrix,
    n.dtxsid is not null as measured_in_nhanes
from toxcast t
full outer join nhanes n using (dtxsid)
