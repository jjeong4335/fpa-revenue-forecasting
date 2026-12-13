import numpy as np
import pandas as pd

from fpa import demo
from fpa import forecast as F


def test_walk_forward_never_uses_the_future():
    q, a = demo.make()
    y = F.series(q)
    bt = F.walk_forward(y, test_quarters=6, models=["seasonal_naive", "regression"])
    assert (bt["target"] > bt["origin"]).all()
    # seasonal naive forecast for target t is exactly the actual 4 quarters earlier
    sn = bt[(bt["model"] == "seasonal_naive")]
    for _, r in sn.iterrows():
        assert r["forecast"] == y[r["target"] - pd.offsets.QuarterEnd(4)]


def test_regression_recovers_a_clean_seasonal_trend():
    idx = pd.date_range("2015-03-31", periods=40, freq="QE")
    y = pd.Series(1000 * 1.01 ** np.arange(40) * np.tile([0.9, 1.0, 1.0, 1.1], 10), index=idx)
    f = F.regression(y.iloc[:36], 4)
    assert np.allclose(f, y.iloc[36:].to_numpy(), rtol=1e-6)


def test_budget_impact_signs():
    q, a = demo.make()
    y = F.series(q)
    bt = F.walk_forward(y, test_quarters=12, models=["seasonal_naive"])
    b = F.budget_impact(bt, a)
    assert len(b) >= 2
    assert np.allclose(b["variance"], b["actual_revenue"] - b["budget_revenue"])
    assert (np.sign(b["op_income_impact"]) == np.sign(b["variance"])).all()
