-- Product x ingredient mentions from the parser. `position` is label order: a rank, not a dose.
select
    product_id,
    cast(position as integer) as position,
    raw_text,
    normalised_text,
    may_contain,
    parser_version
from {{ source('derived', 'ingredient_mentions') }}
