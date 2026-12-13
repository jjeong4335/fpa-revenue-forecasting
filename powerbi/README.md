# Power BI executive dashboard

`python -m fpa.run --ticker <T>` writes a star schema to `outputs/<T>/powerbi/`:

| table | grain | key columns |
|---|---|---|
| `fact_revenue_quarterly` | quarter x scenario (Actual / Forecast) | date_key, revenue, low_80, high_80 |
| `fact_financials_annual` | fiscal year x line item | fiscal_year, line_item, value_mm |
| `fact_budget_variance` | fiscal year x model | phase (selection / holdout), budget, actual (first reported), variance, variance_pct |
| `fact_forecast_accuracy` | phase x model x horizon | mae, rmse, mape (holdout: chosen model and baseline only) |
| `dim_date` | quarter | date_key, year, quarter, label |

Relationship: `dim_date[date_key]` 1 -> * `fact_revenue_quarterly[date_key]`.

## Pages

1. **Overview**: cards for latest FY revenue, operating margin, ROE, DCF value per share; revenue actual + forecast line with the 80% band (low_80 / high_80 as an error band).
2. **Budget vs actual**: clustered bars budget vs actual by fiscal year, coloured by phase (selection years chose the model; holdout years test it); variance % with conditional colour.
3. **Forecast accuracy**: selection-window MAPE for every model, then the holdout MAPE of the chosen model next to the baseline.
4. **Financial statements**: matrix of `fact_financials_annual` (line_item rows x fiscal_year columns), slicer on line item.

Measures (DAX):

```DAX
Revenue Actual   = CALCULATE(SUM(fact_revenue_quarterly[revenue]), fact_revenue_quarterly[scenario] = "Actual")
Revenue Forecast = CALCULATE(SUM(fact_revenue_quarterly[revenue]), fact_revenue_quarterly[scenario] = "Forecast")
Budget Variance % = DIVIDE(SUM(fact_budget_variance[variance]), SUM(fact_budget_variance[budget]))
Holdout Abs Budget Miss = AVERAGEX(FILTER(fact_budget_variance, fact_budget_variance[phase] = "holdout"), ABS(fact_budget_variance[variance_pct]))
```

The `.pbix` itself is not in the repository: Power BI Desktop runs on Windows only and was not available where this was built.
