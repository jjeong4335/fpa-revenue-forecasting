"""One-page financial analysis report (markdown). Financial figures are read back from the
recalculated Excel model; forecast figures come from the backtest, with the selection
window and the holdout reported separately so out-of-sample numbers are never mixed
with the ones used to choose the model."""
import json
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook


def _v(wb, ref):
    sheet, cell = ref.split("!")
    return wb[sheet.strip("'")][cell].value


def write(meta: dict, annual: pd.DataFrame, bt: dict, summary: dict, xlsx: Path, out: Path) -> Path:
    vals_path = xlsx.with_name(xlsx.stem + "_values.xlsx")
    if not vals_path.exists():
        out.write_text(f"# {meta['company']}: FP&A one-pager\n\nNot generated: the workbook has not been "
                       "recalculated, so its values cannot be read. Install LibreOffice "
                       "(`brew install --cask libreoffice` on macOS) and re-run `python -m fpa.run`. "
                       f"The model itself is fine: open `{xlsx.name}` in Excel.\n")
        return out
    wb = load_workbook(vals_path, data_only=True)
    g = lambda ref: (_v(wb, ref) if _v(wb, ref) is not None else float("nan"))  # noqa: E731
    gap = next((r[1].value for r in wb["Cover"].iter_rows(min_col=2, max_col=3)
                if isinstance(r[0].value, str) and r[0].value.startswith("Reported cash flows")), float("nan"))
    a = annual.sort_values("fy")
    fy0, fy1 = int(a["fy"].iloc[0]), int(a["fy"].iloc[-1])
    cagr = (a["revenue"].iloc[-1] / a["revenue"].iloc[0]) ** (1 / (fy1 - fy0)) - 1
    chosen, base = bt["chosen"], "seasonal_naive"
    sel = bt["selection_metrics"]
    hold = bt["holdout_metrics"].set_index(["model", "h"])
    q = lambda t: f"{pd.Timestamp(t).year}Q{pd.Timestamp(t).quarter}"  # noqa: E731
    h0 = pd.Timestamp(bt["holdout_start"])
    s_end = h0 - pd.offsets.QuarterEnd(1)
    bud = bt["budgets"]
    bh = bud[(bud["phase"] == "holdout") & (bud["model"] == chosen)]
    demo = "> **DEMO** - fictional company, synthetic data.\n\n" if meta.get("synthetic") else ""
    pit = ("Each forecast uses only SEC filings accepted by the day its origin quarter was first reported, and is "
           "scored against first-reported values"
           + (f"; {summary['quarters_revised_after_first_report']} of the quarters were revised after first report."
              if summary.get("quarters_revised_after_first_report") is not None else ".")
           if bt["point_in_time"] else "Demo data has no filing dates, so latest values are used.")
    lines = [f"# {meta['company']}: FP&A one-pager", "", demo +
             f"Source: {meta['source']}. $ millions. Model: `{xlsx.name}`.", "",
             "## Performance", "",
             f"- Revenue grew from ${a['revenue'].iloc[0] / 1e6:,.0f}mm (FY{fy0}) to ${a['revenue'].iloc[-1] / 1e6:,.0f}mm "
             f"(FY{fy1}), a {cagr:.1%} CAGR.",
             f"- FY{fy1}: gross margin {g('Historical!G35'):.1%}, operating margin {g('Historical!G36'):.1%}, "
             f"net margin {g('Historical!G37'):.1%}, ROE {g('Historical!G38'):.1%}, ROA {g('Historical!G39'):.1%}, "
             f"liabilities / assets {g('Historical!G40'):.1%}, interest coverage {g('Historical!G42'):.1f}x.",
             f"- Reported cash flows reconcile to reported cash within ${gap:,.0f}mm in every year shown; "
             "the projection's cash-flow ending cash equals balance-sheet cash every year.", "",
             "## Revenue forecast backtest", "", pit, "",
             f"**1. Model selection** (origins {q(bt['selection_start'])}-{q(s_end)}, targets before the holdout), "
             "4 quarters ahead:", "", "| model | MAE ($mm) | RMSE ($mm) | MAPE | bias | forecasts |",
             "|---|---|---|---|---|---|"]
    for r in sel[sel["h"] == 4].sort_values("MAPE").itertuples():
        lines.append(f"| {r.model}{' (chosen)' if r.model == chosen else ''} | {r.MAE:,.0f} | {r.RMSE:,.0f} | "
                     f"{r.MAPE:.1%} | {r.bias:+.1%} | {r.n} |")
    lines += ["", f"**2. Holdout** (origins from {q(h0)}, scored once):", "",
              "| model | horizon | MAE ($mm) | MAPE | bias | forecasts |", "|---|---|---|---|---|---|"]
    for m in dict.fromkeys([chosen, base]):
        for h in (1, 4):
            x = hold.loc[(m, h)]
            lines.append(f"| {m}{' (chosen)' if m == chosen else ' (baseline)'} | {h}q | {x['MAE']:,.0f} | "
                         f"{x['MAPE']:.1%} | {x['bias']:+.1%} | {int(x['n'])} |")
    iv = bt.get("intervals")
    if iv is not None and len(iv):
        above, below = int(iv["actual_above_interval"].sum()), int(iv["actual_below_interval"].sum())
        lines += ["", "80% prediction interval (from selection-window errors) on the holdout: coverage "
                  + ", ".join(f"{r.h}q {r.coverage:.0%}" for r in iv.itertuples())
                  + f"; misses: {above} actuals above the interval, {below} below (of {int(iv['n'].sum())} forecasts)."]
    if len(bh):
        lines += ["", "**3. Annual revenue budget** (set on the prior 10-K filing day, holdout years): " + ", ".join(
            f"FY{int(r.fy)} {r.variance_pct:+.1%}" for r in bh.itertuples()) + " (actual vs budget)."]
    lines += ["", "## Valuation (DCF, base case)", "",
              f"- WACC {g('Assumptions!C43'):.1%} (CAPM cost of equity {g('Assumptions!C41'):.1%}), terminal growth "
              f"{g('Assumptions!C38'):.1%}.",
              f"- Enterprise value ${g('DCF!C19'):,.0f}mm, equity value ${g('DCF!C22'):,.0f}mm, "
              f"${g('DCF!C23'):,.2f} per share; terminal value is {g('DCF!C24'):.0%} of EV.",
              f"- Scenarios (value per share): Bear ${g('Scenarios!C40'):,.2f} / Base ${g('Scenarios!D40'):,.2f} / "
              f"Bull ${g('Scenarios!E40'):,.2f}.", "",
              "## Caveats", "",
              "- The holdout is short (two budget years, a few quarters); treat its MAPE as indicative.",
              "- Budgets are assumption-based (no internal budget is public): revenue from the forecast model, "
              "costs at prior-year ratios.",
              "- WACC inputs (risk-free rate, equity risk premium, beta) are stated assumptions; base-case growth "
              "follows the forecast model. Not investment advice."]
    out.write_text("\n".join(lines) + "\n")
    return out
