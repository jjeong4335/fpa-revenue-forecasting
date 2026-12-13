# EATON CORPORATION plc: FP&A one-pager

Source: SEC EDGAR XBRL companyfacts. $ millions. Model: `ETN_FPA_model.xlsx`.

## Performance

- Revenue grew from $13,715mm (FY2010) to $27,448mm (FY2025), a 4.7% CAGR.
- FY2025: gross margin 37.6%, operating margin 19.0%, net margin 14.9%, ROE 21.6%, ROA 10.3%, liabilities / assets 52.8%, interest coverage 21.6x.

## Forecast accuracy (walk-forward, last 16 quarters)

| model | MAPE, next quarter | MAPE, 4 quarters ahead |
|---|---|---|
| seasonal_drift (used) | 4.0% | 5.5% |
| sarima | 2.6% | 7.4% |
| lightgbm | 5.8% | 8.0% |
| seasonal_naive | 10.7% | 10.6% |
| regression | 7.7% | 11.8% |

## What forecast error means for the budget

- Budgets set with `seasonal_drift` missed actual revenue by 4.2% on average over FY2023-FY2025; the seasonal naive baseline missed by 9.8%.
- Through the contribution margin, that is an operating-income miss of 7.2% of the prior year's operating income on average (naive: 15.4%).
- FY2025 budget vs actual: revenue variance +2.9%, operating income variance +4.9%.

## Valuation (DCF, base case)

- WACC 8.1% (CAPM cost of equity 9.8%), terminal growth 2.5%.
- Enterprise value $118,042mm, equity value $108,770mm, **$280.41 per share**; terminal value is 81% of EV.
- Scenarios (value per share): Bear $210.75 / Base $280.41 / Bull $336.14; 5-year revenue CAGR 9.8% / 13.8% / 16.8%.

## Caveats

- Budget figures are assumption-based (no internal budget is public): revenue from the forecast model, costs at prior-year ratios.
- WACC inputs (risk-free rate, equity risk premium, beta) are stated assumptions on the Assumptions sheet.
- Not investment advice.
