# Corporate Revenue Forecasting & FP&A Model

Forecasts a company's quarterly revenue from its SEC filings, measures how wrong each method would have been using only the filings available at each forecast date, tests the chosen model once on a holdout and against annual revenue budgets, and builds an Excel FP&A model on top: a linked 3-statement projection, DCF with a WACC build-up, Bull / Base / Bear scenarios and a budget-vs-actual variance analysis.

| | |
|---|---|
| **Data** | SEC EDGAR XBRL company facts (10-K / 10-Q), parsed into quarterly revenue and annual statements |
| **Forecasting** | seasonal naive, seasonal naive with drift, multiple linear regression, SARIMA, LightGBM; point-in-time walk-forward from SEC filing dates, model chosen on a selection window, one-shot holdout; MAE / RMSE / MAPE |
| **Excel model** | 3-statement model in which ending cash from the cash-flow statement equals balance-sheet cash every year, reported cash-flow reconciliation, DCF + WACC (CAPM) + sensitivity grid, scenarios, budget vs actual; 591 live formulas, 0 errors after recalculation |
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

**Point-in-time backtest with a one-shot holdout** (`fpa/vintage.py`, `fpa/backtest.py`).
- *Only what was known at the time.* Every XBRL fact carries the date its filing was accepted. A forecast from quarter q is made on the day q was first reported, from the company facts as they stood that day; later 10-Ks, restatements and re-tagged concepts are invisible to it. Forecasts are scored against first-reported values.
- *Choose, then test once.* All five models are compared on a selection window (origins 2016Q4-2023Q3, targets before the holdout). The one with the lowest 4-quarter-ahead MAPE is chosen. Only the chosen model and the seasonal-naive baseline are then run on the holdout (origins from 2023Q4), once.
- *Annual budget test.* On each 10-K filing day the next four quarterly forecasts are summed into a revenue budget and compared with the fiscal year's revenue as first reported.

## Results: Eaton (ETN)

**Data vintages.** All 59 quarters were checked against every filing: none of Eaton's quarterly revenue figures was revised after first report, so the point-in-time series equals the latest one here. The protocol still matters for which data each origin could see (e.g. Q4 only exists once the 10-K is filed).

**Model selection** (25 forecasts per model, 4 quarters ahead; bias = mean of (forecast - actual) / actual):

| model | MAE ($mm) | RMSE ($mm) | MAPE | bias |
|---|---|---|---|---|
| **seasonal naive** (chosen) | **442** | **587** | **8.9%** | -1.6% |
| LightGBM | 535 | 676 | 10.6% | -5.6% |
| regression (log revenue ~ trend + quarter dummies, last 5 years) | 545 | 671 | 10.6% | -2.7% |
| seasonal naive with drift | 537 | 715 | 11.0% | -1.3% |
| SARIMA(1,1,0)(0,1,1)4 | 557 | 873 | 11.2% | -3.3% |

One quarter ahead SARIMA is best (6.1% MAPE vs 8.2% for naive); the choice is made at the four-quarter horizon because that is the budget horizon.

**Holdout, scored once** (origins 2023Q4-2026Q2): seasonal naive, 10.7% MAPE one quarter ahead (n=11) and 11.9% four quarters ahead (n=8). Annual revenue budgets set on the 10-K filing day came in 7.3% (FY2024) and 10.3% (FY2025) below actual revenue.

**Every holdout forecast was too low** (bias equals -MAPE at every horizon), and the 80% prediction interval built from selection-window errors covered only 64% of actuals one quarter ahead and 50% four quarters ahead, with every miss above the interval. The selection years were a flat period with a 2020 collapse; the holdout is a growth period that a no-growth forecast cannot follow. For planning, the practical reading is that the model's numbers are a floor in a growth phase and its intervals understate upside risk; a regime check (recent growth vs the selection period) should come before reusing a model chosen on the earlier years.

**What this changed.** An earlier version of this project reported 5.5% vs 10.6% (drift model vs naive). That came from choosing the model on the same 16 quarters it was scored on, a period of strong growth that favours trend-following models. Choosing on earlier years, which include the 2020 collapse, picks the naive model instead, and the honest out-of-sample error is about 11-12% in a period when Eaton's revenue grew 7-22% a year. The earlier operating-income figure (7.2% vs 15.4%) was a contribution-margin estimate on three years of revenue error, not a measured operating-income budget, and has been removed.

