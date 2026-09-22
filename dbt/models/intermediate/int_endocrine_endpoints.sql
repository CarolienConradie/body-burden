-- ToxCast assay endpoints grouped into endocrine endpoint families. Rules, in order:
--   1. Any H295R assay measures steroid-hormone production -> steroidogenesis (its
--      endpoints are annotated with receptor genes, so gene alone would misfile them).
--   2. Aromatase (CYP19A1) inhibition -> steroidogenesis.
--   3. ESR1/ESR2 and AR by assay function and signal direction -> agonist / antagonist /
--      binding. Binding can't tell agonist from antagonist, so it is its own family.
--   4. Thyroid targets (TPO, TSHR, THRA, THRB, SLC5A5, DIO1-3, TTR) -> thyroid.
-- Viability endpoints are excluded: they measure cell death, not an endocrine target.
-- AIME "_Shift" endpoints are excluded: they compare potency with vs without metabolic
-- activation, so they are not agonist or antagonist readouts themselves.
with base as (
    select e.aeid, e.assay_component_endpoint_name, e.assay_name, e.assay_function_type,
           e.signal_direction, e.is_burst_assay, e.is_cell_viability_assay, t.gene_symbol
    from {{ ref('stg_toxcast_assay_endpoints') }} e
    left join {{ ref('stg_toxcast_assay_targets') }} t using (aeid)
    where coalesce(e.assay_function_type, '') <> 'viability'
      and not coalesce(e.is_cell_viability_assay, false)
      and not regexp_matches(e.assay_component_endpoint_name, 'AIME.*_Shift$')
),
classified as (
    select *,
        case
            when assay_name ilike '%H295R%' then 'steroidogenesis'
            when gene_symbol = 'CYP19A1' then 'steroidogenesis'
            when gene_symbol in ('ESR1', 'ESR2') and assay_function_type = 'binding' then 'ER_binding'
            when gene_symbol in ('ESR1', 'ESR2') and (assay_function_type = 'antagonist'
                 or (assay_function_type in ('reporter gene', 'ratio', 'signaling') and signal_direction = 'loss'))
                 then 'ER_antagonist'
            when gene_symbol in ('ESR1', 'ESR2') and assay_function_type in
                 ('agonist', 'reporter gene', 'ratio', 'signaling') then 'ER_agonist'
            when gene_symbol = 'AR' and assay_function_type = 'binding' then 'AR_binding'
            when gene_symbol = 'AR' and (assay_function_type = 'antagonist'
                 or (assay_function_type in ('reporter gene', 'ratio', 'signaling') and signal_direction = 'loss'))
                 then 'AR_antagonist'
            when gene_symbol = 'AR' and assay_function_type in
                 ('agonist', 'reporter gene', 'ratio', 'signaling') then 'AR_agonist'
            when gene_symbol in ('TPO', 'TSHR', 'THRA', 'THRB', 'SLC5A5', 'DIO1', 'DIO2', 'DIO3', 'TTR')
                 then 'thyroid'
        end as endpoint_family
    from base
)
select distinct aeid, assay_component_endpoint_name, assay_name, endpoint_family,
       assay_function_type, signal_direction, is_burst_assay
from classified
where endpoint_family is not null
