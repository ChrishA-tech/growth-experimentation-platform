# Growth Experimentation Platform

> **Live data, observational design.** Every observation is a real half-hourly
> UK carbon intensity reading from the UK Carbon Intensity API (National Grid
> ESO, no key required). The series is split into equal pre and post periods
> and the experimentation toolkit is applied to that split. This is **not a
> randomised experiment**, so period differences are descriptive associations
> and **no causal claim is made**. There is no synthetic user data anywhere in
> this project.

End-to-end analytics stack on live data: **live API ingestion -> Pub/Sub-style
streaming -> dbt warehouse (DuckDB dev, BigQuery dialect prod) -> threshold
funnel marts -> an experimentation engine** (power/MDE, two-proportion test,
bootstrap CI, CUPED, sequential confidence sequence) and a Streamlit app.

## Live results (retrieved 2026-12-28, window 2026-11-02 to 2026-12-28 UTC)

Source: `https://api.carbonintensity.org.uk/intensity/{from}/{to}` - 2,526
settled half hours observed of 2,688 expected (162 missing in the source
itself, recorded in `outputs/provenance.json`, never imputed). Full numbers
with provenance in `outputs/results.json`.

| Area | Result |
|---|---|
| **Low-carbon share** (actual <= 100 gCO2/kWh) | pre **10.27%** (n=1,344) -> post **35.79%** (n=1,182), difference **+25.52 pp**, bootstrap 95% CI **22.27 to 28.64 pp** |
| **Baseline beside it** | forecast low-carbon share pre **11.90%** -> post **33.33%**, so most of the shift was already in the day-ahead forecast |
| **Design sensitivity** | minimum detectable effect **4.79 pp** at 80% power for this sample size |
| **Mean intensity** | pre **173.95** -> post **140.07 gCO2/kWh**, naive difference **-33.88** |
| **CUPED** (covariate: day-ahead forecast intensity) | adjusted difference **-4.09 gCO2/kWh**, **93.9%** variance reduction - the forecast explains most of the period shift |
| **Sequential monitoring** | always-valid confidence sequence first excluded zero at post observation **820** (day index 45) |
| **Forecast error analysis** | MAE **10.16 gCO2/kWh**, bias **-0.50 gCO2/kWh** |
| **Threshold funnel** | forecast low **21.93%** - actual low **22.21%** - very low (<= 50) **4.83%** of all half hours |
| **Warehouse** | dbt build **9/9 pass** (2 models + 7 data tests) on DuckDB |

Error analysis that matters: half hours are autocorrelated, so the iid
p-value and bootstrap CI are optimistic and are reported as descriptive, not
confirmatory. The CUPED result is the honest headline - once the
pre-determined forecast is accounted for, the residual period difference is
small. That is exactly the discipline CUPED is meant to enforce, shown here
on real observations instead of generated users.

## Pipeline

```
src/live_data.py         # UK Carbon Intensity API fetch, validation, loud errors
src/generate_events.py   # legacy CI entry point, now runs the live fetch
src/streaming.py         # Pub/Sub-style topic -> subscription -> JSONL landing
dbt/                     # stg_events -> funnel_by_variant (period funnel, legacy filename)
src/funnel.py            # threshold funnel by period -> reports/funnel.json
src/experiment.py        # power/MDE, two-proportion, bootstrap, CUPED, sequential
src/app.py               # Streamlit readout
outputs/results.json     # live results with source and retrieval time
outputs/provenance.json  # source URL, window, missing half hours
```

## Run it

```bash
pip install -r requirements.txt
python src/generate_events.py && python src/funnel.py && python src/experiment.py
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
(dialect, prod target) - **Pub/Sub-style streaming** - power analysis - CUPED -
sequential testing - bootstrap inference - Streamlit - GitHub Actions CI.
