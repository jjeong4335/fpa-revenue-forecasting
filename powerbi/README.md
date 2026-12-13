# Power BI executive dashboard

`python -m fpa.run --ticker <T>` writes a star schema to `outputs/<T>/powerbi/`:

| table | grain | key columns |
|---|---|---|
| `fact_revenue_quarterly` | quarter x scenario (Actual / Forecast) | date_key, revenue, low_80, high_80 |
| `fact_financials_annual` | fiscal year x line item | fiscal_year, line_item, value_mm |
| `fact_budget_variance` | fiscal year x model | budget, actual, variance, variance_pct, op_income_impact |
| `fact_forecast_accuracy` | model x horizon | mae, rmse, mape |
| `dim_date` | quarter | date_key, year, quarter, label |

Relationship: `dim_date[date_key]` 1 -> * `fact_revenue_quarterly[date_key]`.

## Pages

1. **Overview**: cards for latest FY revenue, operating margin, ROE, DCF value per share; revenue actual + forecast line with the 80% band (low_80 / high_80 as an error band).
2. **Budget vs actual**: clustered bars budget vs actual by fiscal year; variance % with conditional colour (green favourable, red unfavourable); operating-income impact.
3. **Forecast accuracy**: MAPE by model and horizon (matrix + bar chart), highlighting the model used.
4. **Financial statements**: matrix of `fact_financials_annual` (line_item rows x fiscal_year columns), slicer on line item.

Measures (DAX):

```DAX
Revenue Actual   = CALCULATE(SUM(fact_revenue_quarterly[revenue]), fact_revenue_quarterly[scenario] = "Actual")
Revenue Forecast = CALCULATE(SUM(fact_revenue_quarterly[revenue]), fact_revenue_quarterly[scenario] = "Forecast")
Budget Variance % = DIVIDE(SUM(fact_budget_variance[variance]), SUM(fact_budget_variance[budget]))
Avg Abs Budget Miss = AVERAGEX(fact_budget_variance, ABS(fact_budget_variance[variance_pct]))
```

The `.pbix` itself is not in the repository: Power BI Desktop runs on Windows only and was not available where this was built.
