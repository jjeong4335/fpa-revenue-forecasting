"""Point-in-time walk-forward backtest with a selection window and a one-shot holdout.

Design
  * Each forecast origin is a fiscal quarter q. The forecast is made on the day q was
    first reported to the SEC, from the company facts as they stood that day
    (fpa.vintage.facts_as_of). Data filed later -- restatements, re-tagged concepts,
    the next 10-K -- is invisible to it.
  * Each forecast is scored against the target quarter's FIRST-REPORTED value, i.e.
    what a forecaster would have been compared against at the time.
  * Selection window: every model is run on origins [selection_start, holdout_start),
    restricted to forecasts whose target precedes the holdout. The model with the
    lowest 4-quarter-ahead MAPE there is chosen. Nothing from the holdout is used.
  * Holdout: origins >= holdout_start, scored once, for the chosen model and the
    seasonal-naive baseline only. These are the numbers to quote.

The annual budget test is a slice of the same forecasts: at each fiscal Q4 origin
(the 10-K filing day) the next four quarterly forecasts are summed into a revenue
budget and compared with the fiscal year's revenue as first reported in the 10-K.
"""
from dataclasses import dataclass
from typing import Callable

import numpy as np
import pandas as pd

from fpa.forecast import FUNCS, MODELS

BASELINE = "seasonal_naive"


@dataclass
class Data:
    """How the backtest sees the world at each origin."""
    history: Callable[[pd.Timestamp], pd.Series]    # series known when origin q was first reported, up to q
    actual: Callable[[pd.Timestamp], float]          # first-reported value of a quarter
    as_of: Callable[[pd.Timestamp], pd.Timestamp]    # date the origin was first reported
    quarters: pd.DatetimeIndex                       # all quarters with a first-reported value
    annual_actual: pd.Series                         # fiscal-year revenue as first reported ($mm)
    point_in_time: bool


def from_sec(facts: dict) -> Data:
    from fpa import vintage as V

    v = V.vintages(facts)
    v["q"] = pd.to_datetime(v["period_end"]).dt.to_period("Q").dt.to_timestamp("Q")
    v = v.set_index("q")
    cache: dict = {}

    def history(q):
        d = v.loc[q, "first_known"]
        if d not in cache:
            cache[d] = V.series_as_of(facts, d)
        return cache[d][cache[d].index <= q]

    return Data(history=history, actual=lambda t: float(v.loc[t, "first_value"]) / 1e6,
                as_of=lambda q: v.loc[q, "first_known"], quarters=v.index,
                annual_actual=V.annual_first_release(facts), point_in_time=True)


def from_series(y: pd.Series, annual: pd.DataFrame) -> Data:
    """Offline fallback (demo data has no filing dates): latest values, truncated at the origin."""
    return Data(history=lambda q: y[y.index <= q], actual=lambda t: float(y[t]), as_of=lambda q: q,
                quarters=y.index, annual_actual=annual.set_index("fy")["revenue"] / 1e6, point_in_time=False)


def _forecasts(data: Data, origins, models, horizon=4) -> pd.DataFrame:
    rows = []
    qs = list(data.quarters)
    for o in origins:
        hist = data.history(o)
        if len(hist) < 12 or hist.index[-1] != o:
            continue
        for name in models:
            f = FUNCS[name](hist, horizon)
            for k in range(horizon):
                i = qs.index(o) + k + 1
                if i < len(qs):
                    rows.append({"origin": o, "as_of": data.as_of(o), "target": qs[i], "h": k + 1, "model": name,
                                 "forecast": f[k], "actual_first_reported": data.actual(qs[i])})
    df = pd.DataFrame(rows)
    df["error"] = df["forecast"] - df["actual_first_reported"]
    df["ape"] = df["error"].abs() / df["actual_first_reported"]
    return df


