-- Threshold funnel by observational period (pre/post). Filename kept from the
-- earlier variant funnel so existing references do not break; the grouping is
-- now the live pre/post period, not an experiment arm.
with ev as (select * from {{ ref('stg_events') }})
select
    period,
    count(*)                                                  as half_hours,
    sum(forecast_low)                                         as forecast_low,
    sum(low_carbon)                                           as actual_low,
    sum(very_low_carbon)                                      as actual_very_low,
    round(sum(forecast_low) * 1.0 / count(*), 4)              as forecast_low_rate,
    round(sum(low_carbon) * 1.0 / count(*), 4)                as actual_low_rate,
    round(sum(very_low_carbon) * 1.0 / nullif(sum(low_carbon), 0), 4) as very_low_rate_of_low,
    round(avg(actual_gco2_kwh), 2)                            as mean_actual_gco2_kwh,
    round(avg(forecast_gco2_kwh), 2)                          as mean_forecast_gco2_kwh
from ev
group by period
order by period
