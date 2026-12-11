#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Writes QNative-demo.xlsx, the demo workbook of the Excel add-in (qnative.xll): random numbers, a circuit with a
chart of its outcomes, the hydrogen molecule's energy curve and its minimum by VQE, and a spin chain's dynamics.

    python3 bindings/excel/make_demo.py [OUTPUT.xlsx]

Every result is a formula on the add-in's functions; yellow cells are inputs. tests/test_excel_xll.py runs each
formula of the workbook through the add-in, with the workbook's own cells as arguments. Needs openpyxl."""
import math
import os
import sys

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference, ScatterChart, Series
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula

FONT = "Arial"
TITLE = Font(name=FONT, size=14, bold=True)
TEXT = Font(name=FONT, size=10)
BOLD = Font(name=FONT, size=10, bold=True)
NOTE = Font(name=FONT, size=10, italic=True, color="595959")
INPUT = Font(name=FONT, size=10, color="0000FF")
INPUT_FILL = PatternFill("solid", start_color="FFF2CC")
HEAD_FILL = PatternFill("solid", start_color="D9E1F2")
BACKENDS = '"exact,simulator,ibm,qdmi"'

# H2 at 0.735 Angstrom, STO-3G, parity mapping with two qubits removed by symmetry: examples/qarm/h2_vqe.c
H2 = [("II", -1.052373245772859), ("IZ", 0.39793742484318045), ("ZI", -0.39793742484318045),
      ("ZZ", -0.01128010425623538), ("XX", 0.18093119978423156), ("II", 0.7199689944489797)]
H2_EXACT = -1.137306                              # the lowest eigenvalue of that Hamiltonian

# Six assets: the expected yearly return, the volatility, and the correlations. A portfolio of PICK of them has the
# cost RISK x'Cx - r'x + PENALTY (sum x - PICK)^2, which is small for a high return, a low risk and PICK assets.
ASSETS = (("Bonds", 0.03, 0.04), ("Gold", 0.05, 0.15), ("Tech", 0.12, 0.25), ("Energy", 0.08, 0.20),
          ("Banks", 0.07, 0.18), ("Retail", 0.06, 0.14))
CORRELATION = ((1.0, 0.1, -0.1, 0.0, 0.1, 0.0), (0.1, 1.0, 0.0, 0.2, -0.1, 0.0), (-0.1, 0.0, 1.0, 0.3, 0.5, 0.4),
               (0.0, 0.2, 0.3, 1.0, 0.4, 0.2), (0.1, -0.1, 0.5, 0.4, 1.0, 0.5), (0.0, 0.0, 0.4, 0.2, 0.5, 1.0))
PICK, RISK, PENALTY = 3, 2.0, 1.0


def portfolio_rows():
    """The cost as rows (i, j, w): w x_i x_j, and for i = j: w x_i. The constant PENALTY PICK^2 is left out."""
    n = len(ASSETS)
    cov = [[CORRELATION[i][j] * ASSETS[i][2] * ASSETS[j][2] for j in range(n)] for i in range(n)]
    rows = [(i, i, round(RISK * cov[i][i] - ASSETS[i][1] + PENALTY * (1 - 2 * PICK), 6)) for i in range(n)]
    rows += [(i, j, round(2 * RISK * cov[i][j] + 2 * PENALTY, 6)) for i in range(n) for j in range(i + 1, n)]
    return rows


def put(ws, ref, value, font=TEXT, fill=None, fmt=None, wrap=False):
    c = ws[ref]
    c.value = value
    c.font = font
    if fill:
        c.fill = fill
    if fmt:
        c.number_format = fmt
    if wrap:
        c.alignment = Alignment(wrap_text=True, vertical="top")
    return c


def inp(ws, ref, value, fmt=None):
    return put(ws, ref, value, INPUT, INPUT_FILL, fmt)


def head(ws, row, col, names):
    for i, n in enumerate(names):
        put(ws, ws.cell(row=row, column=col + i).coordinate, n, BOLD, HEAD_FILL)


