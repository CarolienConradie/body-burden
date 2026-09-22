-- Product x ingredient mention with how it was matched. `position` is label order (a
-- rank, not a dose). Match confidence reflects the frozen matcher's test evaluation:
-- exact and synonym matches were precise; fuzzy and embedding matches much less so
-- (docs/phase3_report.md).
select
    m.product_id,
    m.position,
    m.raw_text,
    m.normalised_text,
    m.may_contain,
    r.stage as match_stage,
    case
        when r.stage in ('exact', 'synonym') then 'high'
        when r.stage in ('fuzzy', 'embedding') then 'low'
        else 'unmatched'
    end as match_confidence,
    r.cosing_substance_id,
    r.inci,
    r.entity_class
from {{ ref('stg_ingredient_mentions') }} m
left join {{ ref('int_ingredient_resolution') }} r using (normalised_text)
