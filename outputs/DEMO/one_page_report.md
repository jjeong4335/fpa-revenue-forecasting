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

| model | MAE ($mm) | RMSE ($mm) | MAPE | bias | forecasts |
|---|---|---|---|---|---|
| seasonal_drift (chosen) | 116 | 160 | 6.3% | -1.0% | 25 |
| regression | 128 | 176 | 6.5% | -1.1% | 25 |
| sarima | 124 | 163 | 6.6% | -1.4% | 25 |
| seasonal_naive | 145 | 163 | 7.5% | -4.4% | 25 |
| lightgbm | 160 | 214 | 8.2% | -3.2% | 25 |

**2. Holdout** (origins from 2023Q4, scored once):

| model | horizon | MAE ($mm) | MAPE | bias | forecasts |
|---|---|---|---|---|---|
| seasonal_drift (chosen) | 1q | 54 | 2.2% | +1.6% | 8 |
| seasonal_drift (chosen) | 4q | 88 | 3.5% | +3.5% | 5 |
| seasonal_naive (baseline) | 1q | 129 | 5.3% | -5.3% | 8 |
| seasonal_naive (baseline) | 4q | 120 | 4.7% | -4.7% | 5 |

80% prediction interval (from selection-window errors) on the holdout: coverage 1q 100%, 2q 100%, 3q 100%, 4q 100%; misses: 0 actuals above the interval, 0 below (of 26 forecasts).

**3. Annual revenue budget** (set on the prior 10-K filing day, holdout years): FY2024 -4.3%, FY2025 -1.0% (actual vs budget).

## Valuation (DCF, base case)

- WACC 8.4% (CAPM cost of equity 9.8%), terminal growth 2.5%.
- Enterprise value $21,085mm, equity value $18,146mm, $47.32 per share; terminal value is 76% of EV.
- Scenarios (value per share): Bear $32.69 / Base $47.32 / Bull $59.14.

## Caveats

- The holdout is short (two budget years, a few quarters); treat its MAPE as indicative.
- Budgets are assumption-based (no internal budget is public): revenue from the forecast model, costs at prior-year ratios.
- WACC inputs (risk-free rate, equity risk premium, beta) are stated assumptions; base-case growth follows the forecast model. Not investment advice.
