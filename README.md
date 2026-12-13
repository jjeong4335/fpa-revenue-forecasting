# Corporate Revenue Forecasting & FP&A Model

Forecasts a company's quarterly revenue from its SEC filings, measures how wrong each method would have been with walk-forward validation, translates that error into budget and operating-income terms, and builds an Excel FP&A model on top: a linked 3-statement projection, DCF with a WACC build-up, Bull / Base / Bear scenarios and a budget-vs-actual variance analysis.

| | |
|---|---|
| **Data** | SEC EDGAR XBRL company facts (10-K / 10-Q), parsed into quarterly revenue and annual statements |
| **Forecasting** | seasonal naive (baseline), seasonal naive with drift, multiple linear regression, SARIMA, LightGBM; walk-forward over the last 16 quarters; MAE / RMSE / MAPE |
| **Excel model** | 3-statement model that balances every year, DCF + WACC (CAPM) + sensitivity grid, scenarios, budget vs actual; 555 live formulas, 0 errors after recalculation |
| **Stack** | Python, pandas, statsmodels, LightGBM, openpyxl, Excel, Power BI (data model + measures) |

> **Status.** The pipeline, model and tests run end to end on a **fictional demo company** (`fpa/demo.py`), because the build environment could not reach `data.sec.gov`. The numbers below are from that demo and are labelled as such. Running it on a real filer is two commands (see *Run*); the results section should then be regenerated from `outputs/<TICKER>/one_page_report.md`.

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

## Results (DEMO company: synthetic data)

Walk-forward MAPE, last 16 quarters:

| model | next quarter | 4 quarters ahead |
|---|---|---|
| **seasonal naive with drift** (used) | **1.9%** | **3.1%** |
| SARIMA(1,1,0)(0,1,1)4 | 2.1% | 3.3% |
| seasonal naive (baseline) | 7.5% | 7.0% |
| regression (trend + quarter) | 6.2% | 8.0% |
| LightGBM | 5.5% | 8.6% |

- **Budget impact:** budgets built with the chosen model missed actual revenue by 2.0% on average (FY2022-25), against 8.1% for the naive baseline. In operating income, that is a 3.9% miss against 14.4%.
- **The simple models won.** LightGBM had about 40 training points and no exogenous drivers, and finished last at the budget horizon. With this little history, structure (seasonality + trend) beats flexibility.
- **Valuation (base):** WACC 8.4%, terminal growth 2.5%, EV $21.1bn, $47.32 per share (Bear $32.69 / Bull $59.14); terminal value 76% of EV.

## The Excel model

`outputs/DEMO/DEMO_FPA_model.xlsx`: blue = inputs, black = formulas, green = links, yellow = key assumptions.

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
