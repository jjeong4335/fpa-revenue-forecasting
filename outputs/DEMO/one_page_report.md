# Demo Grid Equipment Co. (fictional): FP&A one-pager

> **DEMO** - fictional company, synthetic data.

Source: synthetic (fpa/demo.py) - not a real company. $ millions. Model: `DEMO_FPA_model.xlsx`.

## Performance

- Revenue grew from $5,949mm (FY2014) to $10,070mm (FY2025), a 4.9% CAGR.
- FY2025: gross margin 31.9%, operating margin 15.3%, net margin 10.7%, ROE 9.2%, ROA 3.5%, liabilities / assets 61.0%, interest coverage 6.3x.
- Reported cash flows reconcile to reported cash within $0mm in every year shown; the projection's cash-flow ending cash equals balance-sheet cash every year.

## Revenue forecast backtest

Demo data has no filing dates, so latest values are used.

**1. Model selection** (origins 2016Q4-2023Q3, targets before the holdout), 4 quarters ahead:

| model | MAPE | forecasts |
|---|---|---|
| seasonal_drift (chosen) | 6.3% | 25 |
| regression | 6.5% | 25 |
| sarima | 6.6% | 25 |
| seasonal_naive | 7.5% | 25 |
| lightgbm | 8.2% | 25 |

**2. Holdout** (origins from 2023Q4, scored once):

| model | 1 quarter ahead | 4 quarters ahead |
|---|---|---|
| seasonal_drift (chosen) | 2.2% (n=8) | 3.5% (n=5) |
| seasonal_naive (baseline) | 5.3% (n=8) | 4.7% (n=5) |

**3. Annual revenue budget** (set on the prior 10-K filing day, holdout years): FY2024 -4.3%, FY2025 -1.0% (actual vs budget).

## Valuation (DCF, base case)

- WACC 8.4% (CAPM cost of equity 9.8%), terminal growth 2.5%.
- Enterprise value $21,085mm, equity value $18,146mm, $47.32 per share; terminal value is 76% of EV.
- Scenarios (value per share): Bear $32.69 / Base $47.32 / Bull $59.14.

## Caveats

- The holdout is short (two budget years, a few quarters); treat its MAPE as indicative.
- Budgets are assumption-based (no internal budget is public): revenue from the forecast model, costs at prior-year ratios.
- WACC inputs (risk-free rate, equity risk premium, beta) are stated assumptions; base-case growth follows the forecast model. Not investment advice.
