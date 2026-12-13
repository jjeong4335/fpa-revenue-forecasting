"""A fictional company in exactly the shape fpa.sec produces, for running the whole
project without network access. Every number it creates is synthetic and every
output built from it is labelled DEMO.

Demo Grid Equipment Co. (fictional): an electrical-equipment maker with ~5% trend
growth, a Q4-heavy seasonal pattern, a 2020 pandemic dip and a 2022-23 grid-capex boom.

    python -m fpa.demo
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SEASON = {1: 0.93, 2: 1.00, 3: 1.00, 4: 1.07}


def make(first_year: int = 2014, last_year: int = 2025, seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    rows, level = [], 1450.0                     # $mm per quarter
    for y in range(first_year, last_year + 1):
        g = {2020: -0.07, 2021: 0.09, 2022: 0.11, 2023: 0.10}.get(y, 0.045)
        for q in range(1, 5):
            level *= (1 + g) ** 0.25
            shock = -0.12 if (y, q) == (2020, 2) else (-0.05 if (y, q) == (2020, 3) else 0.0)
            v = level * SEASON[q] * (1 + shock) * (1 + rng.normal(0, 0.012))
            rows.append({"period_end": pd.Timestamp(y, 3 * q, 1) + pd.offsets.MonthEnd(0),
                         "value": round(v * 1e6, -5), "derived": q == 4})
    qtr = pd.DataFrame(rows)

    years, prev = [], None
    for y in range(first_year, last_year + 1):
        rev = qtr[qtr["period_end"].dt.year == y]["value"].sum()
        gm = 0.31 + 0.01 * (y >= 2022) + rng.normal(0, 0.004)
        cogs = rev * (1 - gm)
        opex = rev * (0.165 + rng.normal(0, 0.003))
        da = rev * 0.032
        ebit = rev - cogs - opex
        debt = 7.0e9 + rng.normal(0, 1e8)
        interest = debt * 0.035
        pretax = ebit - interest
        tax = pretax * 0.17
        ni = pretax - tax
        recv, inv, pay = rev * 0.17, rev * 0.13, rev * 0.12
        ppe = rev * 0.15
        other_assets = 1.9e10 + (y - first_year) * 3e8
        capex = da + (ppe - prev["ppe"] if prev else rev * 0.005)
        div = 0.45 * ni
        other_liab = 0.9e10 + (y - first_year) * 1.5e8
        if prev is None:
            cash = 1.0e9
            cfi = cff = float("nan")
        else:
            d_nwc = (recv + inv - pay) - (prev["receivables"] + prev["inventory"] - prev["payables"])
            cfi = -capex - (other_assets - prev["other_assets"])
            cff = -div + (debt - prev["debt"]) + (other_liab - prev["other_liab"]) + 1.5e8
            cash = prev["cash"] + (ni + da - d_nwc) + cfi + cff
        ta = cash + recv + inv + ppe + other_assets
        tl = pay + debt + other_liab
        cur = {"fy_end": pd.Timestamp(y, 12, 31), "revenue": rev, "cogs": cogs, "opex": opex, "rnd": np.nan,
               "da": da, "interest": interest, "pretax": pretax, "tax": tax, "net_income": ni,
               "cfo": ni + da - ((recv + inv - pay) - ((prev["receivables"] + prev["inventory"] - prev["payables"])
                                                      if prev else (recv + inv - pay))),
               "capex": capex, "cfi": cfi, "cff": cff, "fx_cash": 0.0, "cash_cf_basis": cash,
               "dividends": div, "cash": cash, "receivables": recv, "inventory": inv, "ppe": ppe,
               "total_assets": ta, "payables": pay, "debt": debt, "total_liabilities": tl, "equity": ta - tl,
               "shares": 4.0e8 - (y - first_year) * 1.5e6, "fy": y, "other_liab": other_liab,
               "other_assets": other_assets}
        years.append(cur)
        prev = cur
    ann = pd.DataFrame(years).drop(columns=["other_liab", "other_assets"])
    return qtr, ann


def main():
    q, a = make()
    out = ROOT / "data" / "DEMO"
    out.mkdir(parents=True, exist_ok=True)
    q.to_csv(out / "quarterly_revenue.csv", index=False)
    a.to_csv(out / "annual_statements.csv", index=False)
    (out / "meta.json").write_text(json.dumps({
        "company": "Demo Grid Equipment Co. (fictional)", "ticker": "DEMO", "cik": None,
        "source": "synthetic (fpa/demo.py) - not a real company", "synthetic": True}, indent=1))
    print(f"DEMO: {len(q)} quarters, {len(a)} years -> {out}")


if __name__ == "__main__":
    main()