def summarize(fc: pd.DataFrame) -> pd.DataFrame:
    g = fc.groupby(["model", "h"])
    return pd.DataFrame({"MAE": g["error"].apply(lambda e: e.abs().mean()),
                         "RMSE": g["error"].apply(lambda e: float(np.sqrt((e ** 2).mean()))),
                         "MAPE": g["ape"].mean(),
                         # mean signed % error: negative = forecasts too low on average
                         "bias": (fc["error"] / fc["actual_first_reported"]).groupby([fc["model"], fc["h"]]).mean(),
                         "n": g.size()}).reset_index()


def interval_check(sel: pd.DataFrame, hold: pd.DataFrame, model: str, level: float = 0.8) -> pd.DataFrame:
    """Build a `level` prediction interval per horizon from the model's SELECTION-window errors only,
    then count how often the holdout actuals fall inside it (empirical coverage)."""
    lo_q, hi_q = (1 - level) / 2, 1 - (1 - level) / 2
    rows = []
    for h, g in hold[hold["model"] == model].groupby("h"):
        r = sel[(sel["model"] == model) & (sel["h"] == h)]
        ratio = r["forecast"] / r["actual_first_reported"] - 1
        q_lo, q_hi = np.quantile(ratio, lo_q), np.quantile(ratio, hi_q)
        low, high = g["forecast"] / (1 + q_hi), g["forecast"] / (1 + q_lo)
        inside = (g["actual_first_reported"] >= low) & (g["actual_first_reported"] <= high)
        rows.append({"model": model, "h": h, "level": level, "n": len(g), "coverage": float(inside.mean()),
                     "mean_width_pct": float(((high - low) / g["forecast"]).mean()),
                     "actual_above_interval": int((g["actual_first_reported"] > high).sum()),
                     "actual_below_interval": int((g["actual_first_reported"] < low).sum())})
    return pd.DataFrame(rows)


def annual_budgets(fc: pd.DataFrame, data: Data) -> pd.DataFrame:
    rows = []
    for (model, origin), g in fc[fc["origin"].dt.quarter == 4].groupby(["model", "origin"]):
        fy = origin.year + 1
        if len(g) == 4 and fy in data.annual_actual.index:
            budget, actual = g["forecast"].sum(), float(data.annual_actual[fy])
            rows.append({"model": model, "fy": fy, "budget_set_on": g["as_of"].iloc[0], "budget_revenue": budget,
                         "actual_revenue_first_reported": actual, "variance": actual - budget,
                         "variance_pct": (actual - budget) / budget})
    return pd.DataFrame(rows)


def run(data: Data, selection_start: str, holdout_start: str, models=MODELS, horizon: int = 4) -> dict:
    sel0, hold0 = pd.Timestamp(selection_start), pd.Timestamp(holdout_start)
    qs = data.quarters
    # 1. selection window: all models, only forecasts whose target precedes the holdout
    sel = _forecasts(data, [q for q in qs if sel0 <= q < hold0], models, horizon)
    sel = sel[sel["target"] <= hold0]
    sel_metrics = summarize(sel)
    h4 = sel_metrics[sel_metrics["h"] == horizon].sort_values("MAPE")
    chosen = h4.iloc[0]["model"]
    # 2. holdout, scored once: the chosen model and the baseline
    scored = [chosen] if chosen == BASELINE else [chosen, BASELINE]
    hold = _forecasts(data, [q for q in qs if q >= hold0], scored, horizon)
    hold_metrics = summarize(hold)
    intervals = interval_check(sel, hold, chosen)
    budgets = annual_budgets(pd.concat([sel.assign(phase="selection"), hold.assign(phase="holdout")]), data)
    budgets["phase"] = np.where(budgets["fy"] > hold0.year, "holdout", "selection")
    return {"chosen": chosen, "selection_forecasts": sel, "selection_metrics": sel_metrics,
            "holdout_forecasts": hold, "holdout_metrics": hold_metrics, "intervals": intervals, "budgets": budgets,
            "point_in_time": data.point_in_time, "selection_start": sel0, "holdout_start": hold0}
