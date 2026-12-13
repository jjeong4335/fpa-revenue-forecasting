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
    assert res["recalc"]["status"] == "success" and res["recalc"]["formulas"] > 400


def test_balance_sheet_balances(model):
    _, wb = model
    assert all(abs(wb["Model"][f"{c}29"].value) < 1e-6 for c in "CDEFGH")
    assert wb["Cover"]["C23"].value == "OK - balances"


def test_value_per_share_agrees_across_sheets(model):
    _, wb = model
    dcf = wb["DCF"]["C23"].value
    assert dcf > 0
    assert wb["Scenarios"]["D40"].value == pytest.approx(dcf)       # base scenario rebuilt independently
    assert wb["DCF"]["F31"].value == pytest.approx(dcf)             # sensitivity grid centre
    assert wb["Scenarios"]["C40"].value < dcf < wb["Scenarios"]["E40"].value


def test_cash_flow_ties_to_balance_sheet(model):
    _, wb = model
    m = wb["Model"]
    for c, p in zip("DEFGH", "CDEFG"):
        assert m[f"{c}18"].value == pytest.approx(m[f"{p}18"].value + m[f"{c}39"].value)