def array(ws, ref, formula, fmt=None):
    """An array formula over ref (it fills the range in every version of Excel)."""
    first = ref.split(":")[0]
    ws[first] = ArrayFormula(ref, formula)
    for row in ws[ref]:
        for c in row:
            c.font = TEXT
            if fmt:
                c.number_format = fmt


def widths(ws, **w):
    for col, width in w.items():
        ws.column_dimensions[col].width = width


def backend_cell(ws, ref="B3"):
    put(ws, "A3", "Backend", BOLD)
    inp(ws, ref, "exact")
    dv = DataValidation(type="list", formula1=BACKENDS, allow_blank=False)
    ws.add_data_validation(dv)
    dv.add(ref)


def finish(chart, title, x, y, width=16, height=8.5):
    chart.title = title
    chart.x_axis.title = x
    chart.y_axis.title = y
    chart.width, chart.height = width, height
    chart.roundedCorners = False
    chart.legend = None
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.x_axis.crosses = "min"                  # the axes at the left and the bottom, not through the curve
    chart.y_axis.crosses = "min"
    for t in (chart.title, chart.x_axis.title, chart.y_axis.title):
        if t is not None:
            t.overlay = False


def build():
    wb = Workbook()

    # ---------------------------------------------------------------- Start
    ws = wb.active
    ws.title = "Start"
    widths(ws, A=24, B=110)
    put(ws, "A1", "QNative for Excel", TITLE)
    put(ws, "A2", "Quantum computing in worksheet cells. The functions run on libqarm, the QISA runtime, inside the "
                  "add-in qnative.xll.", TEXT)
    put(ws, "A4", "Add-in", BOLD)
    put(ws, "B4", "=QNATIVE()")
    put(ws, "B5", "An error in the cell above means that the add-in is not loaded yet.", NOTE)
    put(ws, "A7", "Load the add-in", BOLD)
    put(ws, "B7", "1. Save qnative.xll on this computer. If it was downloaded: right-click it, Properties, tick "
                  "Unblock, OK.")
    put(ws, "B8", "2. In Excel: File > Options > Add-ins > Manage: Excel Add-ins > Go > Browse, and choose qnative.xll.")
    put(ws, "B9", "3. Press Ctrl+Alt+F9 to calculate this workbook.")
    put(ws, "A11", "The sheets", BOLD)
    for i, (name, what) in enumerate((
            ("Random", "QRAND: random numbers; measured on a quantum computer when the backend is one"),
            ("Circuit", "QCOUNTS: a circuit of gates, measured; a chart of the outcomes"),
            ("Molecule", "QENERGY, QVQE: the energy of the hydrogen molecule, and its lowest value"),
            ("Dynamics", "QEVOLVE: four spins after a field is switched on"),
            ("Portfolio", "QAOA: three of six assets, chosen for a high return and a low risk"))):
        put(ws, f"A{12 + i}", name)
        put(ws, f"B{12 + i}", what)
    put(ws, "A18", "Cells to edit", BOLD)
    inp(ws, "A19", "an input")
    put(ws, "B19", "Yellow cells with blue text are inputs: change them and the results follow.")
    put(ws, "A21", "Backends", BOLD)
    for i, (name, what) in enumerate((
            ("exact", "exact results, computed on this computer (the default)"),
            ("simulator", "measurements sampled on this computer: results have shot noise"),
            ("ibm", "an IBM quantum computer; needs config.json beside qnative.xll (config.example.json shows it)"),
            ("qdmi", "a device behind QDMI (Munich Quantum Software Stack); needs config.json too"))):
        put(ws, f"A{22 + i}", name)
        put(ws, f"B{22 + i}", what)
    put(ws, "B26", "Nothing is sent to a quantum computer unless a Backend cell says ibm or qdmi. Excel waits while "
                   "a job runs.", NOTE)
    put(ws, "A28", "Functions", BOLD)
    for i, f in enumerate(("QNATIVE([backend])", "QRAND([rows], [columns], [backend])",
                           "QCOUNTS(circuit, [shots], [backend], [outcomes])",
                           "QENERGY(hamiltonian, ansatz, parameters, [shots], [backend])",
                           "QVQE(hamiltonian, ansatz, [start], [backend], [iterations])",
                           "QEVOLVE(hamiltonian, observable, times, [initial], [accuracy], [backend])",
                           "QAOA(cost, [layers], [shots], [backend], [iterations])")):
        put(ws, f"B{28 + i}", f)                     # text: no "=" in front

    # ---------------------------------------------------------------- Random
    ws = wb.create_sheet("Random")
    widths(ws, A=24, B=14, C=14, D=14, E=14)
    put(ws, "A1", "Random numbers", TITLE)
    put(ws, "A2", "QRAND gives numbers from 0 to 1. Ctrl+Alt+F9 draws new ones.", TEXT)
    backend_cell(ws)
    put(ws, "A5", "One number", BOLD)
    put(ws, "B5", "=QRAND(1,1,$B$3)", fmt="0.000000")
    put(ws, "A6", "A die (1 to 6)", BOLD)
    put(ws, "B6", "=INT(QRAND(1,1,$B$3)*6)+1", fmt="0")
    put(ws, "A8", "A table of numbers", BOLD)
    array(ws, "B9:E13", "=QRAND(5,4,$B$3)", "0.000000")
    put(ws, "A15", "On exact and simulator these are pseudo-random numbers. With ibm or qdmi each number comes from "
                   "8 bytes measured on qubits in superposition.", NOTE)

    # ---------------------------------------------------------------- Circuit
    ws = wb.create_sheet("Circuit")
    widths(ws, A=24, B=10, C=10, D=4, E=12, F=10, G=10)
    put(ws, "A1", "A circuit: three entangled qubits (a GHZ state)", TITLE)
    put(ws, "A2", "Each row is a gate. h puts qubit 0 in superposition, cx copies it onto the next qubit. Measured, "
                  "the three qubits always agree.", TEXT)
    backend_cell(ws)
    put(ws, "A4", "Shots", BOLD)
    inp(ws, "B4", 1000, "0")
    head(ws, 6, 1, ("Gate", "Qubit", "Qubit"))
    gates = (("h", 0, None), ("cx", 0, 1), ("cx", 1, 2), (None, None, None), (None, None, None))
    for r, g in enumerate(gates):
        for c, v in enumerate(g):
            inp(ws, ws.cell(row=7 + r, column=1 + c).coordinate, v)
    put(ws, "A12", "Add gates in the empty rows.", NOTE)
    head(ws, 6, 5, ("Outcome", "Count", "Share"))
    for i in range(8):
        put(ws, f"E{7 + i}", format(i, "03b"))
        put(ws, f"G{7 + i}", f"=IF(SUM($F$7:$F$14)=0,0,F{7 + i}/SUM($F$7:$F$14))", fmt="0.0%")
    array(ws, "F7:F14", "=QCOUNTS($A$7:$C$11,$B$4,$B$3,$E$7:$E$14)", "0")
    put(ws, "A14", "Gates: x y z h s sdg t tdg sx (a qubit); rx ry rz (a qubit, an angle such as pi/2); "
                   "cx cz swap (two qubits); ccx (three).", NOTE)
    put(ws, "A15", "The last character of an outcome is qubit 0.", NOTE)
    put(ws, "A17", "The same circuit as text", BOLD)
    head(ws, 18, 1, ("Outcome", "Count"))
    array(ws, "A19:B20", '=QCOUNTS("h 0; cx 0 1; cx 1 2",$B$4,$B$3)', "0")
    chart = BarChart()
    chart.type = "col"
    chart.add_data(Reference(ws, min_col=6, min_row=7, max_row=14), titles_from_data=False)
    chart.set_categories(Reference(ws, min_col=5, min_row=7, max_row=14))
    finish(chart, "Outcomes of the circuit", "Outcome", "Count")
    ws.add_chart(chart, "I5")

    # ---------------------------------------------------------------- Molecule
    ws = wb.create_sheet("Molecule")
    widths(ws, A=30, B=22, C=14, D=10, E=10, F=20, G=4, H=14, I=14)
    put(ws, "A1", "The hydrogen molecule's energy (VQE)", TITLE)
    put(ws, "A2", "A circuit with one angle, theta, prepares a state of two qubits; QENERGY gives its energy. The "
                  "lowest energy is the molecule's ground state.", TEXT)
    backend_cell(ws)
    head(ws, 5, 1, ("Pauli term", "Coefficient (Ha)"))
    for r, (p, c) in enumerate(H2):
        inp(ws, f"A{6 + r}", p)
        inp(ws, f"B{6 + r}", c, "0.000000")
    head(ws, 5, 4, ("Gate", "Qubit", "Qubit or parameter"))
    for r, g in enumerate((("ry", 0, "p0"), ("x", 1, None), ("cx", 0, 1))):
        for c, v in enumerate(g):
            inp(ws, ws.cell(row=6 + r, column=4 + c).coordinate, v)
    head(ws, 5, 8, ("theta (rad)", "Energy (Ha)"))
    for i in range(33):
        inp(ws, f"H{6 + i}", round(-math.pi + i * math.pi / 16, 4), "0.0000")
    array(ws, "I6:I38", "=QENERGY($A$6:$B$11,$D$6:$F$8,$H$6:$H$38,,$B$3)", "0.000000")
    head(ws, 13, 2, ("Energy (Ha)", "theta (rad)"))
    put(ws, "A14", "Lowest energy found (QVQE)", BOLD)
    array(ws, "B14:C14", "=QVQE($A$6:$B$11,$D$6:$F$8)", "0.000000")
    put(ws, "A15", "Exact ground state (Ha)", BOLD)
    inp(ws, "B15", H2_EXACT, "0.000000")
    put(ws, "A16", "Difference (mHa)", BOLD)
    put(ws, "B16", "=(B14-B15)*1000", fmt="0.000")
    put(ws, "A18", "The Hamiltonian: H2 at 0.735 Angstrom, STO-3G basis, parity mapping with two qubits removed by "
                   "symmetry; the last II term is the nuclear repulsion.", NOTE)
    put(ws, "A19", "Source of the coefficients and of the exact value: examples/qarm/h2_vqe.c in the QNative "
                   "repository (github.com/quantag/cpu-qpu).", NOTE)
    put(ws, "A20", "QVQE runs on the exact backend here. On ibm or qdmi each step of its optimizer is a job, so it "
                   "asks for the number of iterations.", NOTE)
    chart = ScatterChart()
    chart.style = 13
    s = Series(Reference(ws, min_col=9, min_row=6, max_row=38), Reference(ws, min_col=8, min_row=6, max_row=38))
    s.marker.symbol = "none"
    s.smooth = True
    chart.series.append(s)
    finish(chart, "Energy of H2 against theta", "theta (rad)", "Energy (Ha)")
    ws.add_chart(chart, "K5")

    # ---------------------------------------------------------------- Dynamics
    ws = wb.create_sheet("Dynamics")
    widths(ws, A=24, B=14, C=4, D=14, E=14, F=4, G=10, H=16)
    put(ws, "A1", "Four spins after a field is switched on (time evolution)", TITLE)
    put(ws, "A2", "The spins start all up (0000). Neighbours are coupled (the ZZ terms); the field (the X terms) "
                  "turns them. QEVOLVE gives the average magnetization at each time.", TEXT)
    backend_cell(ws)
    put(ws, "A4", "Accuracy", BOLD)
    inp(ws, "B4", 0.001, "0.0000")
    head(ws, 6, 1, ("Hamiltonian term", "Coefficient"))
    terms = [("ZZII", -1), ("IZZI", -1), ("IIZZ", -1), ("XIII", -0.8), ("IXII", -0.8), ("IIXI", -0.8), ("IIIX", -0.8)]
    for r, (p, c) in enumerate(terms):
        inp(ws, f"A{7 + r}", p)
        inp(ws, f"B{7 + r}", c, "0.00")
    head(ws, 6, 4, ("Observable", "Coefficient"))
    for r, p in enumerate(("ZIII", "IZII", "IIZI", "IIIZ")):
        inp(ws, f"D{7 + r}", p)
        inp(ws, f"E{7 + r}", 0.25, "0.00")
    head(ws, 6, 7, ("Time", "Magnetization"))
    for i in range(31):
        inp(ws, f"G{7 + i}", round(0.1 * i, 1), "0.0")
    array(ws, "H7:H37", '=QEVOLVE($A$7:$B$13,$D$7:$E$10,$G$7:$G$37,"0000",$B$4,$B$3)', "0.0000")
    put(ws, "A15", "Each value is within the accuracy of the exact one. A Pauli string's last character is spin 0.", NOTE)
    chart = ScatterChart()
    chart.style = 13
    s = Series(Reference(ws, min_col=8, min_row=7, max_row=37), Reference(ws, min_col=7, min_row=7, max_row=37))
    s.marker.symbol = "none"
    s.smooth = True
    chart.series.append(s)
    finish(chart, "Average magnetization against time", "Time", "Magnetization")
    ws.add_chart(chart, "J5")

    # ---------------------------------------------------------------- Portfolio
    ws = wb.create_sheet("Portfolio")
    widths(ws, A=12, B=12, C=14, D=4, E=14, F=14, G=14, H=14, I=4, J=12, K=14)
    put(ws, "A1", "Three of six assets (QAOA)", TITLE)
    put(ws, "A2", "Each asset is a bit: 1 when it is in the portfolio. The cost of a choice is low for a high return, a "
                  "low risk and exactly three assets. QAOA looks for the bits with the lowest cost.", TEXT)
    backend_cell(ws)
    head(ws, 5, 1, ("Asset i", "Asset j", "Cost w"))
    rows = portfolio_rows()
    for r, (i, j, w) in enumerate(rows):
        inp(ws, f"A{6 + r}", i)
        inp(ws, f"B{6 + r}", j)
        inp(ws, f"C{6 + r}", w, "0.0000")
    last = 5 + len(rows)
    head(ws, 5, 5, ("Bits", "Cost", "Share of shots", "Mean cost"))
    array(ws, "E6:H6", f"=QAOA($A$6:$C${last},,,$B$3)")
    for c, fmt in (("F", "0.0000"), ("G", "0.0%"), ("H", "0.0000")):
        ws[f"{c}6"].number_format = fmt
    head(ws, 8, 5, ("Asset", "Return", "Volatility", "In the portfolio"))
    for i, (name, ret, vol) in enumerate(ASSETS):
        put(ws, f"E{9 + i}", f"{i}: {name}")
        put(ws, f"F{9 + i}", ret, fmt="0%")
        put(ws, f"G{9 + i}", vol, fmt="0%")
        put(ws, f"H{9 + i}", f'=IF(MID($E$6,{len(ASSETS) - i},1)="1","yes","")')     # the last bit is asset 0
    put(ws, "E16", "A row (i, i, w) is the cost of holding asset i; a row (i, j, w) is the extra cost of holding both.", NOTE)
    put(ws, "E17", f"Here w(i, i) = {RISK:g} variance - return - {PENALTY * (2 * PICK - 1):g} and w(i, j) = {2 * RISK:g} "
                   f"covariance + {2 * PENALTY:g}: the cost {RISK:g} risk - return + {PENALTY:g} (count - {PICK})^2, without its constant.", NOTE)
    put(ws, "E18", "QAOA is a heuristic: the bits are the best it measured. With these costs they are the best of "
                   "all 64 choices. Change a cost, and the choice follows.", NOTE)
    put(ws, "E19", "On ibm or qdmi the circuit's angles are found on this computer and one job measures the circuit.", NOTE)

    wb.calculation.fullCalcOnLoad = True          # Excel calculates everything when it opens the file
    return wb


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "QNative-demo.xlsx")
    build().save(out)
    print(out)
