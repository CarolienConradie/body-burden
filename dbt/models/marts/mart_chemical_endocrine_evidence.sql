-- Per chemical x endocrine endpoint family: what ToxCast tested and found. This is hazard
-- evidence from cells and proteins in a dish. It says nothing about dose in people.
--
-- Limitation of the source (ToxCast's PubChem export): no curve-fit caution flags, so an
-- active call can rest on a potency extrapolated below the tested range. The support
-- columns make that visible: an endpoint "active" on a single sample is weaker evidence
-- than one active across replicate samples.
select
    a.dtxsid,
    f.endpoint_family,
    count(*) as n_endpoints_tested,
    count(*) filter (where a.is_active) as n_endpoints_active,
    count(*) filter (where a.below_cytotox_burst) as n_endpoints_active_below_cytotox,
    count(*) filter (where a.below_cytotox_burst and a.n_active_samples >= 2)
        as n_endpoints_specific_multi_sample,
    min(a.ac50_um) filter (where a.below_cytotox_burst) as min_specific_ac50_um,
    min(a.ac50_um) filter (where a.is_active) as min_active_ac50_um,
    any_value(a.cytotox_lower_bound_um) as cytotox_lower_bound_um,
    string_agg(f.assay_component_endpoint_name, ', ' order by a.ac50_um)
        filter (where a.below_cytotox_burst) as specific_active_endpoints
from {{ ref('int_chemical_endpoint_activity') }} a
join {{ ref('int_endocrine_endpoints') }} f using (aeid)
group by a.dtxsid, f.endpoint_family
