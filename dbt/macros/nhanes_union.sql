{# One staging view per NHANES file stem, all cycles stacked, NHANES variable names kept for traceability. #}
{% macro nhanes_union(stem) -%}
  select cycle, * exclude (cycle)
  from {{ source('raw_nhanes', stem) }}
{%- endmacro %}
