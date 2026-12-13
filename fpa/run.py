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


def base_growth(y: pd.Series, fc: pd.DataFrame, last_fy_rev_mm: float, fade_to: float = 0.04) -> list[float]:
    y1 = fc["forecast"].iloc[:4].sum() / last_fy_rev_mm - 1
    y2 = fc["forecast"].iloc[4:8].sum() / fc["forecast"].iloc[:4].sum() - 1
    return [y1, y2] + [y2 + (fade_to - y2) * k / 3 for k in (1, 2, 3)]


def run(ticker: str, recalc: bool = True) -> dict:
    d = ROOT / "data" / ticker
    meta = json.loads((d / "meta.json").read_text())
    q = pd.read_csv(d / "quarterly_revenue.csv")
    a = pd.read_csv(d / "annual_statements.csv")
    y = F.series(q)
    bt = F.walk_forward(y)
    m = F.metrics(bt)
    best = m[m["h"] == 4].sort_values("MAPE").iloc[0]["model"]
    fc = F.final_forecast(y, best, bt)
    bud = F.budget_impact(bt, a)
    growth = base_growth(y, fc, float(a.sort_values("fy")["revenue"].iloc[-1]) / 1e6)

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
