# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The use-case workbook of the Excel add-in: examples/excel/QNative-usecases.xlsx, which make_usecases.py writes.
Six questions (a portfolio, a delivery round, the loads of two vans, depot sites, a timetable, power units), each
answered by QAOA on a cost table that the sheet's ordinary formulas compute from its data.

  1. The file is what make_usecases.py writes, cell for cell. Each sheet has one formula of the add-in:
     QAOA on the sheet's cost table, with the sheet's layers, shots and backend.
  2. QAOA, called through the add-in by the stand-in for Excel (tests/test_excel_xll.py) with the cost table of the
     sample data, gives on every sheet a choice of the lowest cost of all, found here by trying every choice; and
     the choice is the decision the sheet is about: as many assets as asked for, the shortest round, the most
     equal loads within the capacity, every area with a depot, the fewest people who miss a course, capacity
     equal to the demand.
  3. With LibreOffice (skipped without it), which calculates the workbook's ordinary formulas as Excel does: the
     cost tables are those of 2, and the sheets' own lowest cost of every choice, or shortest of every order, is
     the one found here. With QAOA's results of 2 in the cells of its formulas, no cell holds an error, the cells
     of each decision are what make_usecases.expected gives, and each sheet says that QAOA found the best choice.
Run: python3 -m tests.test_excel_usecases   (cmake, a C compiler, openpyxl; LibreOffice's soffice for 3)"""
import os, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCEL = os.path.join(ROOT, "bindings", "excel")
WIN = os.name == "nt"
BOOK = os.path.join(ROOT, "examples", "excel", "QNative-usecases.xlsx")
FOUND = {"Route": "L17", "Depots": "L20"}         # the cell that says QAOA found the best choice; elsewhere L23
LOWEST = {"Route": "L16", "Depots": "L19"}        # the lowest cost of every choice (Route: the shortest round)


def cells(path):
    """{(sheet, cell): its value, or for an array formula its range and text}"""
    import openpyxl
    out = {}
    for ws in openpyxl.load_workbook(path):
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    out[ws.title, c.coordinate] = (c.value.ref, c.value.text) if hasattr(c.value, "ref") else c.value
    return out


def lowest(rows, n):
    """(the lowest cost of all 2^n choices, the choices that have it)"""
    lin, quad = [0.0] * n, [[] for _ in range(n)]
    for i, j, w in rows:
        if i == j:
            lin[i] += w
        else:
            quad[max(i, j)].append((min(i, j), w))
    cost = [0.0] * (1 << n)
    for x in range(1, 1 << n):
        h = x.bit_length() - 1
        rest = x ^ (1 << h)
        cost[x] = cost[rest] + lin[h] + sum(w for low, w in quad[h] if rest >> low & 1)
    m = min(cost)
    return m, {x for x in range(1 << n) if cost[x] <= m + 1e-9 * max(1.0, abs(m))}


def near(a, b):
    return isinstance(a, (int, float)) and abs(a - b) <= 1e-9 * max(1.0, abs(b))


def calculated(soffice, path, d, name):
    """The workbook with its ordinary formulas calculated by LibreOffice: the values of its cells"""
    import openpyxl
    out = os.path.join(d, name)
    p = subprocess.run([soffice, "-env:UserInstallation=file:///" + os.path.join(d, "profile").replace(os.sep, "/").lstrip("/"),
                        "--headless", "--convert-to", "xlsx", "--outdir", out, path], capture_output=True, text=True,
                       timeout=600, env=dict(os.environ, SAL_USE_VCLPLUGIN="svp"))
    got = os.path.join(out, os.path.basename(path))
    assert os.path.exists(got), (p.returncode, p.stdout[-1000:], p.stderr[-1000:])
    return openpyxl.load_workbook(got, data_only=True)


def main():
    if not shutil.which("cmake"):
        print("skipped: no cmake")
        return
    try:
        import openpyxl
    except ImportError:
        print("skipped: openpyxl is not installed (pip install openpyxl)")
        return
    sys.path.insert(0, EXCEL)
    import make_usecases as U
    from tests import test_excel_xll as X
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=WIN) as d:
        d = os.path.realpath(d)

        # 1. the file
        fresh = os.path.join(d, "QNative-usecases.xlsx")
        U.build().save(fresh)
        want, have = cells(fresh), cells(BOOK)
        differ = sorted(k for k in set(want) | set(have) if want.get(k) != have.get(k))
        assert not differ, f"examples/excel/QNative-usecases.xlsx is out of date: run bindings/excel/make_usecases.py ({differ[:5]})"
        sheets = [s for s in openpyxl.load_workbook(BOOK).sheetnames]
        assert sheets == ["Start"] + list(U.SHEETS) + ["Recipes"], sheets
        tables = {name: U.ROWS[name]() for name in U.SHEETS}
        addin = {k: v for k, v in have.items() if isinstance(v, (str, tuple)) and "(" in str(v[1] if isinstance(v, tuple) else v)
                 and any(f + "(" in str(v[1] if isinstance(v, tuple) else v) for f in X.FUNCTIONS)}
        assert addin.pop(("Start", "B4")) == "=QNATIVE()", have["Start", "B4"]
        for name in U.SHEETS:
            end = 3 + len(tables[name])
            assert addin.pop((name, "K4")) == ("K4:N4", f"=QAOA($R$4:$T${end},$B$4,$B$5,$B$3)"), have[name, "K4"]
            assert (have[name, "B3"], have[name, "B4"], have[name, "B5"]) == ("exact", U.LAYERS, U.SHOTS), name
            assert (name, f"R{end}") in have and (name, f"R{end + 1}") not in have, (name, end)
            assert max(max(i, j) for i, j, _ in tables[name]) == U.BITS[name] - 1, name
        assert not addin, addin
        print(f"1) the workbook is what make_usecases.py writes: {len(have)} cells on {len(sheets)} sheets; on each of "
              f"{', '.join(U.SHEETS)} one QAOA formula takes the sheet's cost table, layers, shots and backend")

        # 2. QAOA through the add-in on the cost tables of the sample data
        b = os.path.join(d, "build")
        subprocess.run(["cmake", "-S", EXCEL, "-B", b, "-DCMAKE_BUILD_TYPE=Release"], check=True, capture_output=True)
        p = subprocess.run(["cmake", "--build", b, "--config", "Release"], capture_output=True, text=True)
        assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
        xll, mock = X.find(b, "qnative.xll"), X.find(b, "mock_excel.exe" if WIN else "mock_excel")
        assert xll and mock, os.listdir(b)
        x = X.Excel(mock, xll, {"QARM_SEED": "7", "QARM_CONFIG": ""})
        for name in U.SHEETS:
            x.call("QAOA", [list(r) for r in tables[name]], U.LAYERS, U.SHOTS, "exact")
        results, best, said = {}, {}, []
        for name, got in zip(U.SHEETS, x.run()):
            assert isinstance(got, list) and len(got) == 1 and len(got[0]) == 4, (name, got)
            bits, cost, share, mean = got[0]
            n = U.BITS[name]
            best[name], choices = lowest(tables[name], n)
            assert len(bits) == n and set(bits) <= {"0", "1"} and int(bits, 2) in choices, (name, bits, cost, best[name])
            assert near(cost, best[name]) and near(U.cost(tables[name], int(bits, 2)), cost), (name, cost, best[name])
            assert 0 < share <= 1 and mean >= cost - 1e-9 * max(1.0, abs(cost)), (name, share, mean)
            results[name] = got[0]
            e = U.expected(name, bits)
            if name == "Portfolio":
                assert e["L16"] == U.HOLD and e["L19"] < e["L21"] and e["L18"] < e["L20"], e
                held = ", ".join(a for i, a in enumerate(U.ASSETS) if int(bits, 2) >> i & 1)
                said.append(f"the portfolio of {U.HOLD} assets ({held}: {100 * e['L18']:.1f}% a year at a volatility of "
                            f"{100 * e['L19']:.1f}%; the {U.HOLD} highest returns: {100 * e['L20']:.1f}% at {100 * e['L21']:.1f}%)")
            elif name == "Route":
                assert e["L15"] == "yes" and e["L17"] == "yes" and near(e["L14"], e["L16"]), e
                order = " > ".join(e[f"L{8 + k}"] for k in range(U.STOPS))
                said.append(f"the shortest round of all 24 orders ({order}, {e['L14']:.1f} km)")
            elif name == "Loading":
                assert e["L20"] == e["L24"] and e["L21"] == "yes", e
                said.append(f"loads of {e['L18']} and {e['L19']} kg, the smallest difference of all splits")
            elif name == "Depots":
                assert e["L18"] == 0, e
                said.append(f"{e['L16']} depots for {e['L17']} k EUR a year with every area served")
            elif name == "Timetable":
                assert e["L18"] == e["L24"] and near(cost, e["L18"] - e["L19"]), e
                said.append(f"a timetable on which {e['L18']} of {e['L19']} people miss a course, the fewest")
            else:
                assert e["L20"] == 0, e
                said.append(f"units of {e['L18']} MW for a demand of {U.DEMAND} MW at {e['L21']} EUR an hour")
        print("2) QAOA through the add-in finds on every sheet's cost table a choice of the lowest cost of all: "
              + "; ".join(said))

        # 3. the workbook's own formulas, calculated by LibreOffice
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if not soffice:
            print("3) skipped: no LibreOffice (soffice) to calculate the workbook's formulas")
            print("PASS")
            return
        calc = calculated(soffice, fresh, d, "calculated")
        formulas = 0
        for name in U.SHEETS:
            ws = calc[name]
            for r, (i, j, w) in enumerate(tables[name], 4):
                got = [ws.cell(row=r, column=c).value for c in (18, 19, 20)]
                assert got[0] == i and got[1] == j and near(got[2], w), (name, r, got, (i, j, w))
            formulas += len(tables[name])
            if name == "Route":
                assert near(ws[LOWEST[name]].value, U.expected(name, results[name][0])["L16"]), ws[LOWEST[name]].value
            else:
                assert near(ws[LOWEST.get(name, "L22")].value, best[name]), (name, ws[LOWEST.get(name, "L22")].value, best[name])
        book = openpyxl.load_workbook(fresh)
        for name in U.SHEETS:
            for c, v in zip("KLMN", results[name]):
                book[name][f"{c}4"].value = v
        book["Start"]["B4"].value = "QNative"
        filled = os.path.join(d, "filled.xlsx")
        book.save(filled)
        calc = calculated(soffice, filled, d, "decided")
        errors = [(ws.title, c.coordinate, c.value) for ws in calc for row in ws.iter_rows() for c in row
                  if isinstance(c.value, str) and c.value.startswith(("#", "Err:"))]
        assert not errors, errors[:10]
        decided = 0
        for name in U.SHEETS:
            ws = calc[name]
            for where, v in U.expected(name, results[name][0]).items():
                got = ws[where].value
                assert got == v if isinstance(v, str) else near(got, v), (name, where, got, v)
                decided += 1
            assert ws[FOUND.get(name, "L23")].value == "yes", (name, ws[FOUND.get(name, "L23")].value)
        print(f"3) LibreOffice calculates the workbook's ordinary formulas: the {formulas} rows of the six cost tables and "
              f"the lowest cost of every choice are those of 2; with QAOA's results in their cells no cell holds an "
              f"error, the {decided} cells of the decisions are as expected, and every sheet says that QAOA found the best choice")
    print("PASS")


if __name__ == "__main__":
    main()
