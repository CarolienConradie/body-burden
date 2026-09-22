-- One row per distinct ingredient string: which stage resolved it (null = abstained), to
-- which CosIng entry and chemical identity, and the entity's class.
select
    s.normalised_text,
    s.n_products,
    s.n_mentions,
    s.frequency_stratum,
    r.stage,
    r.substance_id as cosing_substance_id,
    r.inci,
    r.dtxsid,
    r.entity_class,
    r.matched_key,
    r.matched_name,
    r.score,
    r.note,
    r.matcher_status
from {{ ref('int_ingredient_strings') }} s
left join {{ source('derived', 'ingredient_resolution') }} r using (normalised_text)
