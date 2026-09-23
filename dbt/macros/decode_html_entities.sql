{#
  Open Beauty Facts product names arrive with HTML entities still in them (55 `&quot;`, 8 `&amp;`,
  a handful of the rest), because contributors' exports escaped them. Decoding here means every
  consumer - marts, explorer, reports - shows the name a person would read off the label.
  `&amp;` is decoded last, so `&amp;quot;` cannot turn into a quote mark.
#}
{% macro decode_html_entities(column) -%}
  replace(replace(replace(replace(replace(
    {{ column }},
    '&quot;', '"'),
    '&#39;', ''''),
    '&lt;', '<'),
    '&gt;', '>'),
    '&amp;', '&')
{%- endmacro %}
