# Corporate Revenue Forecasting & FP&A Model

Forecasts a company's quarterly revenue from its SEC filings, measures how wrong each method would have been with walk-forward validation, translates that error into budget and operating-income terms, and builds an Excel FP&A model on top: a linked 3-statement projection, DCF with a WACC build-up, Bull / Base / Bear scenarios and a budget-vs-actual variance analysis.

| | |
|---|---|
| **Data** | SEC EDGAR XBRL company facts (10-K / 10-Q), parsed into quarterly revenue and annual statements |
| **Forecasting** | seasonal naive (baseline), seasonal naive with drift, multiple linear regression, SARIMA, LightGBM; walk-forward over the last 16 quarters; MAE / RMSE / MAPE |
| **Excel model** | 3-statement model that balances every year, DCF + WACC (CAPM) + sensitivity grid, scenarios, budget vs actual; 554 live formulas, 0 errors after recalculation |
| **Stack** | Python, pandas, statsmodels, LightGBM, openpyxl, Excel, Power BI (data model + measures) |

Applied to **Eaton Corporation plc (ETN)**, an electrical power equipment maker, using its 10-K and 10-Q filings for FY2010-FY2025 and Q1-Q3 2026. A fictional demo company (`fpa/demo.py`) runs the same pipeline offline for CI.

## Pipeline

```
SEC companyfacts JSON ──fpa.sec──> quarterly_revenue.csv, annual_statements.csv
                                    │
            fpa.forecast: 5 models, walk-forward (refit at every origin, h = 1..4)
                                    │  metrics, budget impact, 8-quarter forecast + 80% band
            fpa.excel_model: Cover · Historical (+ ratios) · Assumptions · Model (3 statements)
                             · DCF · Scenarios · Budget vs Actual · Forecast
                                    │
            fpa.recalc (LibreOffice) -> fpa.report (one page) · fpa.powerbi (star schema CSVs)
```

**Getting quarterly revenue right from XBRL.** 10-Qs file Q1-Q3 as 3-month periods, but Q4 is never filed alone: it is the 10-K annual total minus the three quarters. The same period also reappears in later filings (restatements) and under different tags when a company changes from `SalesRevenueNet` to `RevenueFromContractWithCustomer...` (ASC 606, 2018). `fpa/sec.py` keeps the latest filing per period, merges tags, derives Q4 and flags it; `tests/test_sec.py` covers each case.

**Walk-forward, not one split.** At each of the last 16 quarter-ends every model is refitted on data up to that point and forecasts the next four quarters, so each model is judged on 16 one-quarter-ahead and 13 four-quarters-ahead forecasts it made without seeing the answer.

**From forecast error to the budget.** An annual revenue budget is set at each fiscal year end as the sum of that origin's four quarterly forecasts. The miss against actual revenue is converted to operating income through the contribution margin (gross margin less the 30% of operating expenses treated as variable), because a revenue shortfall hits profit harder than its own size when costs are committed.

## Results: Eaton (ETN)

Walk-forward MAPE, last 16 quarters:

| model | next quarter | 4 quarters ahead |
|---|---|---|
| **seasonal naive with drift** (used) | 4.0% | **5.5%** |
| SARIMA(1,1,0)(0,1,1)4 | **2.6%** | 7.4% |
| LightGBM | 5.8% | 8.0% |
| seasonal naive (baseline) | 10.7% | 10.6% |
| regression (trend + quarter) | 7.7% | 11.8% |

- **Budget impact:** budgets built with the chosen model missed actual revenue by 4.2% on average (FY2023-25), against 9.8% for the naive baseline. In operating income, the miss falls from 15.4% to 7.2%.
- **Model choice depends on the horizon.** SARIMA is best one quarter ahead; the drift model is best over the four quarters a budget covers, so that is the one used.
- **FY2025:** revenue $27.4bn, gross margin 37.6%, operating margin 19.0%, ROE 21.6%, ROA 10.3%, interest coverage 21.6x.
- **Valuation (base):** WACC 8.1%, terminal growth 2.5%, $280 per share (Bear $211 / Bull $336). The base case carries 2026's +22% growth (from three reported quarters) into 2027 at +20% before fading. If 2026 includes acquisitions, that overstates 2027, so treat the DCF as a demonstration of the model rather than a price target; the growth rows on the Assumptions sheet are the lever.

**XBRL lessons from a real filer.** Eaton tags its FY2011, 2013 and 2014 revenue as `Revenues = 0` and reports the real total under `SalesRevenueNet`. Taking the latest filing naively produced negative Q4 revenue. Eaton also never tags total `Liabilities`, files receivables as `ReceivablesNetCurrent`, and its interest-expense tag changes over the years. `fpa/sec.py` ignores non-positive revenue, fills line items from concepts in priority order and derives total liabilities; each case has a test.

## The Excel model

`outputs/ETN/ETN_FPA_model.xlsx` (demo: `outputs/DEMO/`): blue = inputs, black = formulas, green = links, yellow = key assumptions.

| Sheet | Contents |
|---|---|
| Cover | data source, colour legend, key outputs, integrity checks (balance sheet balances; scenario sheet ties to the DCF) |
| Historical | 5 years of income statement, balance sheet and cash-flow items from the filings; gross / operating / net margin, ROE, ROA, debt ratio, debt/equity, interest coverage, tax rate |
| Assumptions | scenario selector; growth, gross margin and opex rows per scenario; operating ratios; WACC build-up (CAPM) |
| Model | income statement, balance sheet, cash flow for 5 projected years; cash is the balancing item and a check row proves assets = liabilities + equity |
| DCF | unlevered FCF, discount factors, Gordon-growth terminal value, EV → equity → per share; 5x5 WACC x growth sensitivity |
| Scenarios | each scenario recomputed with its own drivers; value per share and revenue CAGR side by side; chart |
| Budget vs Actual | assumption-based budget for the latest year vs actual by line, variance, % and favourable / unfavourable; budget accuracy by year |
| Forecast | 12 quarters of actuals, 8 forecast quarters with an 80% band from the model's own walk-forward errors; accuracy table; chart |

Three independent routes to value per share (DCF sheet, sensitivity-grid centre, scenario rebuild) must agree; `tests/test_model.py` checks that, the balance check every year, and cash flow → balance sheet tie-out.

CFA Level I mapping: Financial Statement Analysis (Historical, ratios) · Corporate Issuers (WACC, capital structure) · Equity Investments (DCF) · Quantitative Methods (regression, time series, forecast evaluation).

## Run

```bash
pip install -r requirements.txt            # LibreOffice optional (recalculation for report/tests)
python -m fpa.demo && python -m fpa.run --ticker DEMO                      # offline demo
SEC_USER_AGENT="Your Name your@email" python -m fpa.sec --ticker ETN       # real filer: Eaton
python -m fpa.run --ticker ETN
pytest
```

Outputs land in `outputs/<TICKER>/`: the workbook, `one_page_report.md`, backtest / metrics / forecast CSVs and `powerbi/` tables ([dashboard spec](powerbi/README.md)).

## Limitations

- The budget is assumption-based: companies do not publish internal budgets.
- WACC inputs (risk-free rate, equity risk premium, beta) are stated assumptions to update, not market data.
- Debt and "other" balance-sheet items are held flat in the projection; cash balances the sheet.
- Real filers tag some line items differently (e.g. no `CostOfGoodsAndServicesSold`); missing items come through as 0 and should be checked on the Historical sheet.
- Not investment advice.
