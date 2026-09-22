-- EU CosIng ingredient records, latest snapshot, one row per substance_id.
-- The CosIng search index holds some exact duplicate documents; n_index_copies records
-- how many were collapsed.
with src as ({{ latest_snapshot(source('raw_chemicals', 'cosing_ingredient')) }}),
ranked as (
    select
        *,
        count(*) over (partition by substanceId) as n_index_copies,
        row_number() over (partition by substanceId order by reference) as rn
    from src
)
select
    cast(substanceId as integer) as substance_id,
    itemType as item_type,
    inciName as inci_name,
    inciUsaName as inci_usa_name,
    innName as inn_name,
    phEurName as ph_eur_name,
    chemicalName as chemical_name,
    chemicalDescription as chemical_description,
    casNo as casrn_raw,
    {{ cas_tokens('casNo') }} as casrn_list,
    ecNo as ec_number_raw,
    list_filter(string_split(coalesce(functionName, ''), ' | '), x -> x <> '') as functions,
    status,
    annexNo as annex_number,
    refNo as annex_reference,
    maximumConcentration as maximum_concentration,
    wordingOfConditions as wording_of_conditions,
    otherRestrictions as other_restrictions,
    sccsOpinion as sccs_opinion,
    identifiedIngredient as identified_ingredient,
    url,
    n_index_copies,
    snapshot_date
from ranked
where rn = 1
