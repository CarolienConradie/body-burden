{# Keep only rows from the most recent snapshot_date partition of a Hive-partitioned source.
   Written with a window + qualify: filtering the partition column through a scalar
   subquery triggers a DuckDB 1.5 internal error ("access index N within vector of size N"). #}
{% macro latest_snapshot(relation) -%}
  select * from {{ relation }}
  qualify snapshot_date = max(snapshot_date) over ()
{%- endmacro %}
