{# CAS Registry Numbers carry a check digit: sum of each digit (right to left, excluding the
   check digit) times its position, mod 10. Returns null for text that isn't CAS-shaped. #}
{% macro cas_is_valid(col) -%}
  case
    when not regexp_full_match(coalesce({{ col }}, ''), '\d{2,7}-\d{2}-\d') then null
    else (
      list_sum(list_transform(
        range(1, length(replace({{ col }}, '-', ''))),
        i -> i * cast(substr(reverse(replace({{ col }}, '-', '')), i + 1, 1) as integer)
      )) % 10
    ) = cast(right({{ col }}, 1) as integer)
  end
{%- endmacro %}

{# Every CAS-shaped token in a free-text field (CosIng packs several into one string). #}
{% macro cas_tokens(col) -%}
  regexp_extract_all(coalesce({{ col }}, ''), '\d{2,7}-\d{2}-\d')
{%- endmacro %}
