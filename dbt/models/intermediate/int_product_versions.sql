{{ config(materialized='incremental', unique_key=['product_id', 'ingredients_hash'],
          incremental_strategy='delete+insert') }}
-- Incremental history of product ingredient lists across snapshots. A new row appears
-- only when a product's ingredient text changes, so reformulations are traceable
-- without storing every weekly dump.
select
    product_id,
    md5(coalesce(ingredients_text, '')) as ingredients_hash,
    ingredients_text,
    last_modified_at,
    snapshot_date as first_seen_snapshot
from {{ ref('stg_products') }}
{% if is_incremental() %}
where (product_id, md5(coalesce(ingredients_text, ''))) not in (
    select (product_id, ingredients_hash) from {{ this }}
)
{% endif %}
