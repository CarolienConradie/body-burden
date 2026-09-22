{# Measured concentrations (URX*, LBX*, SS* result columns) must be > 0. Values below the
   LOD are already filled with LOD/sqrt(2) by NHANES, so 0 or negative means a load error.
   Only columns in `prefixes` are checked. #}
{% test nhanes_concentrations_positive(model, prefixes=['URX', 'LBX', 'SSN', 'SSB', 'SSM']) %}
{% set cols = adapter.get_columns_in_relation(model) %}
{% set checked = [] %}
{% for c in cols %}
  {% for p in prefixes %}
    {% if c.name.startswith(p) and c.name not in checked %}{% do checked.append(c.name) %}{% endif %}
  {% endfor %}
{% endfor %}
{% if checked | length == 0 %}
select 1 where false
{% else %}
{% for c in checked %}
select '{{ c }}' as variable, cycle, SEQN, "{{ c }}" as value
from {{ model }} where "{{ c }}" <= 0
{% if not loop.last %}union all{% endif %}
{% endfor %}
{% endif %}
{% endtest %}
