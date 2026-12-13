"""SEC companyfacts parsing: Q4 derivation, restatements, tag switches."""
import pandas as pd

from fpa import sec


def facts(entries_by_concept):
    return {"facts": {"us-gaap": {c: {"units": {"USD": e}} for c, e in entries_by_concept.items()}}}


def e(start, end, val, form="10-Q", filed="2024-01-01"):
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed, "fy": 2023, "fp": "Q"}


def test_q4_is_fiscal_year_minus_three_quarters():
    f = facts({"Revenues": [
        e("2023-01-01", "2023-03-31", 100), e("2023-04-01", "2023-06-30", 110), e("2023-07-01", "2023-09-30", 120),
        e("2023-01-01", "2023-06-30", 210),                       # 6-month YTD: ignored
        e("2023-01-01", "2023-12-31", 460, form="10-K")]})
    q = sec.quarterly(f)
    assert q["value"].tolist() == [100, 110, 120, 130]
    assert q["derived"].tolist() == [False, False, False, True]
    assert q["period_end"].iloc[-1] == pd.Timestamp("2023-12-31")


def test_latest_filing_wins_and_tags_are_combined():
    f = facts({
        "SalesRevenueNet": [e("2017-01-01", "2017-03-31", 90, filed="2017-05-01")],
        "Revenues": [e("2017-01-01", "2017-03-31", 95, filed="2018-05-01"),     # restated a year later
                     e("2018-01-01", "2018-03-31", 99, filed="2018-05-01")]})
    q = sec.quarterly(f)
    assert q["value"].tolist() == [95, 99]


def test_annual_reads_durations_and_instants():
    f = facts({"Revenues": [e("2023-01-01", "2023-12-31", 460, form="10-K")],
               "Assets": [{"end": "2023-12-31", "val": 1000, "form": "10-K", "filed": "2024-02-01"}]})
    a = sec.annual(f)
    assert a.loc[0, "revenue"] == 460 and a.loc[0, "total_assets"] == 1000 and a.loc[0, "fy"] == 2023


def test_zero_placeholder_under_another_tag_is_ignored():
    """Eaton FY2013: Revenues = 0 (filed later) and SalesRevenueNet = 22,046."""
    f = facts({
        "SalesRevenueNet": [e("2013-01-01", "2013-03-31", 5310), e("2013-04-01", "2013-06-30", 5602),
                            e("2013-07-01", "2013-09-30", 5607),
                            e("2013-01-01", "2013-12-31", 22046, form="10-K", filed="2014-02-26")],
        "Revenues": [e("2013-01-01", "2013-12-31", 0, form="10-K", filed="2016-02-24")]})
    q = sec.quarterly(f)
    assert q["value"].tolist() == [5310, 5602, 5607, 5527]
    assert sec.annual(f).loc[0, "revenue"] == 22046