**Financials and valuation.** FY2025: revenue $27.4bn, gross margin 37.6%, operating margin 19.0%, ROE 21.6%. Reported cash flows reconcile to reported cash within $1mm in each of FY2021-25. Base case DCF $187.67 per share (Bear $138 / Bull $228) at WACC 8.1%; because the chosen model is seasonal naive, base-case growth is +16.5% in 2026 (three reported quarters + one forecast) and flat in 2027 before fading to 4%. This is an illustration of the model, not a price target.

**XBRL lessons from a real filer.** Eaton tags its FY2011, 2013 and 2014 revenue as `Revenues = 0` and reports the real total under `SalesRevenueNet`. Taking the latest filing naively produced negative Q4 revenue. Eaton also never tags total `Liabilities`, files receivables as `ReceivablesNetCurrent`, and its interest-expense tag changes over the years. `fpa/sec.py` ignores non-positive revenue, fills line items from concepts in priority order and derives total liabilities; each case has a test.

## The Excel model

`outputs/ETN/ETN_FPA_model.xlsx` (demo: `outputs/DEMO/`): blue = inputs, black = formulas, green = links, yellow = key assumptions.

| Sheet | Contents |
|---|---|
| Cover | data source, colour legend, key outputs, integrity checks (balance sheet balances; scenario sheet ties to the DCF) |
| Historical | 5 years of income statement, balance sheet and cash-flow items from the filings; margins, ROE, ROA, debt ratio, debt/equity, interest coverage, tax rate; cash reconciliation (beginning cash + operating + investing + financing + FX = reported ending cash) |
| Assumptions | scenario selector; growth, gross margin and opex rows per scenario; operating ratios; WACC build-up (CAPM) |
| Model | income statement, balance sheet, cash flow for 5 projected years; balance-sheet cash = liabilities + equity - non-cash assets, ending cash computed separately from the cash-flow statement, and a check row proves they agree every year |
| DCF | unlevered FCF, discount factors, Gordon-growth terminal value, EV → equity → per share; 5x5 WACC x growth sensitivity |
| Scenarios | each scenario recomputed with its own drivers; value per share and revenue CAGR side by side; chart |
| Budget vs Actual | assumption-based budget for the latest year vs actual by line, variance, % and favourable / unfavourable; revenue budget accuracy by year, labelled selection or holdout |
| Forecast | 12 quarters of actuals, forecast quarters with an 80% band from the model's own backtest errors; selection table (all models) and holdout table (chosen model only) |

Three independent routes to value per share (DCF sheet, sensitivity-grid centre, scenario rebuild) must agree. `tests/test_model.py` checks that, the cash tie-out every projected year and the reported cash reconciliation; `tests/test_vintage.py` checks that a filing made after the as-of date never reaches a forecast.

CFA Level I mapping: Financial Statement Analysis (Historical, ratios) · Corporate Issuers (WACC, capital structure) · Equity Investments (DCF) · Quantitative Methods (regression, time series, forecast evaluation).

## Run

```bash
pip install -r requirements.txt            # LibreOffice optional (recalculation for report/tests)
python -m fpa.demo && python -m fpa.run --ticker DEMO                      # offline demo
SEC_USER_AGENT="Your Name your@email" python -m fpa.sec --ticker ETN       # real filer: Eaton
python -m fpa.run --ticker ETN
pytest
```

Outputs land in `outputs/<TICKER>/`: the workbook, `one_page_report.md`, `backtest_summary.json`, selection / holdout forecasts and metrics, `budgets.csv`, `forecast.csv` and `powerbi/` tables ([dashboard spec](powerbi/README.md)).

## Limitations

- The holdout is short (two budget years, eight 4-quarter-ahead forecasts).
- The budget is assumption-based: companies do not publish internal budgets.
- WACC inputs (risk-free rate, equity risk premium, beta) are stated assumptions to update, not market data.
- Debt and "other" balance-sheet items are held flat in the projection; cash balances the sheet.
- Real filers tag some line items differently (e.g. no `CostOfGoodsAndServicesSold`); missing items come through as 0 and should be checked on the Historical sheet.
- Not investment advice.
