-- Known-answer test: well-characterised reference chemicals must come out as the
-- literature says. Returns a row (= failure) for each expectation that doesn't hold.
--   17beta-estradiol and bisphenol A: specific, replicated ER agonist activity.
--   Sucrose: no ER-agonist activity at all.
with ev as (
    select c.chemical_name, e.endpoint_family, e.n_endpoints_active,
           e.n_endpoints_specific_multi_sample
    from {{ ref('mart_chemical_endocrine_evidence') }} e
    join {{ ref('dim_chemical') }} c using (dtxsid)
),
expectations as (
    select '17beta-Estradiol' as chemical_name, 'replicated' as expect
    union all select 'Bisphenol A', 'replicated'
    union all select 'Sucrose', 'inactive'
)
select x.chemical_name, x.expect, ev.n_endpoints_active, ev.n_endpoints_specific_multi_sample
from expectations x
left join ev on ev.chemical_name = x.chemical_name and ev.endpoint_family = 'ER_agonist'
where (x.expect = 'replicated' and coalesce(ev.n_endpoints_specific_multi_sample, 0) = 0)
   or (x.expect = 'inactive' and (ev.chemical_name is null or ev.n_endpoints_active > 0))
