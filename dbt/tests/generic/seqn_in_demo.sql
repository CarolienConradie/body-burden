{# Every lab/questionnaire record must belong to a participant in the same cycle's DEMO file. #}
{% test seqn_in_demo(model) %}
select m.cycle, m.SEQN
from {{ model }} m
anti join {{ ref('stg_nhanes__demo') }} d using (cycle, SEQN)
{% endtest %}
