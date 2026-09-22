-- One row per product in the latest catalogue snapshot.
select
    product_id, catalogue, code, product_name, brands, categories_tags, countries,
    ingredients_text is not null as has_ingredient_list,
    last_modified_at, snapshot_date
from {{ ref('stg_products') }}
