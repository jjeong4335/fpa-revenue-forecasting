"""Point-in-time ("as first known") data from SEC company facts.

Every XBRL fact carries the date its filing was accepted (`filed`). A backtest that
forecasts from quarter q must only use facts filed on or before the day q itself
was first reported; otherwise later filings can leak in -- restated values, a
later 10-K's Q4, a re-tagged concept.

    facts_as_of(facts, d)      the company facts as they stood on date d
    vintages(facts)            one row per quarter: first-release date and value,
                               latest value, and whether it was ever revised
    annual_first_release(...)  fiscal-year revenue as first reported in a 10-K
"""
import copy

import pandas as pd

from fpa import sec


def facts_as_of(facts: dict, as_of) -> dict:
    """A copy of `facts` containing only entries filed on or before `as_of`."""
    as_of = str(pd.Timestamp(as_of).date())
    out = copy.copy(facts)
    out["facts"] = {}
    for taxonomy, concepts in facts.get("facts", {}).items():
        out["facts"][taxonomy] = {}
        for name, body in concepts.items():
            units = {u: [e for e in rows if e.get("filed", "9999") <= as_of] for u, rows in body["units"].items()}
            out["facts"][taxonomy][name] = {**body, "units": units}
    return out


def _filing_dates(facts: dict) -> list[str]:
    dates = set()
    for c in sec.REVENUE:
        for e in facts.get("facts", {}).get("us-gaap", {}).get(c, {}).get("units", {}).get("USD", []):
            if e.get("form") in ("10-Q", "10-K", "10-Q/A", "10-K/A"):
                dates.add(e["filed"])
    return sorted(dates)


def vintages(facts: dict) -> pd.DataFrame:
    """period_end, first_known (filing date), first_value, latest_value, revised."""
    latest = sec.quarterly(facts).set_index("period_end")["value"]
    first: dict = {}
    for d in _filing_dates(facts):
        q = sec.quarterly(facts_as_of(facts, d)).set_index("period_end")["value"]
        for end, v in q.items():
            if end not in first:
                first[end] = (pd.Timestamp(d), v)
    rows = [{"period_end": end, "first_known": first[end][0], "first_value": first[end][1],
             "latest_value": latest.get(end)} for end in sorted(first)]
    out = pd.DataFrame(rows)
    out["revised"] = out["first_value"] != out["latest_value"]
    return out


def series_as_of(facts: dict, as_of) -> pd.Series:
    """Quarterly revenue ($mm) as known on `as_of`, indexed by quarter end."""
    from fpa.forecast import series

    return series(sec.quarterly(facts_as_of(facts, as_of)))


def annual_first_release(facts: dict) -> pd.Series:
    """Fiscal-year revenue ($mm) from the first 10-K that reported it, indexed by fiscal year."""
    d = sec._durations(facts, sec.REVENUE, positive=True)
    d = d[d["days"].between(350, 380)].sort_values("filed")
    first = d.drop_duplicates("end", keep="first")
    return pd.Series(first["val"].to_numpy() / 1e6, index=pd.to_datetime(first["end"]).dt.year)
