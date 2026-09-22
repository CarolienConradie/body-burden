-- Chemical x assay-endpoint activity, collapsing replicate samples:
--   is_active            at least half of the chemical's samples are active (hitc >= 0.9)
--   ac50_um              median AC50 of the active samples
--   below_cytotox_burst  active at a concentration below the chemical's cytotoxicity lower
--                        bound. Activity at or above it may just be cells dying, not a
--                        specific effect on the target.
with per_chem as (
    select
        dtxsid,
        aeid,
        count(*) as n_samples,
        count(*) filter (where is_active) as n_active_samples,
        max(hitc) as max_hitc,
        median(ac50_um) filter (where is_active) as ac50_um
    from {{ ref('stg_toxcast_sample_hits') }}
    group by dtxsid, aeid
)
select
    p.*,
    p.n_active_samples * 2 >= p.n_samples as is_active,
    c.cytotox_lower_bound_um,
    c.cytotox_median_um,
    (p.n_active_samples * 2 >= p.n_samples)
        and p.ac50_um < coalesce(c.cytotox_lower_bound_um, 1e9) as below_cytotox_burst
from per_chem p
left join {{ ref('stg_toxcast_cytotox') }} c using (dtxsid)
