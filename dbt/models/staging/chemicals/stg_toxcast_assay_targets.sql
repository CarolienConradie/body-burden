-- Gene or protein targets per assay endpoint. An endpoint can map to several targets.
select
    cast(aeid as integer) as aeid,
    "assay_component_endpoint_name.x" as assay_component_endpoint_name,
    target_id,
    target_type,
    official_symbol as gene_symbol,
    official_full_name as target_name,
    try_cast(ncbi_taxon_id as integer) as ncbi_taxon_id,
    version as invitrodb_version
from {{ source('raw_toxcast', 'target_mappings') }}
