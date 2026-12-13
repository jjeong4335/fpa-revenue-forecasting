"""End to end: data -> forecasts + walk-forward -> Excel model -> recalculated -> report.

    python -m fpa.demo && python -m fpa.run --ticker DEMO          # offline, synthetic
    SEC_USER_AGENT="Name email" python -m fpa.sec --ticker ETN && python -m fpa.run --ticker ETN
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from fpa import forecast as F

ROOT = Path(__file__).resolve().parents[1]


def base_growth(y: pd.Series, fc: pd.DataFrame, last_fy: int, last_fy_rev_mm: float,
                fade_to: float = 0.04) -> list[float]:
    """Growth for the two years after the last 10-K year, from actual quarters already
    reported in 10-Qs plus forecast quarters; years 3-5 fade to `fade_to`."""
    path = pd.concat([y, fc.set_index("period_end")["forecast"]])
    yr = path.groupby(path.index.year).agg(["sum", "count"])
    r1, r2 = yr.loc[last_fy + 1, "sum"], yr.loc[last_fy + 2, "sum"]
    assert yr.loc[last_fy + 1, "count"] == 4 and yr.loc[last_fy + 2, "count"] == 4
    g1, g2 = r1 / last_fy_rev_mm - 1, r2 / r1 - 1
    return [g1, g2] + [g2 + (fade_to - g2) * k / 3 for k in (1, 2, 3)]


def default_windows(last_fy: int) -> tuple[str, str]:
    """Holdout = forecasts made from the Q4 two fiscal years before the last 10-K onward
    (two full budget years plus the latest quarters); selection = the seven years before."""
    hold = pd.Timestamp(f"{last_fy - 2}-12-31")
    return str((hold - pd.DateOffset(years=7)).date()), str(hold.date())


def run(ticker: str, recalc: bool = True, selection_start: str | None = None,
        holdout_start: str | None = None) -> dict:
    from fpa import backtest as B

    d = ROOT / "data" / ticker
    meta = json.loads((d / "meta.json").read_text())
    q = pd.read_csv(d / "quarterly_revenue.csv")
    a = pd.read_csv(d / "annual_statements.csv")
    y = F.series(q)
    bad = y[~(y > 0)]
    if len(bad):
        raise SystemExit(f"non-positive quarterly revenue, check data/{ticker}/quarterly_revenue.csv: "
                         + ", ".join(f"{i.date()}={v:,.0f}" for i, v in bad.items()))
    a = a[a["revenue"] > 0]
    last_fy = int(a.sort_values("fy")["fy"].iloc[-1])
    sel0, hold0 = default_windows(last_fy)
    sel0, hold0 = selection_start or sel0, holdout_start or hold0

    raw = ROOT / "data" / "raw" / f"CIK{int(meta['cik']):010d}.json" if meta.get("cik") else None
    if raw is not None and raw.exists():
        facts = json.loads(raw.read_text())
        data = B.from_sec(facts)
        from fpa.vintage import vintages
        revised = int(vintages(facts)["revised"].sum())
    else:
        data, revised = B.from_series(y, a), None
    bt = B.run(data, sel0, hold0)
    best = bt["chosen"]

    errs = pd.concat([bt["selection_forecasts"], bt["holdout_forecasts"]])
    errs = errs.rename(columns={"actual_first_reported": "actual"})
    need = (last_fy + 2 - y.index[-1].year) * 4 + (4 - y.index[-1].quarter)
    fc = F.final_forecast(y, best, errs, h=max(8, need))
    growth = base_growth(y, fc, last_fy, float(a.sort_values("fy")["revenue"].iloc[-1]) / 1e6)

    out = ROOT / "outputs" / ticker
    out.mkdir(parents=True, exist_ok=True)
    for old in ("backtest.csv", "metrics.csv", "budget_impact.csv"):
        (out / old).unlink(missing_ok=True)
    bt["selection_forecasts"].to_csv(out / "selection_forecasts.csv", index=False)
    bt["selection_metrics"].to_csv(out / "selection_metrics.csv", index=False)
    bt["holdout_forecasts"].to_csv(out / "holdout_forecasts.csv", index=False)
    bt["holdout_metrics"].to_csv(out / "holdout_metrics.csv", index=False)
    bt["budgets"].to_csv(out / "budgets.csv", index=False)
    bt["intervals"].to_csv(out / "holdout_intervals.csv", index=False)
    fc.to_csv(out / "forecast.csv", index=False)
    summary = {"ticker": ticker, "point_in_time": bt["point_in_time"], "quarters_revised_after_first_report": revised,
               "selection_origins": [sel0, str((pd.Timestamp(hold0) - pd.offsets.QuarterEnd(1)).date())],
               "holdout_origins_from": hold0, "chosen_model": best,
               "selection_criterion": "lowest 4-quarter-ahead MAPE in the selection window",
               "holdout": {f"{r.model} h={r.h}": round(float(r.MAPE), 4) for r in bt["holdout_metrics"].itertuples()},
               "holdout_bias": {f"{r.model} h={r.h}": round(float(r.bias), 4) for r in bt["holdout_metrics"].itertuples()},
               "interval_80_coverage": {f"h={r.h}": round(r.coverage, 3) for r in bt["intervals"].itertuples()}}
    (out / "backtest_summary.json").write_text(json.dumps(summary, indent=2, default=str))

    from fpa.excel_model import build

    xlsx = build(meta["company"], meta["synthetic"], meta["source"], a, fc, y, bt, growth,
                 out / f"{ticker}_FPA_model.xlsx")
    result = {**summary, "base_growth": growth, "xlsx": str(xlsx)}
    if recalc:
        from fpa.recalc import recalc as rc

        result["recalc"] = rc(xlsx)
    from fpa.powerbi import export
    export(a, y, fc, bt, out / "powerbi")
    from fpa.report import write
    result["report"] = str(write(meta, a, bt, summary, xlsx, out / "one_page_report.md"))
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticker", default="DEMO")
    ap.add_argument("--no-recalc", action="store_true")
    ap.add_argument("--selection-start", help="first selection origin (quarter end), default: holdout - 7 years")
    ap.add_argument("--holdout-start", help="first holdout origin (quarter end), default: Q4 of last FY - 2")
    a = ap.parse_args()
    print(json.dumps(run(a.ticker, not a.no_recalc, a.selection_start, a.holdout_start), indent=2, default=str))


if __name__ == "__main__":
    main()
