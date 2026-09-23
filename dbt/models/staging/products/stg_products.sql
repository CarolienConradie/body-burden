-- One row per product in the latest Open Beauty Facts / Open Products Facts snapshot.
-- A barcode can appear more than once in a dump; we keep the most recently modified
-- record and count the copies, so the duplication stays visible.
with obf as ({{ latest_snapshot(source('raw_products', 'open_beauty_facts')) }}),
opf as ({{ latest_snapshot(source('raw_products', 'open_products_facts')) }}),
unioned as (
    select 'obf' as catalogue, * from obf
    union all by name
    select 'opf' as catalogue, * from opf
),
typed as (
    select
        catalogue || ':' || trim(code) as product_id,
        catalogue,
        trim(code) as code,
        nullif(trim({{ decode_html_entities('product_name') }}), '') as product_name,
        nullif(trim(generic_name), '') as generic_name,
        nullif(trim(brands), '') as brands,
        list_filter(string_split(coalesce(categories_tags, ''), ','), x -> x <> '') as categories_tags,
        list_filter(string_split(coalesce(countries_en, ''), ','), x -> x <> '') as countries,
        nullif(trim(ingredients_text), '') as ingredients_text,
        to_timestamp(try_cast(created_t as bigint)) as created_at,
        to_timestamp(try_cast(last_modified_t as bigint)) as last_modified_at,
        snapshot_date
    from unioned
)
select
    * exclude (rn),
from (
    select
        *,
        count(*) over (partition by product_id) as n_dump_copies,
        row_number() over (partition by product_id order by last_modified_at desc nulls last) as rn
    from typed
)
where rn = 1
