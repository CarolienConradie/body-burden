-- California Safe Cosmetics Program: one row per product x reported chemical x report.
-- Prop 65 listing is about cancer and reproductive toxicity. It is not evidence of
-- endocrine activity, and nothing downstream treats it as such.
select
    cast(CDPHId as integer) as cdph_id,
    ProductName as product_name,
    cast(CSFId as integer) as csf_id,
    CSF as csf,
    cast(CompanyId as integer) as company_id,
    CompanyName as company_name,
    BrandName as brand_name,
    cast(PrimaryCategoryId as integer) as primary_category_id,
    PrimaryCategory as primary_category,
    cast(SubCategoryId as integer) as sub_category_id,
    SubCategory as sub_category,
    cast(ChemicalId as integer) as chemical_id,
    ChemicalName as chemical_name,
    nullif(trim(CasNumber), '') as casrn_raw,
    case when {{ cas_is_valid('trim(CasNumber)') }} then trim(CasNumber) end as casrn,
    try_strptime(InitialDateReported, '%m/%d/%Y')::date as initial_date_reported,
    try_strptime(MostRecentDateReported, '%m/%d/%Y')::date as most_recent_date_reported,
    try_strptime(DiscontinuedDate, '%m/%d/%Y')::date as discontinued_date,
    try_strptime(ChemicalDateRemoved, '%m/%d/%Y')::date as chemical_date_removed,
    cast(ChemicalCount as integer) as chemical_count
from {{ source('raw_products', 'cscp_reports') }}
