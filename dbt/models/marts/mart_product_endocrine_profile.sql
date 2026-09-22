-- For each product: every ingredient that resolves to a chemical ToxCast tested, and what
-- ToxCast found per endocrine endpoint family. Transparent by design: no summed score, no
-- "toxic" label. An assay hit shows a chemical *can* act on a target at some
-- concentration in a dish. It says nothing about the dose reaching a person from a product.
select
    i.product_id,
    i.position,
    i.raw_text,
    i.inci,
    i.match_stage,
    i.match_confidence,
    i.may_contain,
    x.dtxsid,
    x.n_dtxsids as cosing_entry_dtxsid_count,
    c.chemical_name,
    c.measured_in_nhanes,
    c.nhanes_biomarkers,
    e.endpoint_family,
    e.n_endpoints_tested,
    e.n_endpoints_active,
    e.n_endpoints_active_below_cytotox,
    e.n_endpoints_specific_multi_sample,
    e.min_specific_ac50_um,
    e.cytotox_lower_bound_um,
    e.specific_active_endpoints
from {{ ref('fct_product_ingredient') }} i
join {{ ref('int_cosing_dtxsid') }} x on x.substance_id = i.cosing_substance_id
left join {{ ref('dim_chemical') }} c using (dtxsid)
left join {{ ref('mart_chemical_endocrine_evidence') }} e using (dtxsid)
