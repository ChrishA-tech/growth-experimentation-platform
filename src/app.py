"""Streamlit app: live carbon intensity pre/post readout.

Reads reports/experiment.json and reports/funnel.json written by the live
pipeline. Observational comparison only - no causal claim.
Run: streamlit run src/app.py
"""
import json
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent


def load(name: str) -> dict:
    with open(ROOT / "reports" / name, encoding="utf-8") as f:
        return json.load(f)


st.set_page_config(page_title="Live Carbon Intensity Analysis", layout="wide")
st.title("Growth Experimentation Platform - live observational readout")
st.caption("Real UK carbon intensity half hours, pre/post split. Not a randomised "
           "experiment, so differences are descriptive, not causal.")

exp = load("experiment.json")["results"]
fun = load("funnel.json")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Low-carbon share difference", f"{exp['difference_pp']:+.2f} pp",
          help=f"95% CI over days {exp['day_bootstrap_ci_pp']} pp")
c2.metric("Difference the forecast did not show", f"{exp['intensity_diff_forecast_adjusted_gco2_kwh']} gCO2/kWh")
c3.metric("Mean intensity, pre", f"{exp['mean_actual_pre_gco2_kwh']} gCO2/kWh")
c4.metric("Mean intensity, post", f"{exp['mean_actual_post_gco2_kwh']} gCO2/kWh")

st.subheader("Threshold funnel by period")
st.dataframe({p: d["rates"] for p, d in fun["by_period"].items()})

st.subheader("Weekly live observations")
st.dataframe(fun["weekly"])
