# EATON CORPORATION plc: FP&A one-pager

Source: SEC EDGAR XBRL companyfacts. $ millions. Model: `ETN_FPA_model.xlsx`.

## Performance

- Revenue grew from $13,715mm (FY2010) to $27,448mm (FY2025), a 4.7% CAGR.
- FY2025: gross margin 37.6%, operating margin 19.0%, net margin 14.9%, ROE 21.6%, ROA 10.3%, liabilities / assets 52.8%, interest coverage 21.6x.
- Reported cash flows reconcile to reported cash within $1mm in every year shown; the projection's cash-flow ending cash equals balance-sheet cash every year.

## Revenue forecast backtest

Each forecast uses only SEC filings accepted by the day its origin quarter was first reported, and is scored against first-reported values; 0 of the quarters were revised after first report.

**1. Model selection** (origins 2016Q4-2023Q3, targets before the holdout), 4 quarters ahead:

| model | MAPE | forecasts |
|---|---|---|
| seasonal_naive (chosen) | 8.9% | 25 |
| lightgbm | 10.6% | 25 |
| regression | 10.6% | 25 |
| seasonal_drift | 11.0% | 25 |
| sarima | 11.2% | 25 |

**2. Holdout** (origins from 2023Q4, scored once):

| model | 1 quarter ahead | 4 quarters ahead |
|---|---|---|
| seasonal_naive (chosen) | 10.7% (n=11) | 11.9% (n=8) |

**3. Annual revenue budget** (set on the prior 10-K filing day, holdout years): FY2024 +7.3%, FY2025 +10.3% (actual vs budget).

## Valuation (DCF, base case)

- WACC 8.1% (CAPM cost of equity 9.8%), terminal growth 2.5%.
- Enterprise value $82,068mm, equity value $72,796mm, $187.67 per share; terminal value is 77% of EV.
- Scenarios (value per share): Bear $138.40 / Base $187.67 / Bull $227.65.

## Caveats

- The holdout is short (two budget years, a few quarters); treat its MAPE as indicative.
- Budgets are assumption-based (no internal budget is public): revenue from the forecast model, costs at prior-year ratios.
- WACC inputs (risk-free rate, equity risk premium, beta) are stated assumptions; base-case growth follows the forecast model. Not investment advice.
