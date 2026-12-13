# Demo Grid Equipment Co. (fictional): FP&A one-pager

> **DEMO** - fictional company, synthetic data. Re-run with a real filer (`python -m fpa.sec`).

Source: synthetic (fpa/demo.py) - not a real company. $ millions. Model: `DEMO_FPA_model.xlsx`.

## Performance

- Revenue grew from $5,949mm (FY2014) to $10,070mm (FY2025), a 4.9% CAGR.
- FY2025: gross margin 31.9%, operating margin 15.3%, net margin 10.7%, ROE 9.2%, ROA 3.5%, liabilities / assets 61.0%, interest coverage 6.3x.

## Forecast accuracy (walk-forward, last 16 quarters)

| model | MAPE, next quarter | MAPE, 4 quarters ahead |
|---|---|---|
| seasonal_drift (used) | 1.9% | 3.1% |
| sarima | 2.1% | 3.3% |
| seasonal_naive | 7.5% | 7.0% |
| regression | 6.2% | 8.0% |
| lightgbm | 5.5% | 8.6% |

## What forecast error means for the budget

- Budgets set with `seasonal_drift` missed actual revenue by 2.0% on average over FY2022-FY2025; the seasonal naive baseline missed by 8.1%.
- Through the contribution margin, that is an operating-income miss of 3.9% of the prior year's operating income on average (naive: 14.4%).
- FY2025 budget vs actual: revenue variance -1.0%, operating income variance +1.2%.

## Valuation (DCF, base case)

- WACC 8.4% (CAPM cost of equity 9.8%), terminal growth 2.5%.
- Enterprise value $21,085mm, equity value $18,146mm, **$47.32 per share**; terminal value is 76% of EV.
- Scenarios (value per share): Bear $32.69 / Base $47.32 / Bull $59.14; 5-year revenue CAGR 0.6% / 4.6% / 7.6%.

## Caveats

- Budget figures are assumption-based (no internal budget is public): revenue from the forecast model, costs at prior-year ratios.
- WACC inputs (risk-free rate, equity risk premium, beta) are stated assumptions on the Assumptions sheet.
- Not investment advice.
