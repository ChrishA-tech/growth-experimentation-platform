# Growth Experimentation Platform

**Question:** would these experiment methods give the right answer on real, messy time-series data?

Tested on live Great Britain grid data by assigning real days to two groups at random, 4,000 times, when nothing was changed. A sound 5% test should then raise a false alarm about 5% of the time.

| Method | False alarms (should be 5%) | Finds a real 15 gCO2/kWh change |
|---|---:|---:|
| half-hour t-test | 73.8% | 96.3% |
| day t-test | 5.0% | 51.5% |
| day test + CUPED | 5.3% | 78.3% |

- **Counting half hours as independent is badly wrong.** Readings within a day are alike, so the common shortcut "finds" an effect in 74% of tests where there is none.
- **Testing by day, the unit that was randomised, fixes it.**
- **CUPED keeps false alarms at 5% and finds more real changes**, from 52% to 78%. It adjusts for the day before, which is fixed before assignment, and removes 49% of the variance.

173 days, retrieved 2026-12-28. The 15 gCO2/kWh change is added by the test, so its size is known. Full output: [`outputs/placebo.json`](outputs/placebo.json).

## A before-and-after comparison, and why it proves little

The pipeline also compares two real 28-day periods, 2 to 29 November and 30 November to 27 December 2026. **This is not an experiment**, so it shows no cause.

| Measure | First period | Second period | Difference |
|---|---:|---:|---|
| Half hours at or below 100 gCO2/kWh | 10.3% | 35.8% | +25.5 points (95% CI over days 10.4 to 40.9) |
| Mean intensity, gCO2/kWh | 173.95 | 140.07 | -33.88 (95% CI over days -64.8 to -2.4) |
| After allowing for the stored forecast | | | -4.34 |

Source: `https://api.carbonintensity.org.uk/intensity/{from}/{to}`, 2,526 of 2,688 half hours. The 162 missing at source are recorded, never filled in. dbt build passes 9 of 9 on DuckDB; the SQL is written for BigQuery but has not been run there.

## Correction, 28 Dec 2026

An earlier version of this page made four claims that did not hold:

- It called the API's forecast "day-ahead". The API overwrites forecasts as they are revised, so it is the last revision.
- It called the before-and-after adjustment CUPED. CUPED needs a covariate that the groups share by design. The adjustment is still shown, without that name.
- Its interval (22 to 29 points) treated half hours as independent. Resampling days gives 10 to 41.
- It reported an "always-valid" sequential result, which assumed independent readings and a known baseline. That has been removed.

## Pipeline

```
src/live_data.py         # UK Carbon Intensity API fetch, validation, loud errors
src/generate_events.py   # legacy CI entry point, now runs the live fetch
src/streaming.py         # Pub/Sub-style topic -> subscription -> JSONL landing
dbt/                     # stg_events -> funnel_by_variant (period funnel, legacy filename)
src/funnel.py            # threshold funnel by period -> reports/funnel.json
src/experiment.py        # before-and-after comparison, intervals over days
src/placebo.py           # randomised false-alarm and power check, CUPED
src/app.py               # Streamlit readout
outputs/results.json     # live results with source and retrieval time
outputs/provenance.json  # source URL, window, missing half hours
```

## Run it

```bash
pip install -r requirements.txt
python src/generate_events.py && python src/funnel.py && python src/experiment.py && python src/placebo.py
python src/streaming.py
cd dbt && dbt build --profiles-dir .
pytest -q
streamlit run src/app.py
```

The live fetch fails loudly with `LiveDataError` on any HTTP, schema or
completeness failure (below 90% coverage of the window). There is no fallback
source and no synthetic substitute.

## Stack

Python (pandas, NumPy, SciPy) - **SQL / dbt** - DuckDB (dev) / BigQuery
(dialect, prod target) - Pub/Sub-style streaming - CUPED - randomised placebo
tests - power analysis - day-level bootstrap - Streamlit - GitHub Actions CI.
