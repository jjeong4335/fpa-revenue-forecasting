"""SEC EDGAR XBRL "company facts" -> tidy quarterly revenue and annual statements.

    SEC_USER_AGENT="Your Name your@email" python -m fpa.sec --ticker ETN

SEC asks every client to identify itself in the User-Agent header, so the fetch
refuses to run without SEC_USER_AGENT. Responses are cached in data/raw/.

Two details that matter for correct numbers:
  * 10-Q filings report Q1-Q3 as 3-month durations; Q4 is never filed on its own.
    It is derived as the fiscal-year total (10-K) minus the three filed quarters,
    and flagged derived=True.
  * The same period appears in many filings (each 10-Q repeats last year's quarter).
    For each (start, end) the most recently filed value is kept, so restatements win.
"""
import argparse
import json
import os
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
TICKERS = {"ETN": 1551182, "HUBB": 48898, "GEV": 1996810, "ABB": 1091587, "EMR": 32604}

REVENUE = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet",
           "RevenueFromContractWithCustomerIncludingAssessedTax"]
# line item -> candidate us-gaap concepts (first one with data wins)
DURATION = {
    "revenue": REVENUE,
    "cogs": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"],
    "opex": ["SellingGeneralAndAdministrativeExpense"],
    "rnd": ["ResearchAndDevelopmentExpense"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization"],
    "interest": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseOperating", "InterestPaid"],
    "pretax": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"],
    "tax": ["IncomeTaxExpenseBenefit"],
    "net_income": ["NetIncomeLoss"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
    "cfi": ["NetCashProvidedByUsedInInvestingActivities"],
    "cff": ["NetCashProvidedByUsedInFinancingActivities"],
    "fx_cash": ["EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
                "EffectOfExchangeRateOnCashAndCashEquivalents"],
    "dividends": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"],
}
INSTANT = {
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    # the cash-flow statement reconciles to this total (incl. restricted cash) from 2018 (ASU 2016-18)
    "cash_cf_basis": ["CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
                      "CashAndCashEquivalentsAtCarryingValue"],
    "receivables": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent"],
    "inventory": ["InventoryNet"],
    "ppe": ["PropertyPlantAndEquipmentNet"],
    "total_assets": ["Assets"],
    "payables": ["AccountsPayableCurrent"],
    "debt": ["LongTermDebt", "LongTermDebtNoncurrent"],
    "total_liabilities": ["Liabilities"],
    "equity": ["StockholdersEquity"],
    "shares": ["CommonStockSharesOutstanding"],
}


def fetch(cik: int, refresh: bool = False) -> dict:
    path = RAW / f"CIK{cik:010d}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text())
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise SystemExit("set SEC_USER_AGENT='Your Name your@email' (required by SEC)")
    import requests

    r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
                     headers={"User-Agent": ua}, timeout=60)
    r.raise_for_status()
    RAW.mkdir(parents=True, exist_ok=True)
    path.write_text(r.text)
    return r.json()


def _entries(facts: dict, concept: str, unit: str = "USD") -> pd.DataFrame:
    try:
        rows = facts["facts"]["us-gaap"][concept]["units"][unit]
    except KeyError:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df[df["form"].isin(["10-K", "10-Q", "10-K/A", "10-Q/A"])].copy()
    if df.empty:
        return df
    df["end"] = pd.to_datetime(df["end"])
    if "start" in df:
        df["start"] = pd.to_datetime(df["start"])
        df["days"] = (df["end"] - df["start"]).dt.days
    df = df.sort_values("filed").drop_duplicates(["start", "end"] if "start" in df else ["end"], keep="last")
    return df


def _durations(facts: dict, concepts: list[str], positive: bool = False) -> pd.DataFrame:
    frames = [_entries(facts, c) for c in concepts]
    frames = [f for f in frames if not f.empty and "start" in f]
    if positive:
        # some filers tag a placeholder 0 under one revenue concept and the real total under
        # another (Eaton: Revenues = 0, SalesRevenueNet = 22,046 for FY2013); a zero or
        # negative revenue is never the company total, so drop it before choosing
        frames = [f[f["val"] > 0] for f in frames]
    if not frames:
        return pd.DataFrame(columns=["start", "end", "val", "days"])
    # combine concepts (companies switch tags, e.g. Revenues -> RevenueFromContract... in 2018)
    df = pd.concat(frames).sort_values("filed").drop_duplicates(["start", "end"], keep="last")
    return df[["start", "end", "val", "days", "filed"]]


def quarterly(facts: dict, concepts: list[str] = REVENUE) -> pd.DataFrame:
    """One row per fiscal quarter: period_end, value, derived (True for Q4 = FY - Q1..Q3)."""
    d = _durations(facts, concepts, positive=True)
    q = d[d["days"].between(80, 100)][["start", "end", "val"]].assign(derived=False)
    fy = d[d["days"].between(350, 380)]
    extra = []
    for _, y in fy.iterrows():
        inside = q[(q["start"] >= y["start"] - pd.Timedelta(days=5)) & (q["end"] <= y["end"])]
        if len(inside) == 3 and not (q["end"] == y["end"]).any() and y["val"] > inside["val"].sum():
            extra.append({"start": inside["end"].max() + pd.Timedelta(days=1), "end": y["end"],
                          "val": y["val"] - inside["val"].sum(), "derived": True})
    out = pd.concat([q, pd.DataFrame(extra)], ignore_index=True) if extra else q
    out = out.sort_values("end").drop_duplicates("end", keep="last").reset_index(drop=True)
    return out.rename(columns={"end": "period_end", "val": "value"})[["period_end", "value", "derived"]]


def _instant(facts: dict, concept: str) -> pd.Series:
    e = _entries(facts, concept)
    return pd.Series(dtype=float) if e.empty else e.set_index("end")["val"]


def annual(facts: dict) -> pd.DataFrame:
    """Wide table: one row per fiscal year end, one column per line item (USD)."""
    fy = _durations(facts, REVENUE, positive=True)
    fy = fy[fy["days"].between(350, 380)]
    ends = sorted(fy["end"].unique())
    out = pd.DataFrame({"fy_end": ends})
    for item, concepts in DURATION.items():
        if item == "revenue":
            d = _durations(facts, concepts, positive=True)
            out[item] = out["fy_end"].map(d[d["days"].between(350, 380)].set_index("end")["val"])
            continue
        vals = pd.Series(dtype=float)
        for c in concepts:            # priority order: a later concept only fills years the earlier one lacks
            d = _durations(facts, [c])
            d = d[d["days"].between(350, 380)]
            if not d.empty:
                vals = vals.combine_first(d.set_index("end")["val"])
        out[item] = out["fy_end"].map(vals)
    for item, concepts in INSTANT.items():
        unit = "shares" if item == "shares" else "USD"
        vals = pd.Series(dtype=float)
        for c in concepts:
            e = _entries(facts, c, unit)
            if not e.empty:
                vals = vals.combine_first(e.set_index("end")["val"])
        out[item] = out["fy_end"].map(vals)
    # some filers (Eaton) never tag total Liabilities, only current + noncurrent
    cur, non = (out["fy_end"].map(_instant(facts, c)) for c in ("LiabilitiesCurrent", "LiabilitiesNoncurrent"))
    out["total_liabilities"] = out["total_liabilities"].fillna(cur + non)
    out["fy"] = pd.to_datetime(out["fy_end"]).dt.year
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticker", default="ETN", choices=sorted(TICKERS))
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    facts = fetch(TICKERS[a.ticker], a.refresh)
    name = facts.get("entityName", a.ticker)
    q = quarterly(facts)
    y = annual(facts)
    out = ROOT / "data" / a.ticker
    out.mkdir(parents=True, exist_ok=True)
    q.to_csv(out / "quarterly_revenue.csv", index=False)
    y.to_csv(out / "annual_statements.csv", index=False)
    (out / "meta.json").write_text(json.dumps({"company": name, "ticker": a.ticker, "cik": TICKERS[a.ticker],
                                                "source": "SEC EDGAR XBRL companyfacts",
                                                "fetched": date.today().isoformat(), "synthetic": False}, indent=1))
    print(f"{name}: {len(q)} quarters ({int(q['derived'].sum())} derived Q4), {len(y)} fiscal years -> {out}")


if __name__ == "__main__":
    main()
