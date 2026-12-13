"""Quarterly revenue forecasting with walk-forward validation, and what the
forecast error would have meant for the annual budget.

Models (all fitted on log revenue except the naive one):
  seasonal_naive   next year's quarter = same quarter last year (the baseline to beat)
  seasonal_drift   same quarter last year x (1 + trailing 4-quarter YoY growth)
  regression       OLS: log revenue ~ time trend + quarter dummies, on the last 5 years
  sarima           SARIMA(1,1,0)(0,1,1)4
  lightgbm         gradient-boosted trees on lags 1-4, YoY growth and quarter, forecast recursively

Walk-forward: at every quarter-end origin in the test window, each model is refitted
on data up to the origin only and forecasts the next 1-4 quarters. Nothing after the
origin is ever seen. Metrics: MAE, RMSE, MAPE per model and horizon.

Budget impact: an annual revenue budget is set at each fiscal year end = the sum of the
4 quarterly forecasts made at that origin. Its error is translated into operating
income through the contribution margin, the part of a revenue miss that falls through
to profit when costs are partly committed.
"""
import warnings

import numpy as np
import pandas as pd

MODELS = ["seasonal_naive", "seasonal_drift", "regression", "sarima", "lightgbm"]


def seasonal_naive(y: pd.Series, h: int) -> np.ndarray:
    return np.array([y.iloc[-4 + (k % 4)] for k in range(h)])


def seasonal_drift(y: pd.Series, h: int) -> np.ndarray:
    g = y.iloc[-4:].sum() / y.iloc[-8:-4].sum()
    return np.array([y.iloc[-4 + (k % 4)] * g ** (1 + k // 4) for k in range(h)])


def regression(y: pd.Series, h: int, window: int = 20) -> np.ndarray:
    y = y.iloc[-window:]
    n = len(y)
    q = y.index.quarter
    def X(t, qq):
        return np.column_stack([np.ones(len(t)), t] + [(qq == k).astype(float) for k in (2, 3, 4)])
    beta, *_ = np.linalg.lstsq(X(np.arange(n), q), np.log(y.to_numpy()), rcond=None)
    fut = pd.date_range(y.index[-1] + pd.offsets.QuarterEnd(1), periods=h, freq="QE")
    return np.exp(X(np.arange(n, n + h), fut.quarter) @ beta)


def sarima(y: pd.Series, h: int) -> np.ndarray:
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = SARIMAX(np.log(y.to_numpy()), order=(1, 1, 0), seasonal_order=(0, 1, 1, 4)).fit(disp=False)
    return np.exp(m.forecast(h))


def _features(vals: list[float], quarter: int) -> list[float]:
    return [np.log(vals[-1]), np.log(vals[-2]), np.log(vals[-3]), np.log(vals[-4]),
            np.log(vals[-4] / vals[-8]), quarter]


def lightgbm(y: pd.Series, h: int) -> np.ndarray:
    import lightgbm as lgb

    v = y.to_list()
    q = list(y.index.quarter)
    X, t = [], []
    for i in range(8, len(v)):
        X.append(_features(v[:i], q[i]))
        t.append(np.log(v[i] / v[i - 4]))              # target: YoY log growth (scale-free)
    m = lgb.LGBMRegressor(n_estimators=200, learning_rate=0.05, num_leaves=4, min_child_samples=3,
                          verbose=-1, random_state=0).fit(np.array(X), np.array(t))
    out, hist = [], list(v)
    nq = (q[-1] % 4) + 1
    for _ in range(h):
        g = m.predict(np.array([_features(hist, nq)]))[0]
        nxt = hist[-4] * np.exp(g)
        out.append(nxt)
        hist.append(nxt)
        nq = nq % 4 + 1
    return np.array(out)


FUNCS = {"seasonal_naive": seasonal_naive, "seasonal_drift": seasonal_drift, "regression": regression,
         "sarima": sarima, "lightgbm": lightgbm}


def series(quarterly: pd.DataFrame) -> pd.Series:
    s = quarterly.set_index(pd.to_datetime(quarterly["period_end"]))["value"].astype(float) / 1e6   # $mm
    s.index = s.index.to_period("Q").to_timestamp("Q")
    return s.sort_index()


def walk_forward(y: pd.Series, test_quarters: int = 16, horizon: int = 4, models=MODELS) -> pd.DataFrame:
    rows = []
    for i in range(len(y) - test_quarters, len(y)):
        train = y.iloc[:i]
        for name in models:
            f = FUNCS[name](train, horizon)
            for k in range(horizon):
                if i + k < len(y):
                    rows.append({"origin": train.index[-1], "target": y.index[i + k], "h": k + 1, "model": name,
                                 "forecast": f[k], "actual": y.iloc[i + k]})
    df = pd.DataFrame(rows)
    df["error"] = df["forecast"] - df["actual"]
    df["ape"] = df["error"].abs() / df["actual"]
    return df


def metrics(bt: pd.DataFrame) -> pd.DataFrame:
    g = bt.groupby(["model", "h"])
    m = pd.DataFrame({"MAE": g["error"].apply(lambda e: e.abs().mean()),
                      "RMSE": g["error"].apply(lambda e: np.sqrt((e ** 2).mean())),
                      "MAPE": g["ape"].mean(), "n": g.size()}).reset_index()
    return m.sort_values(["h", "MAPE"])


def budget_impact(bt: pd.DataFrame, annual: pd.DataFrame) -> pd.DataFrame:
    """Annual budget = sum of the 4 forecasts made at the prior fiscal year end."""
    a = annual.set_index("fy")
    rows = []
    for (model, origin), g in bt[bt["origin"].dt.quarter == 4].groupby(["model", "origin"]):
        if len(g) < 4:
            continue
        fy = origin.year + 1
        if fy not in a.index or (fy - 1) not in a.index:
            continue
        prev = a.loc[fy - 1]
        # contribution margin: gross margin less the variable share of opex (assumed 30% variable)
        cm = (prev["revenue"] - prev["cogs"] - 0.3 * prev["opex"]) / prev["revenue"]
        budget, actual = g["forecast"].sum(), g["actual"].sum()
        op_inc = (prev["revenue"] - prev["cogs"] - prev["opex"]) / 1e6
        rows.append({"model": model, "fy": fy, "budget_revenue": budget, "actual_revenue": actual,
                     "variance": actual - budget, "variance_pct": (actual - budget) / budget,
                     "contribution_margin": cm, "op_income_impact": (actual - budget) * cm,
                     "op_income_impact_pct_of_prior_op_income": (actual - budget) * cm / op_inc})
    return pd.DataFrame(rows)


def final_forecast(y: pd.Series, model: str, bt: pd.DataFrame, h: int = 8) -> pd.DataFrame:
    """Point forecast plus an 80% band from the model's own walk-forward errors at each horizon."""
    f = FUNCS[model](y, h)
    idx = pd.date_range(y.index[-1] + pd.offsets.QuarterEnd(1), periods=h, freq="QE")
    out = pd.DataFrame({"period_end": idx, "forecast": f})
    e = bt[bt["model"] == model]
    lo, hi = [], []
    for k in range(1, h + 1):
        r = (e[e["h"] == min(k, e["h"].max())]["forecast"] / e[e["h"] == min(k, e["h"].max())]["actual"] - 1)
        lo.append(np.quantile(r, 0.1))
        hi.append(np.quantile(r, 0.9))
    out["low_80"] = out["forecast"] / (1 + np.array(hi))
    out["high_80"] = out["forecast"] / (1 + np.array(lo))
    return out
