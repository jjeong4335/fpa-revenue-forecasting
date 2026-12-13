import numpy as np
import pandas as pd

from fpa import backtest as B
from fpa import demo
from fpa import forecast as F


def test_regression_recovers_a_clean_seasonal_trend():
    idx = pd.date_range("2015-03-31", periods=40, freq="QE")
    y = pd.Series(1000 * 1.01 ** np.arange(40) * np.tile([0.9, 1.0, 1.0, 1.1], 10), index=idx)
    f = F.regression(y.iloc[:36], 4)
    assert np.allclose(f, y.iloc[36:].to_numpy(), rtol=1e-6)


def test_selection_never_sees_the_holdout_and_holdout_scores_only_two_models():
    q, a = demo.make()
    y = F.series(q)
    r = B.run(B.from_series(y, a), "2018-12-31", "2023-12-31")
    sel, hold = r["selection_forecasts"], r["holdout_forecasts"]
    assert (sel["target"] <= pd.Timestamp("2023-12-31")).all()
    assert (sel["origin"] < pd.Timestamp("2023-12-31")).all()
    assert (hold["origin"] >= pd.Timestamp("2023-12-31")).all()
    assert set(hold["model"]) <= {r["chosen"], "seasonal_naive"}
    h4 = r["selection_metrics"].query("h == 4").sort_values("MAPE")
    assert r["chosen"] == h4.iloc[0]["model"]
    # seasonal naive forecasts the value four quarters earlier
    sn = hold[hold["model"] == "seasonal_naive"]
    for row in sn.itertuples():
        assert row.forecast == y[row.target - pd.offsets.QuarterEnd(4)]


def test_budget_years_split_by_phase():
    q, a = demo.make()
    r = B.run(B.from_series(F.series(q), a), "2018-12-31", "2023-12-31")
    b = r["budgets"]
    assert set(b.loc[b["fy"] >= 2024, "phase"]) == {"holdout"} and set(b.loc[b["fy"] <= 2023, "phase"]) == {"selection"}
    assert np.allclose(b["variance"], b["actual_revenue_first_reported"] - b["budget_revenue"])


def test_interval_uses_selection_errors_and_counts_coverage():
    import pandas as pd
    sel = pd.DataFrame({"model": "m", "h": 1, "forecast": [90.0, 100, 110, 95, 105],
                        "actual_first_reported": 100.0})
    hold = pd.DataFrame({"model": "m", "h": 1, "forecast": [100.0, 100.0], "actual_first_reported": [100.0, 150.0]})
    iv = B.interval_check(sel, hold, "m")
    assert iv.loc[0, "coverage"] == 0.5 and iv.loc[0, "actual_above_interval"] == 1


def test_bias_sign():
    q, a = demo.make()
    r = B.run(B.from_series(F.series(q), a), "2018-12-31", "2023-12-31")
    m = r["holdout_metrics"]
    fc = r["holdout_forecasts"]
    x = fc[(fc["model"] == m.iloc[0]["model"]) & (fc["h"] == m.iloc[0]["h"])]
    assert np.isclose(m.iloc[0]["bias"], (x["error"] / x["actual_first_reported"]).mean())
