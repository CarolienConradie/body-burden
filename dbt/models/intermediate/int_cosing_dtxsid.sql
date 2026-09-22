-- CosIng entry -> DTXSID via CAS number against the ToxCast chemical library (the cytotox
-- table carries CAS and DTXSID for every chemical ToxCast tested). An entry whose CAS
-- numbers aren't in the library gets no row: it was never tested, which is not the same
-- as tested and inactive. One entry can list several CAS numbers, so it can map to
-- several DTXSIDs; `n_dtxsids` flags that.
with cas as (
    select substance_id, unnest(casrn_list) as casrn
    from {{ ref('stg_cosing_ingredients') }}
),
mapped as (
    select distinct cas.substance_id, cas.casrn, t.dtxsid, t.chemical_name
    from cas join {{ ref('stg_toxcast_cytotox') }} t on t.casrn = cas.casrn
)
select *, count(*) over (partition by substance_id) as n_dtxsids
from mapped
