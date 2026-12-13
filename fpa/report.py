"""One-page financial analysis report (markdown), with every number read back from the
recalculated Excel model or the forecast outputs, so the page and the workbook agree."""
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook


def _v(wb, ref):
    sheet, cell = ref.split("!")
    return wb[sheet.strip("'")][cell].value


def write(meta: dict, annual: pd.DataFrame, metrics: pd.DataFrame, budget: pd.DataFrame, best: str,
          xlsx: Path, out: Path) -> Path:
    vals_path = xlsx.with_name(xlsx.stem + "_values.xlsx")
    if not vals_path.exists():
        out.write_text(f"# {meta['company']}: FP&A one-pager\n\nNot generated: the workbook has not been "
                       "recalculated, so its values cannot be read. Install LibreOffice "
                       "(`brew install --cask libreoffice` on macOS) and re-run `python -m fpa.run`. "
                       f"The model itself is fine: open `{xlsx.name}` in Excel.\n")
        return out
    wb = load_workbook(vals_path, data_only=True)
    g = lambda ref, default=float("nan"): (_v(wb, ref) if _v(wb, ref) is not None else default)  # noqa: E731
    a = annual.sort_values("fy")
    fy0, fy1 = int(a["fy"].iloc[0]), int(a["fy"].iloc[-1])
    cagr = (a["revenue"].iloc[-1] / a["revenue"].iloc[0]) ** (1 / (fy1 - fy0)) - 1
    m4 = metrics[metrics["h"] == 4].set_index("model")
    m1 = metrics[metrics["h"] == 1].set_index("model")
    bb = budget[budget["model"] == best]
    bn = budget[budget["model"] == "seasonal_naive"]
    demo = "> **DEMO** - fictional company, synthetic data. Re-run with a real filer (`python -m fpa.sec`).\n\n" \
        if meta.get("synthetic") else ""
    lines = [
        f"# {meta['company']}: FP&A one-pager", "", demo +
        f"Source: {meta['source']}. $ millions. Model: `{xlsx.name}`.", "",
        "## Performance", "",
        f"- Revenue grew from ${a['revenue'].iloc[0] / 1e6:,.0f}mm (FY{fy0}) to ${a['revenue'].iloc[-1] / 1e6:,.0f}mm "
        f"(FY{fy1}), a {cagr:.1%} CAGR.",
        f"- FY{fy1}: gross margin {g('Historical!G35'):.1%}, operating margin {g('Historical!G36'):.1%}, "
        f"net margin {g('Historical!G37'):.1%}, ROE {g('Historical!G38'):.1%}, ROA {g('Historical!G39'):.1%}, "
        f"liabilities / assets {g('Historical!G40'):.1%}, interest coverage {g('Historical!G42'):.1f}x.", "",
        "## Forecast accuracy (walk-forward, last 16 quarters)", "",
        "| model | MAPE, next quarter | MAPE, 4 quarters ahead |", "|---|---|---|"]
    for name in m4.sort_values("MAPE").index:
        lines.append(f"| {name}{' (used)' if name == best else ''} | {m1.loc[name, 'MAPE']:.1%} | {m4.loc[name, 'MAPE']:.1%} |")
    lines += ["", "## What forecast error means for the budget", ""]
    if len(bb):
        lines.append(f"- Budgets set with `{best}` missed actual revenue by {bb['variance_pct'].abs().mean():.1%} on average "
                     f"over FY{int(bb['fy'].min())}-FY{int(bb['fy'].max())}; the seasonal naive baseline missed by "
                     f"{bn['variance_pct'].abs().mean():.1%}.")
        lines.append(f"- Through the contribution margin, that is an operating-income miss of "
                     f"{bb['op_income_impact_pct_of_prior_op_income'].abs().mean():.1%} of the prior year's operating "
                     f"income on average (naive: {bn['op_income_impact_pct_of_prior_op_income'].abs().mean():.1%}).")
    lines.append(f"- FY{int(bb['fy'].max()) if len(bb) else fy1} budget vs actual: revenue variance "
                 f"{g(chr(39) + 'Budget vs Actual' + chr(39) + '!F5', 0):+.1%}, operating income variance "
                 f"{g(chr(39) + 'Budget vs Actual' + chr(39) + '!F9', 0):+.1%}.")
    lines += ["", "## Valuation (DCF, base case)", "",
              f"- WACC {g('Assumptions!C43'):.1%} (CAPM cost of equity {g('Assumptions!C41'):.1%}), terminal growth "
              f"{g('Assumptions!C38'):.1%}.",
              f"- Enterprise value ${g('DCF!C19'):,.0f}mm, equity value ${g('DCF!C22'):,.0f}mm, "
              f"**${g('DCF!C23'):,.2f} per share**; terminal value is {g('DCF!C24'):.0%} of EV.",
              f"- Scenarios (value per share): Bear ${g('Scenarios!C40'):,.2f} / Base ${g('Scenarios!D40'):,.2f} / "
              f"Bull ${g('Scenarios!E40'):,.2f}; 5-year revenue CAGR {g('Scenarios!C39'):.1%} / "
              f"{g('Scenarios!D39'):.1%} / {g('Scenarios!E39'):.1%}.", "",
              "## Caveats", "",
              "- Budget figures are assumption-based (no internal budget is public): revenue from the forecast model, "
              "costs at prior-year ratios.",
              "- WACC inputs (risk-free rate, equity risk premium, beta) are stated assumptions on the Assumptions sheet.",
              "- Not investment advice."]
    out.write_text("\n".join(lines) + "\n")
    return out
