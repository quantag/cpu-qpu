# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The workbooks of quantum algorithms (examples/excel/algorithms), which bindings/excel/make_algorithms.py writes:
learning material for the Excel add-in, a lesson sheet for each algorithm.

  1. Each file is what make_algorithms.py writes, cell for cell.
  2. Each formula of the add-in on a lesson sheet, called through the add-in by the stand-in for Excel
     (tests/test_excel_xll.py) with the values the sheet's cells have for the sample inputs, gives the result the
     lesson is about (the marked item, the factors of 15, the hidden string, ...): each sheet's own check.
  3. With LibreOffice (skipped without it), which calculates the ordinary formulas as Excel does: every formula
     that builds a circuit or a number from the inputs gives the value the generator expects (so 2 ran the
     circuits the sheets build), and with the add-in's results of 2 in their cells (#N/A beyond them, as in
     Excel) no other cell holds an error.
Run: python3 -m tests.test_excel_algorithms [NAME ...]   (cmake, a C compiler, openpyxl; LibreOffice's soffice for 3)"""
import os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCEL = os.path.join(ROOT, "bindings", "excel")
WIN = os.name == "nt"


def cells(path):
    import openpyxl
    out = {}
    for ws in openpyxl.load_workbook(path):
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    out[ws.title, c.coordinate] = (c.value.ref, c.value.text) if hasattr(c.value, "ref") else c.value
    return out


def near(a, b):
    if isinstance(b, bool) or not isinstance(b, (int, float)):
        return a == b or (b == "" and a is None)
    return isinstance(a, (int, float)) and abs(a - b) <= 1e-9 * max(1.0, abs(b))


def main():
    if not shutil.which("cmake"):
        print("skipped: no cmake")
        return
    try:
        import openpyxl
        from openpyxl.utils import get_column_letter, range_boundaries
    except ImportError:
        print("skipped: openpyxl is not installed (pip install openpyxl)")
        return
    sys.path.insert(0, EXCEL)
    import make_algorithms as M
    from algorithms.common import R
    from tests import test_excel_xll as X
    names = sys.argv[1:] or list(M.NAMES)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=WIN) as d:
        d = os.path.realpath(d)
        b = os.path.join(d, "build")
        subprocess.run(["cmake", "-S", EXCEL, "-B", b, "-DCMAKE_BUILD_TYPE=Release"], check=True, capture_output=True)
        p = subprocess.run(["cmake", "--build", b, "--config", "Release"], capture_output=True, text=True)
        assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
        xll, mock = X.find(b, "qnative.xll"), X.find(b, "mock_excel.exe" if WIN else "mock_excel")
        for name in names:
            book, file = M.build(name)
            fresh = os.path.join(d, file)
            book.wb.save(fresh)
            have, want = cells(os.path.join(M.OUT, file)), cells(fresh)
            differ = sorted(k for k in set(want) | set(have) if want.get(k) != have.get(k))
            assert not differ, f"{file} is out of date: run bindings/excel/make_algorithms.py ({differ[:5]})"
            lessons = [s.name for s in book.sheets]
            print(f"{file}: 1) as make_algorithms.py writes it: {len(lessons)} lessons, {len(book.calls)} formulas "
                  "of the add-in")

            def grid(sheet, ref):
                c0, r0, c1, r1 = range_boundaries(ref.replace("$", ""))
                g = [[book.value((sheet, f"{get_column_letter(c)}{r}")) for c in range(c0, c1 + 1)]
                     for r in range(r0, r1 + 1)]
                return g if len(g) * len(g[0]) > 1 else g[0][0]
            env = {"QARM_SEED": "7", "QARM_CONFIG": ""}
            x = X.Excel(mock, xll, env)
            x.call("QNATIVE")
            info = x.run()[0]
            assert "QNative for Excel" in info, info
            results = [info]
            for n, c in enumerate(book.calls):    # one at a time: a later call can take an earlier one's result
                x = X.Excel(mock, xll, dict(env, QARM_SEED=str(7 + n)))     # each call its own random numbers
                x.call(c["fn"], *[grid(c["sheet"], a) if isinstance(a, R) else a for a in c["args"]])
                r = x.run()[0]
                assert not (isinstance(r, str) and r.startswith("#")), (c["sheet"], c["ref"], r)
                book.results[c["sheet"], c["ref"].split(":")[0]] = r
                results.append(r)
                said = c["check"](r)
                if said:
                    print(f"  2) {c['sheet']}: {said}")

            if not soffice:
                print("  3) skipped: no LibreOffice (soffice) to calculate the workbook's formulas")
                continue
            wb = openpyxl.load_workbook(fresh)
            wb["Start"]["B4"].value = results[0]
            ranges = []
            for c, r in zip(book.calls, results[1:]):
                ws = wb[c["sheet"]]
                ref = c["ref"] if ":" in c["ref"] else c["ref"] + ":" + c["ref"]
                c0, r0, c1, r1 = range_boundaries(ref)
                ranges.append((c["sheet"], c0, r0, c1, r1))
                rows = r if isinstance(r, list) else [[r]]
                assert len(rows) <= r1 - r0 + 1, (c["sheet"], ref, len(rows))
                for i in range(r1 - r0 + 1):
                    for j in range(c1 - c0 + 1):
                        v = rows[i][j] if i < len(rows) and j < len(rows[i]) else "=NA()"
                        ws.cell(row=r0 + i, column=c0 + j).value = v
            filled = os.path.join(d, "filled-" + file)
            wb.save(filled)
            out = os.path.join(d, "calc-" + name)
            subprocess.run([soffice, "-env:UserInstallation=file:///" + os.path.join(d, "profile").replace(os.sep, "/").lstrip("/"),
                            "--headless", "--convert-to", "xlsx", "--outdir", out, filled], capture_output=True,
                           timeout=900, env=dict(os.environ, SAL_USE_VCLPLUGIN="svp"))
            calc = openpyxl.load_workbook(os.path.join(out, os.path.basename(filled)), data_only=True)
            compared = 0
            for (sheet, ref) in book.values:
                v = book.value((sheet, ref))
                if (sheet, ref) in book.formulas and v is not None:
                    got = calc[sheet][ref].value
                    assert near(got, v), (sheet, ref, book.formulas[sheet, ref][:200], got, v)
                    compared += 1

            def inside(sheet, cell):
                return any(s == sheet and c0 <= cell.column <= c1 and r0 <= cell.row <= r1 for s, c0, r0, c1, r1 in ranges)
            errors = [(ws.title, c.coordinate, c.value) for ws in calc for row in ws.iter_rows() for c in row
                      if isinstance(c.value, str) and c.value.startswith(("#", "Err:")) and not inside(ws.title, c)]
            assert not errors, errors[:10]
            print(f"  3) LibreOffice: the {compared} formulas that build circuits and numbers from the inputs give "
                  "the expected values; with the add-in's results in place no cell holds an error")
    print("PASS")


if __name__ == "__main__":
    main()
