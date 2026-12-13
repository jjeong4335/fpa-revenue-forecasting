"""Build the Excel FP&A model: historical statements and ratios, a linked 3-statement
projection, DCF with WACC and a sensitivity grid, Bull/Base/Bear scenarios, budget vs
actual, and the revenue forecast. Every projection cell is a formula that traces back
to a labelled input on the Assumptions sheet.

Colour code: blue = hard-coded input, black = formula, green = link to another sheet,
yellow fill = key assumption to review.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

FONT = "Arial"
BLUE, GREEN, RED = "0000FF", "008000", "FF0000"
YELLOW = PatternFill("solid", start_color="FFFF00")
HEAD = PatternFill("solid", start_color="1F3864")
SUB = PatternFill("solid", start_color="D9E1F2")
USD = '$#,##0;($#,##0);"-"'
USD2 = '$#,##0.00;($#,##0.00);"-"'
PCT = '0.0%;(0.0%);"-"'
MULT = '0.0"x"'
THIN = Border(top=Side(style="thin"))


def f(ws, ref, value, kind="formula", fmt=None, bold=False, fill=None, comment=None):
    c = ws[ref]
    c.value = value
    color = {"input": BLUE, "link": GREEN, "formula": "000000", "label": "000000", "alert": RED}[kind]
    c.font = Font(name=FONT, color=color, bold=bold, size=10)
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if comment:
        c.comment = Comment(comment, "model")
    return c


def title(ws, text, sub=None, width=10):
    ws["A1"] = text
    ws["A1"].font = Font(name=FONT, bold=True, size=14, color="FFFFFF")
    for col in range(1, width + 1):
        ws.cell(row=1, column=col).fill = HEAD
    if sub:
        ws["A2"] = sub
        ws["A2"].font = Font(name=FONT, italic=True, size=9, color="595959")
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 38
    for col in range(3, width + 1):
        ws.column_dimensions[L(col)].width = 13
    ws.sheet_view.showGridLines = False


def header_row(ws, row, labels, start_col=3):
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=start_col + i, value=str(lab))
        c.font = Font(name=FONT, bold=True, size=10)
        c.fill = SUB
        c.alignment = Alignment(horizontal="center")
    ws.cell(row=row, column=2).fill = SUB


def section(ws, row, text):
    c = ws.cell(row=row, column=2, value=text)
    c.font = Font(name=FONT, bold=True, size=10)


def build(company: str, synthetic: bool, source: str, annual: pd.DataFrame, quarterly_fc: pd.DataFrame,
          y_quarterly: pd.Series, bt: dict, base_growth: list[float], out: Path) -> Path:
    best_model = bt["chosen"]
    sel_m, hold_m, budget = bt["selection_metrics"], bt["holdout_metrics"], bt["budgets"]
    q_label = lambda t: f"{pd.Timestamp(t).year}Q{pd.Timestamp(t).quarter}"  # noqa: E731
    hold0 = pd.Timestamp(bt["holdout_start"])
    sel_desc = (f"chosen by 4-quarter-ahead MAPE on origins {q_label(bt['selection_start'])}-"
                f"{q_label(hold0 - pd.offsets.QuarterEnd(1))}; holdout = origins from {q_label(hold0)}, scored once")
    pit = ("point-in-time: each origin sees only SEC filings accepted by the day it was first reported"
           if bt["point_in_time"] else "demo data: latest values, no filing dates")
    full = annual.sort_values("fy").reset_index(drop=True)
    a = full.tail(5).reset_index(drop=True)
    prior_cash = full["cash_cf_basis"].iloc[-6] if "cash_cf_basis" in full and len(full) >= 6 else float("nan")
    years_h = [str(int(v)) for v in a["fy"]]
    last = int(a["fy"].iloc[-1])
    years_p = [str(last + k) for k in range(1, 6)]
    mm = lambda v: None if pd.isna(v) else float(v) / 1e6  # noqa: E731
    note_src = f"Source: {source}, FY{years_h[0]}-FY{years_h[-1]}." + (" SYNTHETIC DEMO DATA." if synthetic else "")

    wb = Workbook()
    # ------------------------------------------------------------------ Cover
    cv = wb.active
    cv.title = "Cover"
    title(cv, f"{company} - FP&A model", "Revenue forecast, 3-statement projection, DCF, scenarios, budget vs actual")
    r = 4
    if synthetic:
        f(cv, "B4", "DEMO: built from a fictional company's synthetic data (fpa/demo.py). Run fpa.sec for a real filer.",
          "alert", bold=True)
        r = 6
    rows = [("Data source", source), ("Units", "$ millions unless stated; shares in millions"),
            ("Forecast model used for the base case", f"{best_model} ({sel_desc})"),
            ("Backtest data", pit),
            ("Scenario selector", "Assumptions!B4 (1 = Bear, 2 = Base, 3 = Bull)")]
    for i, (k, v) in enumerate(rows):
        f(cv, f"B{r + i}", k, "label", bold=True)
        f(cv, f"C{r + i}", v, "label")
    r += len(rows) + 1
    section(cv, r, "Colour code")
    for i, (txt, kind) in enumerate([("Blue: hard-coded input", "input"), ("Black: formula", "formula"),
                                     ("Green: link to another sheet", "link")]):
        f(cv, f"B{r + 1 + i}", txt, kind)
    f(cv, f"B{r + 4}", "Yellow fill: key assumption to review", "label", fill=YELLOW)
    r += 6
    section(cv, r, "Key outputs (active scenario)")
    key = [("Value per share ($)", "=DCF!C23", USD2), ("Enterprise value ($mm)", "=DCF!C19", USD),
           (f"Revenue {years_p[0]}E ($mm)", "=Model!D5", USD), (f"Revenue {years_p[-1]}E ($mm)", "=Model!H5", USD),
           ("WACC", "=Assumptions!C43", PCT),
           ("Opening balance sheet balances", '=IF(ABS(Model!C29)<0.001,"OK","ERROR")', None),
           ("Projected cash: cash flow = balance sheet",
            '=IF(SUMPRODUCT(ABS(Model!D29:H29))<0.001,"OK - ties every year","ERROR")', None),
           ("Reported cash flows reconcile to reported cash (max gap, $mm)",
            "=MAX(ABS(MIN(Historical!C54:G54)),ABS(MAX(Historical!C54:G54)))", USD),
           ("Scenario sheet ties to DCF", '=IF(ABS(Scenarios!C40-DCF!C23)<0.001,"OK","ERROR")', None)]
    for i, (k, v, fmt) in enumerate(key):
        f(cv, f"B{r + 1 + i}", k, "label")
        f(cv, f"C{r + 1 + i}", v, "link", fmt)
    cv.column_dimensions["C"].width = 60

    # ------------------------------------------------------------------ Historical
    hs = wb.create_sheet("Historical")
    title(hs, "Historical financials ($mm)", note_src, 8)
    header_row(hs, 3, years_h)
    items = [(4, "Revenue", "revenue"), (5, "Cost of goods sold", "cogs"), (7, "Operating expenses (SG&A + R&D)", None),
             (9, "Depreciation & amortization", "da"), (10, "Interest expense", "interest"),
             (11, "Pre-tax income (reported)", "pretax"), (12, "Income tax", "tax"), (13, "Net income (reported)", "net_income"),
             (15, "Cash & equivalents", "cash"), (16, "Receivables", "receivables"), (17, "Inventory", "inventory"),
             (18, "PP&E, net", "ppe"), (20, "Total assets", "total_assets"), (21, "Accounts payable", "payables"),
             (22, "Debt", "debt"), (24, "Total liabilities", "total_liabilities"), (25, "Shareholders' equity", "equity"),
             (28, "Cash from operations", "cfo"), (29, "Capital expenditures", "capex"), (30, "Dividends paid", "dividends"),
             (31, "Shares outstanding (mm)", "shares")]
    for row, label, col in items:
        f(hs, f"B{row}", label, "label")
        for j in range(5):
            ref = f"{L(3 + j)}{row}"
            if col is None:     # opex = SG&A + R&D
                v = (mm(a.loc[j, "opex"]) or 0) + (mm(a.loc[j, "rnd"]) or 0)
            else:
                v = mm(a.loc[j, col])
            f(hs, ref, 0.0 if v is None else round(v, 3), "input", '#,##0.0' if col == "shares" else USD,
              comment=note_src if (j == 0 and row == 4) else None)
    for row, label, frm in [(6, "Gross profit", "={c}4-{c}5"), (8, "Operating income (EBIT)", "={c}6-{c}7"),
                            (19, "Other assets (plug to total)", "={c}20-{c}15-{c}16-{c}17-{c}18"),
                            (23, "Other liabilities (plug to total)", "={c}24-{c}21-{c}22"),
                            (26, "Check: assets - liabilities - equity", "={c}20-{c}24-{c}25")]:
        f(hs, f"B{row}", label, "label", bold=row in (6, 8))
        for j in range(5):
            c = L(3 + j)
            f(hs, f"{c}{row}", frm.format(c=c), "formula", USD, bold=row in (6, 8))
    f(hs, "B27", "(non-zero = noncontrolling interest or other items not modelled)", "label")
    section(hs, 33, "Ratios")
    ratios = [(34, "Revenue growth", lambda c, p: f"=IF({p}4=0,0,{c}4/{p}4-1)" if p else None),
              (35, "Gross margin", lambda c, p: f"=IF({c}4=0,0,{c}6/{c}4)"),
              (36, "Operating margin", lambda c, p: f"=IF({c}4=0,0,{c}8/{c}4)"),
              (37, "Net margin", lambda c, p: f"=IF({c}4=0,0,{c}13/{c}4)"),
              (38, "ROE (net income / avg equity)", lambda c, p: f"=IF(({c}25+{p}25)=0,0,{c}13/AVERAGE({c}25,{p}25))" if p else f"=IF({c}25=0,0,{c}13/{c}25)"),
              (39, "ROA (net income / avg assets)", lambda c, p: f"=IF(({c}20+{p}20)=0,0,{c}13/AVERAGE({c}20,{p}20))" if p else f"=IF({c}20=0,0,{c}13/{c}20)"),
              (40, "Debt ratio (liabilities / assets)", lambda c, p: f"=IF({c}20=0,0,{c}24/{c}20)"),
              (41, "Debt / equity", lambda c, p: f"=IF({c}25=0,0,{c}22/{c}25)"),
              (42, "Interest coverage (EBIT / interest)", lambda c, p: f"=IF({c}10=0,0,{c}8/{c}10)"),
              (43, "Effective tax rate", lambda c, p: f"=IF({c}11=0,0,{c}12/{c}11)")]
    for row, label, fn in ratios:
        f(hs, f"B{row}", label, "label")
        for j in range(5):
            c, p = L(3 + j), (L(2 + j) if j else None)
            frm = fn(c, p)
            if frm:
                f(hs, f"{c}{row}", frm, "formula", MULT if row == 42 else PCT)
    f(hs, "B44", "ROE/ROA in the first column use year-end balances (no prior year in the sheet).", "label")
    section(hs, 46, "Cash reconciliation, as reported: beginning cash + operating + investing + financing + FX = ending cash")
    for row, lab in {47: "Cash, beginning (incl. restricted)", 48: "Cash from operations", 49: "Cash from investing",
                     50: "Cash from financing", 51: "Effect of exchange rates", 52: "Cash, ending: from cash flows",
                     53: "Cash, ending: reported (incl. restricted)", 54: "Difference"}.items():
        f(hs, f"B{row}", lab, "label", bold=row in (52, 54))
    for j in range(5):
        c, p = L(3 + j), (L(2 + j) if j else None)
        if p:
            f(hs, f"{c}47", f"={p}53", "formula", USD)
        else:
            f(hs, f"{c}47", 0.0 if pd.isna(prior_cash) else round(prior_cash / 1e6, 3), "input", USD,
              comment="Prior fiscal year's reported ending cash (incl. restricted cash).")
        f(hs, f"{c}48", f"={c}28", "formula", USD)
        for row, col in ((49, "cfi"), (50, "cff"), (51, "fx_cash"), (53, "cash_cf_basis")):
            v = mm(a.loc[j, col]) if col in a else None
            f(hs, f"{c}{row}", 0.0 if v is None else round(v, 3), "input", USD)
        f(hs, f"{c}52", f"=SUM({c}47:{c}51)", "formula", USD, bold=True)
        f(hs, f"{c}54", f"=ROUND({c}52-{c}53,3)", "formula", USD, bold=True)
    f(hs, "B55", "Small differences are rounding in the filings; restricted cash is included from FY2018 (ASU 2016-18).",
      "label")

    # ------------------------------------------------------------------ Assumptions
    asm = wb.create_sheet("Assumptions")
    title(asm, "Assumptions", "Blue cells are inputs. Base-case growth for the first two years comes from the revenue "
                              "forecast model; everything else is a stated assumption.", 8)
    f(asm, "B4", "Scenario (1 = Bear, 2 = Base, 3 = Bull)", "label", bold=True)
    f(asm, "C4", 2, "input", "0", fill=YELLOW)
    f(asm, "D4", '=CHOOSE(C4,"Bear","Base","Bull")', "formula")
    header_row(asm, 6, years_p)
    gm_hist = (a["revenue"] - a["cogs"]) / a["revenue"]
    opex_hist = (a["opex"].fillna(0) + a["rnd"].fillna(0)) / a["revenue"]
    gm0, op0 = float(gm_hist.tail(3).mean()), float(opex_hist.tail(3).mean())
    blocks = [(7, "Revenue growth", [np.array(base_growth) - 0.04, np.array(base_growth), np.array(base_growth) + 0.03],
               "Base: years 1-2 = model forecast; years 3-5 fade to 4%. Bear = base - 4 pts, Bull = base + 3 pts."),
              (12, "Gross margin", [np.full(5, gm0 - 0.015), np.full(5, gm0), np.full(5, gm0 + 0.01)],
               f"Base = 3-year historical average ({gm0:.1%}). Bear - 1.5 pts, Bull + 1 pt."),
              (17, "Operating expenses % revenue", [np.full(5, op0 + 0.01), np.full(5, op0), np.full(5, op0 - 0.005)],
               f"Base = 3-year historical average ({op0:.1%}). Bear + 1 pt, Bull - 0.5 pt.")]
    for start, label, vals, note in blocks:
        section(asm, start, label)
        for k, (nm, v) in enumerate(zip(["Bear", "Base", "Bull"], vals)):
            f(asm, f"B{start + 1 + k}", nm, "label")
            for j in range(5):
                f(asm, f"{L(3 + j)}{start + 1 + k}", round(float(v[j]), 4), "input", PCT,
                  fill=YELLOW if nm == "Base" else None, comment=note if j == 0 and k == 0 else None)
        f(asm, f"B{start + 4}", "Active", "label", bold=True)
        for j in range(5):
            c = L(3 + j)
            f(asm, f"{c}{start + 4}", f"=CHOOSE($C$4,{c}{start + 1},{c}{start + 2},{c}{start + 3})", "formula", PCT, bold=True)
    da = float((a["da"] / a["revenue"]).tail(3).mean())
    capex = float((a["capex"] / a["revenue"]).tail(3).mean())
    nwc_a = float(((a["receivables"] + a["inventory"]) / a["revenue"]).tail(3).mean())
    nwc_l = float((a["payables"] / a["revenue"]).tail(3).mean())
    tax = float((a["tax"] / a["pretax"]).tail(3).mean())
    rate = float((a["interest"] / a["debt"]).tail(3).mean())
    payout = float((a["dividends"] / a["net_income"]).tail(3).mean())
    section(asm, 22, "Operating assumptions (all years, all scenarios)")
    ops = [(23, "D&A % revenue", da), (24, "Capex % revenue", capex), (25, "Receivables + inventory % revenue", nwc_a),
           (26, "Payables % revenue", nwc_l), (27, "Tax rate", tax), (28, "Interest rate on debt", rate),
           (29, "Dividend payout ratio", payout)]
    for row, label, v in ops:
        f(asm, f"B{row}", label, "label")
        f(asm, f"C{row}", round(v, 4), "input", PCT, comment="3-year historical average, from the Historical sheet.")
    section(asm, 32, "Cost of capital and valuation")
    shares = float(a["shares"].iloc[-1]) / 1e6
    wacc_in = [(33, "Risk-free rate (10-year US Treasury)", 0.043, PCT, "Assumption: approximate 10-year Treasury yield; update to the current yield."),
               (34, "Equity risk premium", 0.050, PCT, "Assumption: common practitioner range 4-6%."),
               (35, "Equity beta", 1.10, "0.00", "Assumption: industrial equipment peers ~1.0-1.2; replace with a regression beta."),
               (36, "Pre-tax cost of debt", round(rate, 4), PCT, "Historical interest expense / debt."),
               (37, "Target debt / (debt + equity)", 0.20, PCT, "Assumption: market-value capital structure target."),
               (38, "Terminal growth rate", 0.025, PCT, "Assumption: at or below long-run nominal GDP growth."),
               (39, "Diluted shares (mm)", round(shares, 2), '#,##0.0', "Latest year-end shares outstanding.")]
    for row, label, v, fmt, note in wacc_in:
        f(asm, f"B{row}", label, "label")
        f(asm, f"C{row}", v, "input", fmt, fill=YELLOW if row in (33, 35, 38) else None, comment=note)
    for row, label, frm in [(41, "Cost of equity (CAPM)", "=C33+C35*C34"), (42, "After-tax cost of debt", "=C36*(1-C27)"),
                            (43, "WACC", "=C37*C42+(1-C37)*C41")]:
        f(asm, f"B{row}", label, "label", bold=row == 43)
        f(asm, f"C{row}", frm, "formula", PCT, bold=row == 43)

    # ------------------------------------------------------------------ Model
    md = wb.create_sheet("Model")
    title(md, "3-statement projection ($mm)", "Active scenario from Assumptions!C4. Column C = last actual year.", 8)
    header_row(md, 3, [years_h[-1] + "A"] + [y + "E" for y in years_p])
    A = "Assumptions!"
    labels = {5: "Revenue", 6: "Cost of goods sold", 7: "Gross profit", 8: "Operating expenses", 9: "Operating income (EBIT)",
              10: "Depreciation & amortization", 11: "EBITDA", 12: "Interest expense", 13: "Pre-tax income", 14: "Income tax",
              15: "Net income", 18: "Cash", 19: "Receivables + inventory", 20: "PP&E, net", 21: "Other assets",
              22: "Total assets", 23: "Accounts payable", 24: "Debt", 25: "Other liabilities", 26: "Total liabilities",
              27: "Shareholders' equity", 28: "Total liabilities + equity",
              29: "Check (actual: assets - L&E; projected: cash-flow cash - balance-sheet cash)",
              31: "Net income", 32: "Depreciation & amortization", 33: "Increase in net working capital",
              34: "Cash from operations", 35: "Capital expenditures", 36: "Cash from investing", 37: "Dividends",
              38: "Cash from financing", 39: "Net change in cash", 40: "Cash, beginning of year",
              41: "Cash, end of year (from cash flows)"}
    section(md, 4, "Income statement")
    section(md, 17, "Balance sheet")
    section(md, 30, "Cash flow statement")
    for row, lab in labels.items():
        f(md, f"B{row}", lab, "label", bold=row in (7, 9, 15, 22, 26, 28, 34, 39, 41))
    base = {5: "=Historical!G4", 6: "=Historical!G5", 7: "=C5-C6", 8: "=Historical!G7", 9: "=C7-C8",
            10: "=Historical!G9", 11: "=C9+C10", 12: "=Historical!G10", 13: "=Historical!G11", 14: "=Historical!G12",
            15: "=Historical!G13", 18: "=Historical!G15", 19: "=Historical!G16+Historical!G17", 20: "=Historical!G18",
            21: "=Historical!G19", 22: "=SUM(C18:C21)", 23: "=Historical!G21", 24: "=Historical!G22",
            25: "=Historical!G23", 26: "=SUM(C23:C25)", 27: "=C22-C26", 28: "=C26+C27", 29: "=C22-C28"}
    for row, frm in base.items():
        f(md, f"C{row}", frm, "link" if "Historical" in frm else "formula", USD)
    f(md, "C27", "=C22-C26", "formula", USD,
      comment="Book equity incl. any noncontrolling interest, so the opening balance sheet balances.")
    for j in range(5):
        c, p, ac = L(4 + j), L(3 + j), L(3 + j)      # ac = matching Assumptions column
        rowsf = {5: f"={p}5*(1+{A}{ac}11)", 6: f"={c}5*(1-{A}{ac}16)", 7: f"={c}5-{c}6", 8: f"={c}5*{A}{ac}21",
                 9: f"={c}7-{c}8", 10: f"={c}5*{A}$C$23", 11: f"={c}9+{c}10", 12: f"={p}24*{A}$C$28",
                 13: f"={c}9-{c}12", 14: f"=MAX(0,{c}13*{A}$C$27)", 15: f"={c}13-{c}14",
                 18: f"={c}26+{c}27-({c}19+{c}20+{c}21)", 19: f"={c}5*{A}$C$25", 20: f"={p}20+{c}35-{c}10", 21: f"={p}21",
                 22: f"=SUM({c}18:{c}21)", 23: f"={c}5*{A}$C$26", 24: f"={p}24", 25: f"={p}25", 26: f"=SUM({c}23:{c}25)",
                 27: f"={p}27+{c}15-{c}37", 28: f"={c}26+{c}27", 29: f"=ROUND({c}41-{c}18,6)",
                 31: f"={c}15", 32: f"={c}10", 33: f"=({c}19-{c}23)-({p}19-{p}23)", 34: f"={c}31+{c}32-{c}33",
                 35: f"={c}5*{A}$C$24", 36: f"=-{c}35", 37: f"=MAX(0,{c}15*{A}$C$29)", 38: f"=-{c}37",
                 39: f"={c}34+{c}36+{c}38", 40: f"={p}18", 41: f"={c}40+{c}39"}
        for row, frm in rowsf.items():
            f(md, f"{c}{row}", frm, "formula", USD, bold=row in (7, 9, 15, 22, 26, 28, 34, 39))
    for row in (7, 9, 15, 22, 28, 34, 39):
        for j in range(6):
            md[f"{L(3 + j)}{row}"].border = THIN
    f(md, "B43", "Balance-sheet cash = liabilities + equity - non-cash assets. Ending cash is computed separately from "
                 "beginning cash + operating + investing + financing cash flows; row 29 proves the two agree.", "label")
    f(md, "B44", "Debt, other assets and other liabilities are held flat in the projection.", "label")

    # ------------------------------------------------------------------ DCF
    dc = wb.create_sheet("DCF")
    title(dc, "Discounted cash flow ($mm)", "Unlevered free cash flow, end-of-year discounting, Gordon-growth terminal value.", 9)
    header_row(dc, 3, [y + "E" for y in years_p], start_col=4)
    for row, lab in {5: "EBIT", 6: "Taxes on EBIT", 7: "NOPAT", 8: "D&A", 9: "Capex", 10: "Increase in NWC",
                     11: "Unlevered free cash flow", 12: "Discount period (years)", 13: "Discount factor",
                     14: "PV of free cash flow"}.items():
        f(dc, f"B{row}", lab, "label", bold=row == 11)
    for j in range(5):
        c = L(4 + j)
        for row, frm in {5: f"=Model!{c}9", 6: f"={c}5*Assumptions!$C$27", 7: f"={c}5-{c}6", 8: f"=Model!{c}10",
                         9: f"=Model!{c}35", 10: f"=Model!{c}33", 11: f"={c}7+{c}8-{c}9-{c}10",
                         13: f"=1/(1+$C$16)^{c}12", 14: f"={c}11*{c}13"}.items():
            f(dc, f"{c}{row}", frm, "link" if "Model" in frm else "formula", "0.000" if row == 13 else USD, bold=row == 11)
        f(dc, f"{c}12", j + 1, "input", "0")
    vals = [(16, "WACC", "=Assumptions!C43", PCT), (17, "Terminal growth", "=Assumptions!C38", PCT),
            (18, "Sum of PV of free cash flows", "=SUM(D14:H14)", USD),
            (19, "Enterprise value", "=C18+C21", USD),
            (20, "Terminal value (end of year 5)", "=IF(C16<=C17,NA(),H11*(1+C17)/(C16-C17))", USD),
            (21, "PV of terminal value", "=C20*H13", USD),
            (22, "Equity value (EV - debt + cash)", "=C19-Model!C24+Model!C18", USD),
            (23, "Value per share ($)", "=C22/Assumptions!C39", USD2),
            (24, "Terminal value share of EV", "=IF(C19=0,0,C21/C19)", PCT),
            (25, "Implied EV / EBITDA (last actual)", "=IF(Model!C11=0,0,C19/Model!C11)", MULT)]
    for row, lab, frm, fmt in vals:
        f(dc, f"B{row}", lab, "label", bold=row in (19, 23))
        f(dc, f"C{row}", frm, "link" if "!" in frm and "Model!C" not in frm else "formula", fmt, bold=row in (19, 23))
    section(dc, 27, "Value per share: WACC (rows) x terminal growth (columns)")
    gs = [-0.01, -0.005, 0, 0.005, 0.01]
    ws_ = [-0.01, -0.005, 0, 0.005, 0.01]
    for j, dg in enumerate(gs):
        f(dc, f"{L(4 + j)}28", f"=$C$17+({dg})", "formula", PCT, bold=True)
    for i, dw in enumerate(ws_):
        r = 29 + i
        f(dc, f"C{r}", f"=$C$16+({dw})", "formula", PCT, bold=True)
        for j in range(5):
            c = L(4 + j)
            frm = (f"=IF($C{r}<={c}$28,NA(),(SUMPRODUCT($D$11:$H$11/(1+$C{r})^$D$12:$H$12)"
                   f"+$H$11*(1+{c}$28)/($C{r}-{c}$28)/(1+$C{r})^$H$12-Model!$C$24+Model!$C$18)/Assumptions!$C$39)")
            f(dc, f"{c}{r}", frm, "formula", USD2, fill=YELLOW if (i == 2 and j == 2) else None)

    # ------------------------------------------------------------------ Scenarios
    sc = wb.create_sheet("Scenarios")
    title(sc, "Bull / Base / Bear scenarios ($mm)", "Each scenario recomputed with its own growth and margin rows; "
                                                    "same DCF method as the DCF sheet.", 9)
    header_row(sc, 3, [years_h[-1] + "A"] + [y + "E" for y in years_p])
    blocks_rows = {"Bear": (5, 8, 13, 18), "Base": (16, 9, 14, 19), "Bull": (27, 10, 15, 20)}
    for nm, (r0, grow_r, gm_r, op_r) in blocks_rows.items():
        section(sc, r0, nm)
        for k, lab in enumerate(["Revenue", "EBIT", "NOPAT", "D&A", "Capex", "Receivables + inventory - payables",
                                 "Increase in NWC", "Unlevered free cash flow", "PV of free cash flow"]):
            f(sc, f"B{r0 + 1 + k}", lab, "label", bold=lab in ("Revenue", "Unlevered free cash flow"))
        rv, eb, no, d, cx, nw, dn, fc, pv = range(r0 + 1, r0 + 10)
        f(sc, f"C{rv}", "=Model!C5", "link", USD)
        f(sc, f"C{nw}", "=Model!C19-Model!C23", "link", USD)
        for j in range(5):
            c, p, ac = L(4 + j), L(3 + j), L(3 + j)
            for row, frm in {rv: f"={p}{rv}*(1+Assumptions!{ac}{grow_r})",
                             eb: f"={c}{rv}*(Assumptions!{ac}{gm_r}-Assumptions!{ac}{op_r})",
                             no: f"={c}{eb}*(1-Assumptions!$C$27)", d: f"={c}{rv}*Assumptions!$C$23",
                             cx: f"={c}{rv}*Assumptions!$C$24", nw: f"={c}{rv}*(Assumptions!$C$25-Assumptions!$C$26)",
                             dn: f"={c}{nw}-{p}{nw}", fc: f"={c}{no}+{c}{d}-{c}{cx}-{c}{dn}",
                             pv: f"={c}{fc}/(1+DCF!$C$16)^DCF!{c}12"}.items():
                f(sc, f"{c}{row}", frm, "formula", USD, bold=row in (rv, fc))
    section(sc, 38, "Summary")
    header_row(sc, 38, ["Bear", "Base", "Bull"], start_col=3)
    summary = [(39, "Revenue CAGR (5 years)", lambda r0: f"=(H{r0 + 1}/C{r0 + 1})^(1/5)-1", PCT),
               (40, "Value per share ($)", lambda r0: (f"=(SUM(D{r0 + 9}:H{r0 + 9})+H{r0 + 8}*(1+DCF!$C$17)/(DCF!$C$16-DCF!$C$17)"
                                                       f"*DCF!$H$13-Model!$C$24+Model!$C$18)/Assumptions!$C$39"), USD2),
               (41, f"Revenue {years_p[-1]}E", lambda r0: f"=H{r0 + 1}", USD),
               (42, f"EBIT margin {years_p[-1]}E", lambda r0: f"=IF(H{r0 + 1}=0,0,H{r0 + 2}/H{r0 + 1})", PCT)]
    for row, lab, fn, fmt in summary:
        f(sc, f"B{row}", lab, "label", bold=row == 40)
        for k, nm in enumerate(["Bear", "Base", "Bull"]):
            f(sc, f"{L(3 + k)}{row}", fn(blocks_rows[nm][0]), "formula", fmt, bold=row == 40)
    # the active column is what the DCF sheet shows; Cover checks the two agree
    f(sc, "B43", "Active scenario value per share (must equal DCF!C23)", "label")
    f(sc, "C43", "=INDEX(C40:E40,Assumptions!C4)", "formula", USD2)
    # Cover's tie-out check reads C40 for the Base case; point it at the active one instead
    cv_ref = [c for c in cv["C"] if isinstance(c.value, str) and "Scenarios!C40" in c.value]
    for c in cv_ref:
        c.value = c.value.replace("Scenarios!C40", "Scenarios!C43")
    ch = LineChart()
    ch.title = "Revenue by scenario ($mm)"
    ch.roundedCorners = False
    ch.height, ch.width = 7.5, 16
    for nm in ["Bear", "Base", "Bull"]:
        r0 = blocks_rows[nm][0] + 1
        ref = Reference(sc, min_col=3, max_col=8, min_row=r0)
        ch.add_data(ref, from_rows=True, titles_from_data=False)
    for s, nm in zip(ch.series, ["Bear", "Base", "Bull"]):
        from openpyxl.chart.series import SeriesLabel
        s.tx = SeriesLabel(v=nm)
    ch.set_categories(Reference(sc, min_col=3, max_col=8, min_row=3))
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    ch.legend.overlay = False
    ch.title.overlay = False
    sc.add_chart(ch, "G38")

    # ------------------------------------------------------------------ Budget vs actual
    bv = wb.create_sheet("Budget vs Actual")
    b = budget[budget["model"] == best_model].sort_values("fy")
    fy_b = int(b["fy"].iloc[-1]) if len(b) else last
    b_naive = budget[budget["model"] == "seasonal_naive"].set_index("fy")
    brow = b.iloc[-1] if len(b) else None
    title(bv, f"Budget vs actual, FY{fy_b} ($mm)",
          f"Assumption-based budget: revenue = the {best_model} forecast made at FY{fy_b - 1} year end (walk-forward, "
          f"no later data); costs at FY{fy_b - 1} ratios. No internal company budget is public.", 8)
    header_row(bv, 4, ["Budget", "Actual", "Variance", "Variance %", "Fav / Unfav"])
    prev_col = L(3 + years_h.index(str(fy_b - 1))) if str(fy_b - 1) in years_h else "F"
    act_col = L(3 + years_h.index(str(fy_b))) if str(fy_b) in years_h else "G"
    lines = [(5, "Revenue", f"={{rev}}", f"=Historical!{act_col}4", 1),
             (6, "Cost of goods sold", f"=C5*(1-Historical!{prev_col}35)", f"=Historical!{act_col}5", -1),
             (7, "Gross profit", "=C5-C6", f"=Historical!{act_col}6", 1),
             (8, "Operating expenses", f"=C5*IF(Historical!{prev_col}4=0,0,Historical!{prev_col}7/Historical!{prev_col}4)",
              f"=Historical!{act_col}7", -1),
             (9, "Operating income", "=C7-C8", f"=Historical!{act_col}8", 1)]
    for row, lab, bud, act, sign in lines:
        f(bv, f"B{row}", lab, "label", bold=row in (7, 9))
        if row == 5:
            f(bv, "C5", round(float(brow["budget_revenue"]), 3) if brow is not None else 0, "input", USD, fill=YELLOW,
              comment=f"Sum of the four quarterly {best_model} forecasts made on {pd.Timestamp(brow['budget_set_on']).date()} "
                      f"(the FY{fy_b - 1} 10-K filing date), from filings available that day (fpa/backtest.py).")
        else:
            f(bv, f"C{row}", bud, "formula", USD)
        f(bv, f"D{row}", act, "link", USD)
        f(bv, f"E{row}", f"=D{row}-C{row}", "formula", USD)
        f(bv, f"F{row}", f"=IF(C{row}=0,0,E{row}/C{row})", "formula", PCT)
        f(bv, f"G{row}", f'=IF({sign}*E{row}>=0,"Favorable","Unfavorable")', "formula")
    section(bv, 12, f"Revenue budget accuracy by year: {best_model} budget set on the prior 10-K filing date")
    header_row(bv, 13, ["Fiscal year", "Phase", "Budget set on", "Budget", "Actual (first reported)", "Variance %"])
    for i, (_, rr) in enumerate(b.iterrows()):
        r = 14 + i
        f(bv, f"C{r}", str(int(rr["fy"])), "input")
        f(bv, f"D{r}", rr["phase"], "input")
        f(bv, f"E{r}", str(pd.Timestamp(rr["budget_set_on"]).date()), "input")
        f(bv, f"F{r}", round(float(rr["budget_revenue"]), 3), "input", USD)
        f(bv, f"G{r}", round(float(rr["actual_revenue_first_reported"]), 3), "input", USD)
        f(bv, f"H{r}", f"=IF(F{r}=0,0,G{r}/F{r}-1)", "formula", PCT)
    f(bv, f"B{15 + len(b)}", "Selection years were used to choose the model; only holdout years are an "
                             "out-of-sample test.", "label")

    # ------------------------------------------------------------------ Forecast
    fs = wb.create_sheet("Forecast")
    title(fs, "Quarterly revenue forecast ($mm)", f"Model: {best_model}. 80% band from its own backtest errors. "
                                                  "Values are Python model outputs (fpa/forecast.py).", 8)
    header_row(fs, 3, ["Quarter", "Actual", "Forecast", "Low (80%)", "High (80%)"])
    hist = y_quarterly.tail(12)
    r = 4
    for d, v in hist.items():
        f(fs, f"C{r}", f"{d.year}Q{d.quarter}", "input")
        f(fs, f"D{r}", round(float(v), 3), "input", USD)
        r += 1
    for _, rr in quarterly_fc.iterrows():
        d = pd.Timestamp(rr["period_end"])
        f(fs, f"C{r}", f"{d.year}Q{d.quarter}", "input")
        for col, key in [("E", "forecast"), ("F", "low_80"), ("G", "high_80")]:
            f(fs, f"{col}{r}", round(float(rr[key]), 3), "input", USD)
        r += 1
    last_r = r - 1
    ch = LineChart()
    ch.title = "Quarterly revenue: actual and forecast ($mm)"
    ch.roundedCorners = False
    ch.height, ch.width = 8, 18
    ch.add_data(Reference(fs, min_col=4, max_col=7, min_row=3, max_row=last_r), titles_from_data=True)
    ch.set_categories(Reference(fs, min_col=3, min_row=4, max_row=last_r))
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    ch.legend.overlay = False
    ch.title.overlay = False
    fs.add_chart(ch, "I3")
    r = last_r + 3
    section(fs, r, f"1) Model selection ({sel_desc.split(';')[0]})")
    header_row(fs, r + 1, ["Model", "Horizon (q)", "MAE", "RMSE", "MAPE", "Forecasts", "Bias"])
    rr = r + 2
    for _, m in sel_m[sel_m["h"].isin([1, 4])].sort_values(["h", "MAPE"]).iterrows():
        f(fs, f"B{rr}", "chosen" if (m["model"] == best_model and m["h"] == 4) else None, "label", bold=True)
        f(fs, f"C{rr}", m["model"], "input")
        f(fs, f"D{rr}", int(m["h"]), "input", "0")
        f(fs, f"E{rr}", round(float(m["MAE"]), 3), "input", USD)
        f(fs, f"F{rr}", round(float(m["RMSE"]), 3), "input", USD)
        f(fs, f"G{rr}", round(float(m["MAPE"]), 4), "input", PCT)
        f(fs, f"H{rr}", int(m["n"]), "input", "0")
        f(fs, f"I{rr}", round(float(m["bias"]), 4), "input", PCT)
        rr += 1
    rr += 1
    section(fs, rr, f"2) Holdout, scored once (origins from {q_label(hold0)}): chosen model and baseline only")
    header_row(fs, rr + 1, ["Model", "Horizon (q)", "MAE", "RMSE", "MAPE", "Forecasts", "Bias"])
    rr += 2
    for _, m in hold_m.sort_values(["model", "h"]).iterrows():
        f(fs, f"C{rr}", m["model"], "input")
        f(fs, f"D{rr}", int(m["h"]), "input", "0")
        f(fs, f"E{rr}", round(float(m["MAE"]), 3), "input", USD)
        f(fs, f"F{rr}", round(float(m["RMSE"]), 3), "input", USD)
        f(fs, f"G{rr}", round(float(m["MAPE"]), 4), "input", PCT)
        f(fs, f"H{rr}", int(m["n"]), "input", "0")
        f(fs, f"I{rr}", round(float(m["bias"]), 4), "input", PCT)
        rr += 1
    rr += 1
    iv = bt.get("intervals")
    if iv is not None and len(iv):
        section(fs, rr, "3) 80% prediction interval built from selection-window errors, checked on the holdout")
        header_row(fs, rr + 1, ["Horizon (q)", "Forecasts", "Coverage", "Mean width", "Actual above", "Actual below"])
        rr += 2
        for _, m in iv.iterrows():
            f(fs, f"C{rr}", int(m["h"]), "input", "0")
            f(fs, f"D{rr}", int(m["n"]), "input", "0")
            f(fs, f"E{rr}", round(float(m["coverage"]), 4), "input", PCT)
            f(fs, f"F{rr}", round(float(m["mean_width_pct"]), 4), "input", PCT)
            f(fs, f"G{rr}", int(m["actual_above_interval"]), "input", "0")
            f(fs, f"H{rr}", int(m["actual_below_interval"]), "input", "0")
            rr += 1
        f(fs, f"B{rr}", "Bias = mean of (forecast - actual) / actual; negative means forecasts were too low.", "label")

    for ws in wb.worksheets:
        ws.freeze_panes = "C4" if ws.title not in ("Cover",) else None
    wb.calculation.fullCalcOnLoad = True          # Excel computes every formula on open
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
