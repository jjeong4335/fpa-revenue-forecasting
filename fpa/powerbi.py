"""Star-schema CSVs for a Power BI executive dashboard (see powerbi/README.md).

  fact_revenue_quarterly   date_key, scenario ('Actual' | 'Forecast'), revenue, low_80, high_80
  fact_financials_annual   fiscal_year, line_item, value_mm
  fact_budget_variance     fiscal_year, model, budget, actual, variance, variance_pct, op_income_impact
  fact_forecast_accuracy   model, horizon, mae, rmse, mape
  dim_date                 date_key, year, quarter, label
"""
from pathlib import Path

import pandas as pd

LINES = ["revenue", "cogs", "opex", "da", "interest", "pretax", "tax", "net_income", "cash", "receivables",
         "inventory", "ppe", "total_assets", "payables", "debt", "total_liabilities", "equity", "cfo", "capex",
         "dividends"]


def export(annual: pd.DataFrame, y: pd.Series, fc: pd.DataFrame, budget: pd.DataFrame, metrics: pd.DataFrame,
           out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    act = pd.DataFrame({"date_key": y.index, "scenario": "Actual", "revenue": y.values})
    f = fc.rename(columns={"period_end": "date_key", "forecast": "revenue"}).assign(scenario="Forecast")
    rev = pd.concat([act, f], ignore_index=True)
    rev.to_csv(out / "fact_revenue_quarterly.csv", index=False)
    dates = pd.to_datetime(rev["date_key"]).drop_duplicates().sort_values()
    pd.DataFrame({"date_key": dates, "year": dates.dt.year, "quarter": dates.dt.quarter,
                  "label": dates.dt.year.astype(str) + "Q" + dates.dt.quarter.astype(str)}).to_csv(
        out / "dim_date.csv", index=False)
    long = annual.melt(id_vars=["fy"], value_vars=[c for c in LINES if c in annual], var_name="line_item",
                       value_name="value")
    long["value_mm"] = long["value"] / 1e6
    long.rename(columns={"fy": "fiscal_year"})[["fiscal_year", "line_item", "value_mm"]].to_csv(
        out / "fact_financials_annual.csv", index=False)
    budget.rename(columns={"fy": "fiscal_year", "budget_revenue": "budget", "actual_revenue": "actual"})[
        ["fiscal_year", "model", "budget", "actual", "variance", "variance_pct", "op_income_impact"]].to_csv(
        out / "fact_budget_variance.csv", index=False)
    metrics.rename(columns={"h": "horizon", "MAE": "mae", "RMSE": "rmse", "MAPE": "mape"})[
        ["model", "horizon", "mae", "rmse", "mape"]].to_csv(out / "fact_forecast_accuracy.csv", index=False)
    return out
