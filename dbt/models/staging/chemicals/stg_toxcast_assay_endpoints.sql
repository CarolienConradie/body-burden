-- One row per ToxCast assay component endpoint (aeid), invitrodb v4.3.
select
    cast(aeid as integer) as aeid,
    assay_component_endpoint_name,
    assay_name,
    assay_source_name,
    organism,
    tissue,
    cell_short_name,
    try_cast(timepoint_hr as double) as timepoint_hr,
    assay_function_type,
    signal_direction,
    intended_target_type,
    intended_target_family,
    intended_target_family_sub,
    biological_process_target,
    detection_technology,
    cast(burst_assay as integer) = 1 as is_burst_assay,
    cast(cell_viability_assay as integer) = 1 as is_cell_viability_assay,
    data_usability,
    cast(export_ready as integer) = 1 as is_export_ready,
    version as invitrodb_version
from {{ source('raw_toxcast', 'annotations_combined') }}
