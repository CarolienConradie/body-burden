-- Distinct normalised ingredient strings with how widely they are used. This is the unit
-- the matcher resolves and the gold set samples (plan §12). Frequency strata:
--   head  = top 1% of strings by product count
--   tail  = strings seen in exactly one product
--   torso = everything else
with counts as (
    select
        normalised_text,
        count(distinct product_id) as n_products,
        count(*) as n_mentions,
        min(raw_text) as example_raw_text,
        any_value(parser_version) as parser_version
    from {{ ref('stg_ingredient_mentions') }}
    group by normalised_text
),
ranked as (
    select *, percent_rank() over (order by n_products desc) as pct_rank from counts
)
select
    normalised_text,
    n_products,
    n_mentions,
    example_raw_text,
    case
        when pct_rank < 0.01 then 'head'
        when n_products = 1 then 'tail'
        else 'torso'
    end as frequency_stratum,
    parser_version
from ranked
