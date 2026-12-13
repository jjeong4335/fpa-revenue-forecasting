"""Recalculate a workbook written by openpyxl so its formulas have cached values.

openpyxl stores formulas without results; Excel computes them on open (the workbook
is flagged fullCalcOnLoad), but anything that reads cached values (pandas, this
project's report) needs a calculation pass first. LibreOffice does it headless:
it opens the file, recalculates, and saves a copy whose values are read back here.
Returns the number of formula cells and any error values found.
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from openpyxl import load_workbook

ERRORS = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!")


def recalc(path: Path, timeout: int = 120) -> dict:
    path = Path(path)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")   # Homebrew cask does not add it to PATH
    if not soffice and mac.exists():
        soffice = str(mac)
    if not soffice:
        return {"status": "skipped", "reason": "LibreOffice not installed; Excel will calculate on open"}
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([soffice, "--headless", "--calc", "--convert-to", "xlsx:Calc MS Excel 2007 XML",
                        "--outdir", tmp, str(path)], check=True, capture_output=True, timeout=timeout,
                       env={"HOME": tmp, "PATH": "/usr/bin:/bin"})
        calc = Path(tmp) / path.name
        vals = load_workbook(calc, data_only=True)
        forms = load_workbook(path)
        n, errors = 0, []
        for ws in forms.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    if isinstance(c.value, str) and c.value.startswith("="):
                        n += 1
                        v = vals[ws.title][c.coordinate].value
                        if isinstance(v, str) and v in ERRORS:
                            errors.append(f"{ws.title}!{c.coordinate}={v}")
        shutil.copy(calc, path.with_name(path.stem + "_values.xlsx"))
    return {"status": "errors_found" if errors else "success", "formulas": n, "errors": errors[:50],
            "values_copy": str(path.with_name(path.stem + "_values.xlsx"))}
