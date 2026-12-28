-- Live UK carbon intensity half-hourly observations, typed.
-- Source parquet is written by src/generate_events.py (live API fetch).
-- DuckDB dev reads the parquet directly; on BigQuery prod this reads the
-- landed observations table with the same columns.
with src as (
    select * from read_parquet('../data/events.parquet')
)
select
    cast(obs_id as integer)            as obs_id,
    period,
    cast(slot_start as timestamp)      as slot_start,
    cast(forecast_gco2_kwh as double)  as forecast_gco2_kwh,
    cast(actual_gco2_kwh as double)    as actual_gco2_kwh,
    index_label,
    cast(forecast_low as integer)      as forecast_low,
    cast(low_carbon as integer)        as low_carbon,
    cast(very_low_carbon as integer)   as very_low_carbon
from src
