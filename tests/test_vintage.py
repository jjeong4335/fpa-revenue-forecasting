"""Point-in-time facts: nothing filed after the as-of date can leak into a forecast."""
import pandas as pd

from fpa import backtest as B
from fpa import vintage as V


def e(start, end, val, form, filed):
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed, "fy": 2020, "fp": "Q"}


def facts():
    """Q1 2020 first reported as 100, restated to 90 in a later filing; quarters through 2023."""
    rows = []
    for y in range(2018, 2024):
        for k, (s, t) in enumerate([("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30")]):
            filed = f"{y}-{['05', '08', '11'][k]}-05"
            rows.append(e(f"{y}-{s}", f"{y}-{t}", 100 + k, "10-Q", filed))
        rows.append(e(f"{y}-01-01", f"{y}-12-31", 410, "10-K", f"{y + 1}-02-20"))
    rows.append(e("2020-01-01", "2020-03-31", 90, "10-Q", "2021-05-05"))       # restatement a year later
    return {"facts": {"us-gaap": {"Revenues": {"units": {"USD": rows}}}}}


def test_as_of_hides_later_filings():
    f = facts()
    s = V.series_as_of(f, "2020-06-01")
    assert s.index[-1] == pd.Timestamp("2020-03-31") and s.iloc[-1] == 100 / 1e6
    assert V.series_as_of(f, "2021-06-01")[pd.Timestamp("2020-03-31")] == 90 / 1e6


def test_vintages_flag_the_revision_and_keep_first_value():
    v = V.vintages(facts()).set_index("period_end")
    row = v.loc[pd.Timestamp("2020-03-31")]
    assert row["first_value"] == 100 and row["latest_value"] == 90 and row["revised"]
    assert row["first_known"] == pd.Timestamp("2020-05-05")
    q4 = v.loc[pd.Timestamp("2019-12-31")]
    assert q4["first_known"] == pd.Timestamp("2020-02-20") and q4["first_value"] == 410 - 303


def test_backtest_history_stops_at_origin_and_scores_first_reported():
    d = B.from_sec(facts())
    q = pd.Timestamp("2020-12-31")
    h = d.history(q)
    assert h.index[-1] == q
    assert h[pd.Timestamp("2020-03-31")] == 100 / 1e6          # restatement not yet filed on 2021-02-20
    assert d.actual(pd.Timestamp("2020-03-31")) == 100 / 1e6   # scored against the first report
