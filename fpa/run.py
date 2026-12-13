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


def run(ticker: str, recalc: bool = True) -> dict:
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
    bt = F.walk_forward(y)
    m = F.metrics(bt)
    best = m[m["h"] == 4].sort_values("MAPE").iloc[0]["model"]
    last_fy = int(a.sort_values("fy")["fy"].iloc[-1])
    # forecast far enough to complete fiscal year last_fy + 2 (10-Qs may already cover part of last_fy + 1)
    need = (last_fy + 2 - y.index[-1].year) * 4 + (4 - y.index[-1].quarter)
    fc = F.final_forecast(y, best, bt, h=max(8, need))
    bud = F.budget_impact(bt, a)
    growth = base_growth(y, fc, last_fy, float(a.sort_values("fy")["revenue"].iloc[-1]) / 1e6)

    out = ROOT / "outputs" / ticker
    out.mkdir(parents=True, exist_ok=True)
    bt.to_csv(out / "backtest.csv", index=False)
    m.to_csv(out / "metrics.csv", index=False)
    bud.to_csv(out / "budget_impact.csv", index=False)
    fc.to_csv(out / "forecast.csv", index=False)

    from fpa.excel_model import build

    xlsx = build(meta["company"], meta["synthetic"], meta["source"], a, fc, y, m, bud, best, growth,
                 out / f"{ticker}_FPA_model.xlsx")
    result = {"ticker": ticker, "best_model": best, "base_growth": growth, "xlsx": str(xlsx)}
    if recalc:
        from fpa.recalc import recalc as rc

        result["recalc"] = rc(xlsx)
    from fpa.powerbi import export
    export(a, y, fc, bud, m, out / "powerbi")
    from fpa.report import write
    result["report"] = str(write(meta, a, m, bud, best, xlsx, out / "one_page_report.md"))
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticker", default="DEMO")
    ap.add_argument("--no-recalc", action="store_true")
    a = ap.parse_args()
    print(json.dumps(run(a.ticker, not a.no_recalc), indent=2, default=str))


if __name__ == "__main__":
    main()
