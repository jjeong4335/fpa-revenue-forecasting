"""The Excel model end to end on the demo company: recalculates with no formula errors,
the balance sheet balances every year, and three independent routes to value per share agree."""
import shutil

import pytest
from openpyxl import load_workbook

from fpa import demo
from fpa.run import run


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    if not (shutil.which("soffice") or shutil.which("libreoffice")):
        pytest.skip("LibreOffice needed to recalculate")
    demo.main()
    res = run("DEMO")
    return res, load_workbook(res["recalc"]["values_copy"], data_only=True)


def test_no_formula_errors(model):
    res, _ = model
    assert res["recalc"]["status"] == "success" and res["recalc"]["formulas"] > 500


def test_cash_from_cash_flows_equals_balance_sheet_cash(model):
    _, wb = model
    m = wb["Model"]
    assert all(abs(m[f"{c}29"].value) < 1e-6 for c in "CDEFGH")
    for c, p in zip("DEFGH", "CDEFG"):
        assert m[f"{c}41"].value == pytest.approx(m[f"{p}18"].value + m[f"{c}34"].value + m[f"{c}36"].value
                                                  + m[f"{c}38"].value)
        assert m[f"{c}41"].value == pytest.approx(m[f"{c}18"].value)
    checks = {r[0].value: r[1].value for r in wb["Cover"].iter_rows(min_col=2, max_col=3)}
    assert checks["Projected cash: cash flow = balance sheet"] == "OK - ties every year"


def test_reported_cash_flows_reconcile(model):
    _, wb = model
    assert all(abs(wb["Historical"][f"{c}54"].value) < 0.01 for c in "DEFG")   # inputs rounded to $1k


def test_value_per_share_agrees_across_sheets(model):
    _, wb = model
    dcf = wb["DCF"]["C23"].value
    assert dcf > 0
    assert wb["Scenarios"]["D40"].value == pytest.approx(dcf)       # base scenario rebuilt independently
    assert wb["DCF"]["F31"].value == pytest.approx(dcf)             # sensitivity grid centre
    assert wb["Scenarios"]["C40"].value < dcf < wb["Scenarios"]["E40"].value


