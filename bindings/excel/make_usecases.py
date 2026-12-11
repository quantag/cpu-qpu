#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Writes examples/excel/QNative-usecases.xlsx: six business questions answered by the QAOA function of the Excel
add-in (qnative.xll): a portfolio, a delivery round, the loads of two vans, depot sites, a timetable, power units.

    python3 bindings/excel/make_usecases.py [OUTPUT.xlsx]

A sheet holds the data (yellow cells, samples invented here), the cost table (bit i, bit j, cost w) that ordinary
formulas compute from the data, the QAOA formula on that table, the decision its bits mean, and every choice with
its cost (for the round: every order) to check QAOA against. The functions *_rows give the cost tables of the
sample data as the sheets' formulas compute them, and expected(sheet, bits) the cells of a decision;
tests/test_excel_usecases.py compares both with the workbook. Needs openpyxl."""
import itertools
import math
import os
import sys
import textwrap

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference, ScatterChart, Series
from openpyxl.chart.legend import Legend
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.properties import PageSetupProperties

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_demo import BOLD, NOTE, TEXT, TITLE, array, backend_cell, finish, head, inp, put, widths  # noqa: E402

LAYERS, SHOTS = 3, 1000
YES = '"yes";;'                                   # a number format: 1 reads yes, 0 reads nothing

# Portfolio: two years of monthly returns of eight assets
ASSETS = ("Gov bonds", "Corp bonds", "Gold", "Real estate", "US equity", "EU equity", "EM equity", "Tech")
RETURNS = (
    (0.012, -0.007, 0.045, 0.006, 0.009, 0.081, 0.047, 0.029),
    (0.010, 0.004, 0.031, -0.009, 0.022, 0.014, 0.012, 0.000),
    (0.000, 0.001, -0.001, -0.001, -0.070, -0.036, -0.024, -0.030),
    (-0.001, -0.021, -0.007, -0.058, -0.053, 0.027, -0.092, 0.015),
    (-0.001, 0.009, 0.029, 0.045, 0.016, -0.002, 0.025, 0.001),
    (-0.005, 0.017, -0.055, -0.020, -0.018, -0.066, 0.114, -0.082),
    (-0.002, 0.023, -0.059, 0.040, -0.016, -0.003, -0.004, 0.038),
    (0.001, 0.007, 0.075, -0.067, 0.038, 0.014, -0.033, -0.023),
    (0.015, 0.006, 0.003, 0.001, -0.003, -0.009, -0.020, 0.091),
    (-0.026, 0.001, 0.005, 0.006, -0.039, -0.047, -0.032, -0.036),
    (-0.001, 0.027, 0.029, -0.020, 0.082, 0.026, -0.008, -0.050),
    (-0.005, -0.009, -0.035, 0.000, 0.060, 0.003, -0.011, 0.071),
    (0.008, 0.018, 0.004, 0.009, 0.016, -0.029, 0.067, 0.090),
    (0.000, 0.001, -0.017, -0.009, 0.006, -0.015, 0.026, -0.034),
    (0.002, -0.010, -0.070, 0.015, 0.061, -0.007, 0.031, 0.020),
    (-0.006, 0.016, 0.000, 0.044, 0.033, 0.020, 0.003, 0.031),
    (0.007, 0.006, -0.014, 0.021, 0.042, -0.002, 0.007, -0.006),
    (0.005, -0.007, 0.023, 0.006, 0.011, 0.077, 0.106, 0.038),
    (0.006, -0.004, 0.006, 0.032, -0.043, 0.024, 0.071, 0.052),
    (0.005, -0.008, 0.030, 0.017, -0.011, -0.053, -0.046, -0.010),
    (0.006, 0.009, 0.000, 0.073, -0.005, 0.063, -0.086, -0.122),
    (0.006, 0.001, 0.008, -0.034, 0.019, 0.000, 0.069, 0.118),
    (0.005, -0.005, -0.005, 0.016, 0.007, 0.057, 0.002, 0.112),
    (0.011, -0.006, 0.068, 0.007, 0.004, 0.011, -0.032, -0.073),
)
HOLD, RISK = 3, 3.0

# Route: a depot and four stops, km east and north of the depot
PLACES = (("Depot", 0.0, 0.0), ("Bakery", 4.0, 7.0), ("Pharmacy", 9.0, 3.0), ("School", 6.0, -4.0), ("Garage", -3.0, 5.0))
STOPS = len(PLACES) - 1

# Loading: ten consignments for two vans, kg
WEIGHTS = (420, 360, 310, 290, 240, 220, 180, 150, 110, 70)
CAPACITY = 1200

# Depots: the yearly cost of eight sites, k EUR, and for each customer area the two sites that can serve it
SITES = (("North", 52), ("East", 47), ("Harbour", 61), ("Airport", 38), ("Centre", 44), ("South", 58), ("West", 41),
         ("Ring road", 49))
AREAS = ((0, 1), (0, 3), (1, 2), (1, 4), (2, 5), (3, 4), (3, 6), (4, 5), (4, 7), (5, 7), (6, 7), (2, 4), (0, 6), (1, 3))

# Timetable: ten courses, and the people booked on two of them
COURSES = ("Safety", "First aid", "Forklift", "Quality", "Lean", "Sales", "Negotiation", "Data protection",
           "Leadership", "Onboarding")
BOTH = ((0, 1, 9), (0, 6, 2), (0, 9, 5), (1, 4, 1), (1, 7, 4), (1, 8, 2), (2, 4, 1), (2, 7, 2), (2, 8, 7), (3, 5, 4),
        (3, 7, 2), (3, 8, 5), (3, 9, 1), (4, 7, 8), (5, 7, 7), (6, 8, 7), (7, 8, 7), (7, 9, 1))
PAIR_ROWS = 20                                    # the rows of the table of pairs: two are free

# Power: the capacity of ten units, MW, and their cost when on, EUR an hour
UNITS = (("Unit A", 400, 9200), ("Unit B", 300, 7500), ("Unit C", 250, 6900), ("Unit D", 200, 6100),
         ("Unit E", 150, 5100), ("Unit F", 120, 4500), ("Unit G", 90, 3900), ("Unit H", 60, 2900),
         ("Unit I", 50, 2600), ("Unit J", 40, 2300))
DEMAND = 740

SHEETS = ("Portfolio", "Route", "Loading", "Depots", "Timetable", "Power")
BITS = {"Portfolio": len(ASSETS), "Route": STOPS * STOPS, "Loading": len(WEIGHTS), "Depots": len(SITES),
        "Timetable": len(COURSES), "Power": len(UNITS)}


# ------------------------------------------------------------------ the sample data's numbers, as the sheets compute them
def portfolio_stats():
    """(return per year, covariance per year) of the assets, from RETURNS"""
    n, m = len(ASSETS), len(RETURNS)
    mean = [sum(r[i] for r in RETURNS) / m for i in range(n)]
    cov = [[12 * sum((r[i] - mean[i]) * (r[j] - mean[j]) for r in RETURNS) / (m - 1) for j in range(n)] for i in range(n)]
    return [12 * x for x in mean], cov


def portfolio_penalty():
    ret, cov = portfolio_stats()
    return max(ret) + RISK * HOLD * max(cov[i][i] for i in range(len(ASSETS)))


def portfolio_rows():
    """RISK x'Cx - r'x + penalty (sum x - HOLD)^2 as rows (i, j, w), without its constant"""
    n, p = len(ASSETS), portfolio_penalty()
    ret, cov = portfolio_stats()
    return [(i, i, RISK * cov[i][i] - ret[i] + p * (1 - 2 * HOLD)) for i in range(n)] + \
           [(i, j, 2 * RISK * cov[i][j] + 2 * p) for i in range(n) for j in range(i + 1, n)]


def distances():
    return [[math.sqrt((a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) for b in PLACES] for a in PLACES]


def route_penalty():
    return 1.5 * max(max(row) for row in distances())


def route_terms():
    """[(i, j, kind, s, t, p, q)]: the rows of the round's cost. Bit STOPS s + p is 1 when stop s is visit p."""
    b = lambda s, p: STOPS * s + p
    last = STOPS - 1
    rows = [(b(s, p), b(s, p), "visit", s, s, p, p) for s in range(STOPS) for p in range(STOPS)]
    rows += [(b(s, p), b(s, q), "twice", s, s, p, q) for s in range(STOPS) for p in range(STOPS) for q in range(p + 1, STOPS)]
    rows += [(b(s, p), b(t, p), "two", s, t, p, p) for p in range(STOPS) for s in range(STOPS) for t in range(s + 1, STOPS)]
    rows += [(b(s, p), b(t, p + 1), "leg", s, t, p, p + 1) for p in range(last) for s in range(STOPS) for t in range(STOPS) if s != t]
    return rows


def route_rows():
    d, a, last = distances(), route_penalty(), STOPS - 1
    rows = []
    for i, j, kind, s, t, p, q in route_terms():
        if kind == "visit":
            w = -2 * a + (d[0][s + 1] if p == 0 else 0) + (d[s + 1][0] if p == last else 0)
        else:
            w = d[s + 1][t + 1] if kind == "leg" else 2 * a
        rows.append((i, j, w))
    return rows


def loading_rows():
    """(load of van A - load of van B)^2 without its constant"""
    n, total = len(WEIGHTS), sum(WEIGHTS)
    return [(i, i, 4 * WEIGHTS[i] * (WEIGHTS[i] - total)) for i in range(n)] + \
           [(i, j, 8 * WEIGHTS[i] * WEIGHTS[j]) for i in range(n) for j in range(i + 1, n)]


def depots_penalty():
    return 1.5 * max(c for _, c in SITES)


def depots_rows():
    """the cost of the open sites + penalty for each area with neither of its sites open, without its constant"""
    p = depots_penalty()
    return [(k, k, c - p * sum((a == k) + (b == k) for a, b in AREAS)) for k, (_, c) in enumerate(SITES)] + \
           [(a, b, p) for a, b in AREAS]


def timetable_rows():
    """the people with two courses on one day, without its constant"""
    pairs = list(BOTH) + [(0, 0, 0)] * (PAIR_ROWS - len(BOTH))
    return [(k, k, -sum(w for a, b, w in BOTH if a == k) - sum(w for a, b, w in BOTH if b == k)) for k in range(len(COURSES))] + \
           [(a, b, 2 * w) for a, b, w in pairs]


def power_penalty():
    return 2 * max(c for _, _, c in UNITS) / min(mw for _, mw, _ in UNITS) ** 2


def power_rows():
    """the cost of the units that are on + penalty (their capacity - DEMAND)^2, without its constant"""
    n, p = len(UNITS), power_penalty()
    return [(i, i, UNITS[i][2] + p * UNITS[i][1] * (UNITS[i][1] - 2 * DEMAND)) for i in range(n)] + \
           [(i, j, 2 * p * UNITS[i][1] * UNITS[j][1]) for i in range(n) for j in range(i + 1, n)]


ROWS = {"Portfolio": portfolio_rows, "Route": route_rows, "Loading": loading_rows, "Depots": depots_rows,
        "Timetable": timetable_rows, "Power": power_rows}


def cost(rows, x):
    return sum(w for i, j, w in rows if x >> i & 1 and x >> j & 1)


def expected(sheet, bits):
    """{cell: value} of the sheet's decision when QAOA gives these bits (the last character is bit 0)"""
    x = int(bits, 2)
    on = [x >> i & 1 for i in range(BITS[sheet])]
    if sheet == "Portfolio":
        ret, cov = portfolio_stats()
        k = sum(on)
        w = [v / k if k else 0 for v in on]
        vol = lambda v: math.sqrt(sum(v[i] * v[j] * cov[i][j] for i in range(len(v)) for j in range(len(v))))
        top = [1 / HOLD if r >= sorted(ret)[-HOLD] else 0 for r in ret]            # the assets of the highest returns
        return {"L16": k, "L17": "yes" if k == HOLD else "no: raise the penalty",
                "L18": sum(a * b for a, b in zip(w, ret)), "L19": vol(w),
                "L20": sum(a * b for a, b in zip(top, ret)), "L21": vol(top)}
    if sheet == "Route":
        d = distances()
        grid = [[on[STOPS * s + p] for p in range(STOPS)] for s in range(STOPS)]
        valid = all(sum(r) == 1 for r in grid) and all(sum(r[p] for r in grid) == 1 for p in range(STOPS))
        order = [next((s + 1 for s in range(STOPS) if grid[s][p]), 0) for p in range(STOPS)]
        path = [0] + order + [0]
        length = sum(d[a][b] for a, b in zip(path, path[1:])) if valid else None
        best = min(sum(d[a][b] for a, b in zip((0,) + o + (0,), o + (0,))) for o in itertools.permutations(range(1, STOPS + 1)))
        out = {"L15": "yes" if valid else "no: raise the penalty", "L16": best}
        if valid:
            out.update({"L14": length, "L17": "yes" if length <= best + 1e-9 else "no"})
            out.update({f"L{8 + p}": PLACES[order[p]][0] for p in range(STOPS)})
        return out
    if sheet == "Loading":
        a = sum(w for w, v in zip(WEIGHTS, on) if v)
        b = sum(WEIGHTS) - a
        least = min(abs(sum(WEIGHTS) - 2 * sum(w for i, w in enumerate(WEIGHTS) if y >> i & 1)) for y in range(1 << len(WEIGHTS)))
        return {"L18": a, "L19": b, "L20": abs(a - b), "L21": "yes" if max(a, b) <= CAPACITY else "no", "L24": least}
    if sheet == "Depots":
        missed = sum(1 for a, b in AREAS if not on[a] and not on[b])
        return {"L16": sum(on), "L17": sum(c for (_, c), v in zip(SITES, on) if v), "L18": missed}
    if sheet == "Timetable":
        miss = lambda y: sum(w for a, b, w in BOTH if (y >> a & 1) == (y >> b & 1))
        return {"L18": miss(x), "L19": sum(w for _, _, w in BOTH), "L20": on.count(0), "L21": on.count(1),
                "L24": min(miss(y) for y in range(1 << len(COURSES)))}
    mw = sum(u[1] for u, v in zip(UNITS, on) if v)
    return {"L18": mw, "L19": DEMAND, "L20": mw - DEMAND, "L21": sum(u[2] for u, v in zip(UNITS, on) if v)}


# ------------------------------------------------------------------ the parts every sheet has
def sheet(wb, name, title, text):
    ws = wb.create_sheet(name)
    widths(ws, K=36, L=15, M=15, N=15, O=17, P=19, Q=3, R=7, S=7, T=15, U=62, V=3, W=18, X=15)
    put(ws, "A1", title, TITLE)
    put(ws, "A2", text)
    backend_cell(ws)
    put(ws, "A4", "Layers", BOLD)
    inp(ws, "B4", LAYERS, "0")
    put(ws, "A5", "Shots", BOLD)
    inp(ws, "B5", SHOTS, "0")
    return ws


def cost_table(ws, rows, fmt):
    """The rows (i, j, w, what the row charges) from R4 on; w is a formula. Gives the last row."""
    head(ws, 3, 18, ("Bit i", "Bit j", "Cost w", "What the row charges"))
    right(ws, "R3:T3")
    for r, (i, j, w, what) in enumerate(rows, 4):
        put(ws, f"R{r}", i, fmt="0")
        put(ws, f"S{r}", j, fmt="0")
        put(ws, f"T{r}", w, fmt=fmt)
        put(ws, f"U{r}", what, NOTE)
    return 3 + len(rows)


def result(ws, last, fmt):
    """QAOA on the cost table: its bits, their cost, their share of the shots, the mean cost of the shots"""
    head(ws, 3, 11, ("Bits", "Cost", "Share of shots", "Mean cost"))
    array(ws, "K4:N4", f"=QAOA($R$4:$T${last},$B$4,$B$5,$B$3)")
    right(ws, "L3:N3")
    for c, f in (("L", fmt), ("M", "0.0%"), ("N", fmt)):
        ws[f"{c}4"].number_format = f


def bit(n, i):
    """1 when bit i of QAOA's bits is 1: the last character is bit 0"""
    return f'IF(MID($K$4,{n - i},1)="1",1,0)'


def every_choice(ws, n, last, fmt):
    """Every choice of n bits with its cost by the table. Gives the range of the costs."""
    head(ws, 3, 23, ("Choice", "Cost"))
    right(ws, "X3")
    for x in range(1 << n):
        r = 4 + x
        put(ws, f"W{r}", format(x, f"0{n}b"))
        put(ws, f"X{r}", f'=SUMPRODUCT($T$4:$T${last},--(MID($W{r},{n}-$R$4:$R${last},1)="1"),'
                         f'--(MID($W{r},{n}-$S$4:$S${last},1)="1"))', fmt=fmt)
    return f"$X$4:$X${3 + (1 << n)}"


def found(ws, row, n, costs, fmt):
    put(ws, f"K{row}", f"Lowest cost of all {1 << n} choices", BOLD)
    put(ws, f"L{row}", f"=MIN({costs})", fmt=fmt)
    put(ws, f"K{row + 1}", "QAOA found it", BOLD)
    put(ws, f"L{row + 1}", f'=IF($L$4<=L{row}+0.000000001*MAX(1,ABS(L{row})),"yes","no")')
    right(ws, f"L{row + 1}")


def wrapped(ws, ref, text, chars=125):
    """Text that wraps in its cell; the row is as high as its lines need."""
    put(ws, ref, text, wrap=True)
    ws.row_dimensions[ws[ref].row].height = 13.5 * math.ceil(len(text) / chars)


def notes(ws, row, lines, last=0):
    """Notes under the decision, in lines that end before the cost table, and the page: the data and the decision,
    down to the row last at least, print on one sheet of paper."""
    lines = [part for line in lines for part in textwrap.wrap(line, 125)]
    for i, line in enumerate(lines):
        put(ws, f"K{row + i}", line, NOTE)
    page(ws, f"A1:P{max(last, row + len(lines) - 1, max(c.row for c in ws['A'] if c.value is not None))}")


def page(ws, area):
    ws.print_area = area
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = ws.page_setup.fitToHeight = 1


def bit_number(ws, ref, i):
    put(ws, ref, i, fmt="0").alignment = Alignment(horizontal="left")


def right(ws, *refs):
    """Headings of columns of numbers, and words in a column of numbers, at the right like the numbers"""
    for ref in refs:
        cells = ws[ref]
        for c in ([cells] if not isinstance(cells, tuple) else [c for row in cells for c in (row if isinstance(row, tuple) else (row,))]):
            c.alignment = Alignment(horizontal="right")


def col(c):
    return get_column_letter(c)


# ------------------------------------------------------------------ the workbook
def start(wb):
    ws = wb.active
    ws.title = "Start"
    widths(ws, A=24, B=130)
    put(ws, "A1", "QNative use cases: decisions as costs, solved with QAOA", TITLE)
    put(ws, "A2", "Six business questions, each on its own sheet: the data, the decision QAOA finds, and the cost table "
                  "between them. QAOA runs on libqarm inside the add-in qnative.xll.")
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
            ("Portfolio", "Finance: which three of eight assets to hold, from two years of monthly returns"),
            ("Route", "Logistics: the shortest round from a depot through four stops"),
            ("Loading", "Logistics: ten consignments on two vans, the loads as equal as they can be"),
            ("Depots", "Supply chain: which depot sites to open, so that every customer area has one, at the lowest cost"),
            ("Timetable", "Planning: ten courses on two days, so that few people have two courses on one day"),
            ("Power", "Energy: which units to run to meet the demand at the lowest cost"),
            ("Recipes", "How wishes become rows of a cost table, for a problem of your own"))):
        put(ws, f"A{12 + i}", name)
        put(ws, f"B{12 + i}", what)
    put(ws, "A20", "Cells to edit", BOLD)
    inp(ws, "A21", "an input")
    put(ws, "B21", "Yellow cells with blue text are inputs: change them and the results follow. The data are samples, "
                   "invented for this workbook.")
    put(ws, "A23", "A sheet, left to right", BOLD)
    for i, line in enumerate((
            "1. The data, and the settings of QAOA.",
            "2. The decision: the bits QAOA gives, and what they mean in the terms of the question.",
            "3. The cost table (bit i, bit j, cost w), which ordinary formulas compute from the data. A bit is a yes or a "
            "no; QAOA looks for the bits with the lowest cost.",
            "4. Every choice with its cost (on Route: every order of the stops), by ordinary formulas: the check that "
            "QAOA found the best one.")):
        wrapped(ws, f"B{23 + i}", line)
    put(ws, "A28", "What to expect", BOLD)
    for i, line in enumerate((
            "QAOA is a heuristic. Its answer is the best choice among the shots it measured: often the best of all, not always.",
            "Problems of this size are solved faster, and with certainty, by trying every choice, as part 4 does. The sheets "
            "show how a question becomes a cost that a quantum computer works on; they do not show an advantage over "
            "classical solvers.",
            "A bit is a qubit. This computer simulates up to 20 of them, and the time doubles with each: about 0.4 s for 12 "
            "bits, 5 s for 16, 35 s for 18. The Route sheet has 16 bits and takes some seconds whenever its data change.",
            "With ibm or qdmi in a Backend cell the angles of the circuit are found on this computer, and one job measures "
            "the circuit on the quantum computer. Nothing is sent unless a Backend cell says ibm or qdmi.",
            "QNative-demo.xlsx shows the other functions of the add-in.")):
        wrapped(ws, f"B{28 + i}", line)
    page(ws, "A1:B32")


def portfolio(wb):
    n, months = len(ASSETS), len(RETURNS)
    ws = sheet(wb, "Portfolio", "Portfolio: which assets to hold",
               "A bit for each asset: 1 when it is held. The cost of a choice is low for a high return, a low risk and "
               "as many assets as asked for; all held assets have the same weight.")
    widths(ws, A=22, **{col(2 + i): 12 for i in range(n)})
    put(ws, "A6", "Assets to hold", BOLD)
    inp(ws, "B6", HOLD, "0")
    put(ws, "A7", "Risk aversion", BOLD)
    inp(ws, "B7", RISK, "0.0")
    put(ws, "A8", "Penalty", BOLD)
    d0, d1 = 12, 11 + months                      # the rows of the returns
    r_ret, r_vol, c0 = d1 + 2, d1 + 3, d1 + 7     # the rows of the yearly return and volatility; the covariance's first
    first, last = col(2), col(1 + n)
    inp(ws, "B8", f"=MAX({first}{r_ret}:{last}{r_ret})+B7*B6*MAX({first}{r_vol}:{last}{r_vol})^2", "0.00")
    put(ws, "A10", "Monthly returns (sample data, invented: type your own over them)", BOLD)
    head(ws, 11, 1, ("Month",))
    for i, name in enumerate(ASSETS):
        inp(ws, f"{col(2 + i)}11", name)
    for m, row in enumerate(RETURNS):
        put(ws, f"A{d0 + m}", m + 1, fmt="0")
        for i, v in enumerate(row):
            inp(ws, f"{col(2 + i)}{d0 + m}", v, "0.0%")
    put(ws, f"A{r_ret}", "Return per year", BOLD)
    put(ws, f"A{r_vol}", "Volatility per year", BOLD)
    data = lambda i: f"{col(2 + i)}${d0}:{col(2 + i)}${d1}"
    for i in range(n):
        put(ws, f"{col(2 + i)}{r_ret}", f"=12*AVERAGE({data(i)})", fmt="0.0%")
        put(ws, f"{col(2 + i)}{r_vol}", f"=SQRT(12)*STDEV({data(i)})", fmt="0.0%")
    put(ws, f"A{c0 - 2}", "Covariance per year", BOLD)
    head(ws, c0 - 1, 1, [""] + [f"={col(2 + i)}$11" for i in range(n)])
    for i in range(n):
        put(ws, f"A{c0 + i}", f"={col(2 + i)}$11", BOLD)
        for j in range(n):
            put(ws, f"{col(2 + j)}{c0 + i}", f"=12*COVAR(${data(i)},${data(j)})*COUNT(${data(i)})/(COUNT(${data(i)})-1)",
                fmt="0.0000")
    cov = lambda i, j: f"${col(2 + j)}${c0 + i}"
    ret = lambda i: f"${col(2 + i)}${r_ret}"

    rows = [(i, i, f"=$B$7*{cov(i, i)}-{ret(i)}+$B$8*(1-2*$B$6)",
             f"Asset {i} held: risk aversion x its variance - its return - penalty x (2 x assets to hold - 1)") for i in range(n)]
    rows += [(i, j, f"=2*$B$7*{cov(i, j)}+2*$B$8",
              f"Assets {i} and {j} both held: 2 x risk aversion x their covariance + 2 x penalty")
             for i in range(n) for j in range(i + 1, n)]
    end = cost_table(ws, rows, "0.0000")
    result(ws, end, "0.0000")

    head(ws, 6, 11, ("Asset", "Bit", "Held", "Weight", "Return per year", "Volatility per year"))
    right(ws, "L6:P6", "L17", f"{first}11:{last}11", f"{first}{c0 - 1}:{last}{c0 - 1}")
    for i in range(n):
        r = 7 + i
        put(ws, f"K{r}", f"={col(2 + i)}$11")
        put(ws, f"L{r}", i, fmt="0")
        put(ws, f"M{r}", "=" + bit(n, i), fmt=YES)
        put(ws, f"N{r}", f"=IF($L$16=0,0,M{r}/$L$16)", fmt="0%;;")
        put(ws, f"O{r}", f"={col(2 + i)}${r_ret}", fmt="0.0%")
        put(ws, f"P{r}", f"={col(2 + i)}${r_vol}", fmt="0.0%")
    t0, t1 = 7, 6 + n
    put(ws, "K16", "Assets held", BOLD)
    put(ws, "L16", f"=SUM(M{t0}:M{t1})", fmt="0")
    put(ws, "K17", "As many as asked for", BOLD)
    put(ws, "L17", '=IF(L16=$B$6,"yes","no: raise the penalty")')
    put(ws, "K18", "Return per year", BOLD)
    put(ws, "L18", f"=SUMPRODUCT(N{t0}:N{t1},O{t0}:O{t1})", fmt="0.0%")
    put(ws, "K19", "Volatility per year", BOLD)
    put(ws, "L19", f"=SQRT(SUMPRODUCT(MMULT(${first}${c0}:${last}${c0 + n - 1},N{t0}:N{t1}),N{t0}:N{t1}))", fmt="0.0%")
    top = f"--(O{t0}:O{t1}>=LARGE(O{t0}:O{t1},$B$6))"          # 1 for the assets of the highest returns, as many as asked for
    put(ws, "K20", "The highest returns instead: return", BOLD)
    put(ws, "L20", f"=SUMPRODUCT({top},O{t0}:O{t1})/SUMPRODUCT({top})", fmt="0.0%")
    put(ws, "K21", "The highest returns instead: volatility", BOLD)
    put(ws, "L21", f"=SQRT(SUMPRODUCT(MMULT(${first}${c0}:${last}${c0 + n - 1},{top}),{top}))/SUMPRODUCT({top})", fmt="0.0%")
    found(ws, 22, n, every_choice(ws, n, end, "0.0000"), "0.0000")

    chart = ScatterChart()
    chart.style = 13
    for title, x, y, color in (("An asset", (16, t0, t1), (15, t0, t1), "A6A6A6"),
                               ("The portfolio", (12, 19, 19), (12, 18, 18), "1F4E79"),
                               ("The highest returns", (12, 21, 21), (12, 20, 20), "ED7D31")):
        s = Series(Reference(ws, min_col=y[0], min_row=y[1], max_row=y[2]),
                   Reference(ws, min_col=x[0], min_row=x[1], max_row=x[2]), title=title)
        s.marker.symbol = "circle"
        s.marker.size = 9 if x[0] == 12 else 6
        s.marker.graphicalProperties.solidFill = s.marker.graphicalProperties.line.solidFill = color
        s.graphicalProperties.line.noFill = True
        chart.series.append(s)
    finish(chart, "Return against risk", "Volatility per year", "Return per year", height=9)
    chart.legend = Legend()
    chart.legend.position = "b"
    chart.legend.overlay = False
    chart.x_axis.number_format = chart.y_axis.number_format = "0%"
    ws.add_chart(chart, "K26")
    notes(ws, 45, (
        "The cost: risk aversion x (the variances and covariances of the held assets, added up) - their returns "
        "+ penalty x (assets held - assets to hold)^2, without its constant.",
        "The penalty in B8 is a formula: the largest return + risk aversion x assets to hold x the largest variance. "
        "Type a number over it to set your own.",
        "The returns are invented. Paste your own months over them: the yearly numbers, the cost table and the choice follow.",
        "The highest returns instead: the portfolio of as many assets, chosen by their returns alone. It earns more and swings more."))


def route(wb):
    s_n, n = STOPS, STOPS * STOPS
    letters = "ABCD"[:s_n]
    ws = sheet(wb, "Route", "Route: the shortest round through four stops",
               "A van leaves the depot, visits every stop once and returns. A bit for each stop and each visit: 1 when "
               "that stop is that visit. The cost of a round is its length.")
    widths(ws, A=22, B=14, C=12, D=12, E=12, F=12, W=44, X=7, Y=7, Z=7, AA=7, AB=10)
    put(ws, "A6", "Penalty", BOLD)
    p0, m0 = 10, 18                               # the first row of the places, and of the distances
    mc = lambda a, b: f"${col(2 + b)}${m0 + a}"   # the distance from place a to place b
    inp(ws, "B6", f"=1.5*MAX($B${m0}:${col(2 + s_n)}${m0 + s_n})", "0.0")
    put(ws, "A8", "Places (sample data, invented): km east and north of the depot", BOLD)
    head(ws, 9, 1, ("Place", "Name", "East, km", "North, km"))
    right(ws, "C9:D9", f"B{m0 - 1}:{col(2 + s_n)}{m0 - 1}")
    for k, (name, x, y) in enumerate(PLACES):
        put(ws, f"A{p0 + k}", "Depot" if k == 0 else f"Stop {letters[k - 1]}")
        inp(ws, f"B{p0 + k}", name)
        inp(ws, f"C{p0 + k}", x, "0.0")
        inp(ws, f"D{p0 + k}", y, "0.0")
    put(ws, f"A{m0 - 2}", "Distances, km: straight lines (type road distances or minutes over them if you have them)", BOLD)
    head(ws, m0 - 1, 1, ["from / to"] + [f"=$B${p0 + k}" for k in range(s_n + 1)])
    for a in range(s_n + 1):
        put(ws, f"A{m0 + a}", f"=$B${p0 + a}", BOLD)
        for b in range(s_n + 1):
            put(ws, f"{col(2 + b)}{m0 + a}",
                f"=SQRT(($C${p0 + a}-$C${p0 + b})^2+($D${p0 + a}-$D${p0 + b})^2)", fmt="0.0")

    nth = ("1st", "2nd", "3rd", "4th")
    rows = []
    for i, j, kind, s, t, p, q in route_terms():
        if kind == "visit":
            w = "=-2*$B$6" + (f"+{mc(0, s + 1)}" if p == 0 else "") + (f"+{mc(s + 1, 0)}" if p == s_n - 1 else "")
            what = f"Stop {letters[s]} as the {nth[p]} visit: - 2 x penalty" + \
                   (", + the leg from the depot" if p == 0 else "") + (", + the leg back to the depot" if p == s_n - 1 else "")
        elif kind == "twice":
            w, what = "=2*$B$6", f"Stop {letters[s]} as the {nth[p]} and as the {nth[q]} visit: 2 x penalty"
        elif kind == "two":
            w, what = "=2*$B$6", f"Stops {letters[s]} and {letters[t]} both as the {nth[p]} visit: 2 x penalty"
        else:
            w, what = f"={mc(s + 1, t + 1)}", f"Stop {letters[s]} as the {nth[p]} visit and {letters[t]} as the {nth[q]}: the leg between them"
        rows.append((i, j, w, what))
    end = cost_table(ws, rows, "0.0")
    result(ws, end, "0.0")

    g0 = 20                                       # the bits as a table: a row for each stop, a column for each visit
    head(ws, g0 - 1, 11, ["Stop"] + [f"{v} visit" for v in nth[:s_n]] + ["Times"])
    for s in range(s_n):
        put(ws, f"K{g0 + s}", f"=$B${p0 + 1 + s}")
        for p in range(s_n):
            put(ws, f"{col(12 + p)}{g0 + s}", "=" + bit(n, s_n * s + p), fmt="0")
        put(ws, f"{col(12 + s_n)}{g0 + s}", f"=SUM(L{g0 + s}:{col(11 + s_n)}{g0 + s})", fmt="0")
    put(ws, f"K{g0 + s_n}", "Stops in the visit", BOLD)
    for p in range(s_n):
        c = col(12 + p)
        put(ws, f"{c}{g0 + s_n}", f"=SUM({c}{g0}:{c}{g0 + s_n - 1})", fmt="0")

    head(ws, 6, 11, ("Visit", "Place", "Leg, km", "East, km", "North, km", "Place no."))
    right(ws, "M6:P6", f"L{g0 - 1}:P{g0 - 1}", "L15", "L17", "X3:AB3")
    v0 = 7                                        # the round: the depot, the visits, the depot
    for k in range(s_n + 2):
        r = v0 + k
        inner = 0 < k <= s_n
        put(ws, f"K{r}", nth[k - 1] if inner else ("Start" if k == 0 else "Back"))
        if inner:
            c = col(11 + k)
            put(ws, f"P{r}", f"=IFERROR(MATCH(1,{c}${g0}:{c}${g0 + s_n - 1},0)+1,0)", fmt="0")
            put(ws, f"L{r}", f'=IF(P{r}=0,"?",INDEX($B${p0}:$B${p0 + s_n},P{r}))')
        else:
            put(ws, f"P{r}", 1, fmt="0")
            put(ws, f"L{r}", f"=INDEX($B${p0}:$B${p0 + s_n},P{r})")
        if k:
            put(ws, f"M{r}", f"=IF(OR(P{r - 1}=0,P{r}=0),0,INDEX($B${m0}:${col(2 + s_n)}${m0 + s_n},P{r - 1},P{r}))", fmt="0.0")
        put(ws, f"N{r}", f"=INDEX($C${p0}:$C${p0 + s_n},MAX(P{r},1))", fmt="0.0")
        put(ws, f"O{r}", f"=INDEX($D${p0}:$D${p0 + s_n},MAX(P{r},1))", fmt="0.0")
    v1 = v0 + s_n + 1
    put(ws, "K14", "Length of the round, km", BOLD)
    put(ws, "L14", f"=SUM(M{v0 + 1}:M{v1})", fmt="0.0")
    put(ws, "K15", "Every stop once", BOLD)
    times, visits = f"{col(12 + s_n)}{g0}:{col(12 + s_n)}{g0 + s_n - 1}", f"L{g0 + s_n}:{col(11 + s_n)}{g0 + s_n}"
    put(ws, "L15", f'=IF(AND(MIN({times})=1,MAX({times})=1,MIN({visits})=1,MAX({visits})=1),"yes","no: raise the penalty")')
    orders = list(itertools.permutations(range(2, s_n + 2)))
    put(ws, "K16", f"Shortest of all {len(orders)} orders, km", BOLD)
    put(ws, "L16", f"=MIN($AB$4:$AB${3 + len(orders)})", fmt="0.0")
    put(ws, "K17", "QAOA found it", BOLD)
    put(ws, "L17", '=IF(AND(L15="yes",L14<=L16+0.000000001),"yes","no")')

    head(ws, 3, 23, ["Order"] + list(nth[:s_n]) + ["km"])
    names, dist = f"$B${p0}:$B${p0 + s_n}", f"$B${m0}:${col(2 + s_n)}${m0 + s_n}"
    for k, order in enumerate(orders):
        r = 4 + k
        cells = [f"{col(24 + p)}{r}" for p in range(s_n)]
        put(ws, f"W{r}", "=" + '&" > "&'.join(f"INDEX({names},{c})" for c in cells))
        for c, place in zip(cells, order):
            put(ws, c, place, fmt="0")
        legs = [f"INDEX({dist},1,{cells[0]})"] + [f"INDEX({dist},{a},{b})" for a, b in zip(cells, cells[1:])] + \
               [f"INDEX({dist},{cells[-1]},1)"]
        put(ws, f"{col(24 + s_n)}{r}", "=" + "+".join(legs), fmt="0.0")

    chart = ScatterChart()
    chart.style = 13
    chart.scatterStyle = "lineMarker"
    s = Series(Reference(ws, min_col=15, min_row=v0, max_row=v1), Reference(ws, min_col=14, min_row=v0, max_row=v1))
    s.marker.symbol = "circle"
    s.marker.size = 7
    s.marker.graphicalProperties.solidFill = s.marker.graphicalProperties.line.solidFill = "1F4E79"
    s.graphicalProperties.line.solidFill = "1F4E79"
    s.smooth = False
    chart.series.append(s)
    finish(chart, "The round", "East, km", "North, km", width=13, height=11)
    ws.add_chart(chart, f"A{m0 + s_n + 3}")
    notes(ws, g0 + s_n + 2, (
        "The bit of stop s as visit p is 4 s + p - 1, with s = 0 for stop A. The table above shows the 16 bits: a round "
        "has one 1 in every row and in every column.",
        "The penalty makes a choice that is not a round cost more than any round. In B6 it is a formula, 1.5 x the "
        "longest distance; type a number over it to set your own.",
        "For a round the cost is its length - 8 x the penalty. Columns W to AB list every order of the stops with its length.",
        "16 bits take some seconds at every change. While you edit the places: Formulas > Calculation Options > Manual, "
        "then F9."), last=m0 + s_n + 26)


def loading(wb):
    n = len(WEIGHTS)
    ws = sheet(wb, "Loading", "Loading: ten consignments on two vans",
               "A bit for each consignment: 1 when it goes on van A, 0 on van B. The cost of a split is the square of "
               "the difference between the two loads.")
    widths(ws, A=22, B=18, C=14)
    put(ws, "A6", "Capacity of a van, kg", BOLD)
    inp(ws, "B6", CAPACITY, "0")
    put(ws, "A8", "Consignments (sample data, invented)", BOLD)
    head(ws, 9, 1, ("Bit", "Consignment", "Weight, kg"))
    right(ws, "C9")
    for i, w in enumerate(WEIGHTS):
        bit_number(ws, f"A{10 + i}", i)
        inp(ws, f"B{10 + i}", f"Order {1041 + 7 * i}")
        inp(ws, f"C{10 + i}", w, "0")
    tot = 11 + n
    put(ws, f"A{tot}", "Total", BOLD)
    put(ws, f"C{tot}", f"=SUM(C10:C{9 + n})", fmt="0")
    wt = lambda i: f"$C${10 + i}"

    rows = [(i, i, f"=4*{wt(i)}*({wt(i)}-$C${tot})", f"Consignment {i} on van A: 4 x its weight x (its weight - the total)")
            for i in range(n)]
    rows += [(i, j, f"=8*{wt(i)}*{wt(j)}", f"Consignments {i} and {j} both on van A: 8 x the product of their weights")
             for i in range(n) for j in range(i + 1, n)]
    end = cost_table(ws, rows, "#,##0")
    result(ws, end, "#,##0")

    head(ws, 6, 11, ("Consignment", "Bit", "Van", "Weight, kg", "On van A, kg", "On van B, kg"))
    right(ws, "L6:P6", "M7:M16", "L21")
    for i in range(n):
        r = 7 + i
        put(ws, f"K{r}", f"=$B${10 + i}")
        put(ws, f"L{r}", i, fmt="0")
        put(ws, f"M{r}", f'=IF(MID($K$4,{n - i},1)="1","A","B")')
        put(ws, f"N{r}", f"={wt(i)}", fmt="0")
        put(ws, f"O{r}", f'=IF(M{r}="A",N{r},0)', fmt="0;;")
        put(ws, f"P{r}", f'=IF(M{r}="B",N{r},0)', fmt="0;;")
    t0, t1 = 7, 6 + n
    put(ws, "K18", "Load of van A, kg", BOLD)
    put(ws, "L18", f"=SUM(O{t0}:O{t1})", fmt="0")
    put(ws, "K19", "Load of van B, kg", BOLD)
    put(ws, "L19", f"=SUM(P{t0}:P{t1})", fmt="0")
    put(ws, "K20", "Difference, kg", BOLD)
    put(ws, "L20", "=ABS(L18-L19)", fmt="0")
    put(ws, "K21", "Both within the capacity", BOLD)
    put(ws, "L21", '=IF(MAX(L18:L19)<=$B$6,"yes","no")')
    found(ws, 22, n, every_choice(ws, n, end, "#,##0"), "#,##0")
    put(ws, "K24", "Smallest difference of all splits, kg", BOLD)
    put(ws, "L24", f"=SQRT(MAX(0,L22+$C${tot}^2))", fmt="0")

    chart = BarChart()
    chart.type = "col"
    chart.add_data(Reference(ws, min_col=12, min_row=18, max_row=19), titles_from_data=False)
    chart.set_categories(Reference(ws, min_col=11, min_row=18, max_row=19))
    finish(chart, "The two loads", "", "kg", width=12, height=8)
    chart.x_axis.title = None
    chart.y_axis.scaling.min = 0
    ws.add_chart(chart, "K26")
    notes(ws, 43, (
        "The cost is (load of van A - load of van B)^2 without its constant, the square of the total: the lowest cost "
        "plus that square is the square of the smallest difference.",
        "Several splits can be equally good; QAOA gives the one it measured most often among the best.",
        "With equal loads the heavier van is as light as it can be: that is the split to try first against the capacity."))


def depots(wb):
    n, areas = len(SITES), len(AREAS)
    ws = sheet(wb, "Depots", "Depots: which sites to open",
               "A bit for each site: 1 when a depot is opened there. Every customer area can be served from two of "
               "the sites. The cost of a choice is the yearly cost of its depots.")
    widths(ws, A=22, B=16, C=22, D=3, E=18, F=12, G=16)
    put(ws, "A6", "Penalty", BOLD)
    inp(ws, "B6", f"=1.5*MAX(C10:C{9 + n})", "0.0")
    put(ws, "A8", "Sites and customer areas (sample data, invented)", BOLD)
    head(ws, 9, 1, ("Bit", "Site", "Cost per year, k EUR"))
    for k, (name, c) in enumerate(SITES):
        bit_number(ws, f"A{10 + k}", k)
        inp(ws, f"B{10 + k}", name)
        inp(ws, f"C{10 + k}", c, "0")
    head(ws, 9, 5, ("Customer area", "Site (bit)", "Other site (bit)"))
    right(ws, "C9", "F9:G9")
    for k, (a, b) in enumerate(AREAS):
        inp(ws, f"E{10 + k}", f"Area {k + 1}")
        inp(ws, f"F{10 + k}", a, "0")
        inp(ws, f"G{10 + k}", b, "0")
    a0, a1 = 10, 9 + areas

    rows = [(k, k, f"=$C${10 + k}-$B$6*(COUNTIF($F${a0}:$F${a1},{k})+COUNTIF($G${a0}:$G${a1},{k}))",
             f"A depot at site {k}: its cost - penalty x the areas it can serve") for k in range(n)]
    rows += [(f"=$F${a0 + k}", f"=$G${a0 + k}", "=$B$6", f"Both sites of the area in row {a0 + k} open: + penalty")
             for k in range(areas)]
    end = cost_table(ws, rows, "0.0")
    result(ws, end, "0.0")

    head(ws, 6, 11, ("Site", "Bit", "Open", "Cost, k EUR"))
    right(ws, "L6:N6")
    for k in range(n):
        r = 7 + k
        put(ws, f"K{r}", f"=$B${10 + k}")
        put(ws, f"L{r}", k, fmt="0")
        put(ws, f"M{r}", "=" + bit(n, k), fmt=YES)
        put(ws, f"N{r}", f"=IF(M{r}=1,$C${10 + k},0)", fmt="0;;")
    t0, t1 = 7, 6 + n
    put(ws, "K16", "Depots open", BOLD)
    put(ws, "L16", f"=SUM(M{t0}:M{t1})", fmt="0")
    put(ws, "K17", "Cost per year, k EUR", BOLD)
    put(ws, "L17", f"=SUM(N{t0}:N{t1})", fmt="0")
    put(ws, "K18", "Areas without a depot", BOLD)
    c0 = 23
    put(ws, "L18", f'=COUNTIF(L{c0}:L{c0 + areas - 1},"nobody")', fmt="0")
    found(ws, 19, n, every_choice(ws, n, end, "0.0"), "0.0")
    head(ws, c0 - 1, 11, ("Customer area", "Served from"))
    is_open, site = f"$M${t0}:$M${t1}", f"$B$10:$B${9 + n}"
    for k in range(areas):
        a, b = f"$F${a0 + k}", f"$G${a0 + k}"
        put(ws, f"K{c0 + k}", f"=$E${a0 + k}")
        put(ws, f"L{c0 + k}", f'=IF(AND(INDEX({is_open},{a}+1)=1,INDEX({is_open},{b}+1)=1),INDEX({site},{a}+1)&" or "&INDEX({site},{b}+1),'
                              f'IF(INDEX({is_open},{a}+1)=1,INDEX({site},{a}+1),IF(INDEX({is_open},{b}+1)=1,INDEX({site},{b}+1),"nobody")))')
    notes(ws, c0 + areas + 1, (
        "The cost: the yearly cost of the open depots + penalty x the areas with neither of their sites open, without "
        "its constant (penalty x the areas).",
        "An area with a depot at one of its sites costs nothing more, with depots at both it costs nothing more either: "
        "the rows of an area add up to that.",
        "The penalty in B6 is a formula, 1.5 x the dearest site: leaving an area out never pays. Type a number over it "
        "to set your own."))


def timetable(wb):
    n = len(COURSES)
    ws = sheet(wb, "Timetable", "Timetable: ten courses on two days",
               "A bit for each course: 0 for day 1, 1 for day 2. Who is booked on two courses of the same day misses "
               "one. The cost of a timetable is the number of such people.")
    widths(ws, A=22, B=20, C=3, D=14, E=14, F=16)
    put(ws, "A8", "Courses and bookings (sample data, invented)", BOLD)
    head(ws, 9, 1, ("Bit", "Course"))
    for k, name in enumerate(COURSES):
        bit_number(ws, f"A{10 + k}", k)
        inp(ws, f"B{10 + k}", name)
    head(ws, 9, 4, ("Course (bit)", "Course (bit)", "People on both"))
    right(ws, "D9:F9")
    for k in range(PAIR_ROWS):
        for c, v in zip("DEF", BOTH[k] if k < len(BOTH) else (None, None, None)):
            inp(ws, f"{c}{10 + k}", v, "0")
    q0, q1 = 10, 9 + PAIR_ROWS
    put(ws, f"D{q1 + 1}", "The empty rows are for more pairs.", NOTE)

    rows = [(k, k, f"=-SUMIF($D${q0}:$D${q1},{k},$F${q0}:$F${q1})-SUMIF($E${q0}:$E${q1},{k},$F${q0}:$F${q1})",
             f"Course {k} on day 2: - the people it shares with other courses") for k in range(n)]
    rows += [(f"=$D${q0 + k}+0", f"=$E${q0 + k}+0", f"=2*$F${q0 + k}",
              f"Both courses of the pair in row {q0 + k} on day 2: + 2 x the people on both") for k in range(PAIR_ROWS)]
    end = cost_table(ws, rows, "0")
    result(ws, end, "0")

    head(ws, 6, 11, ("Course", "Bit", "Day"))
    right(ws, "L6:M6")
    for k in range(n):
        r = 7 + k
        put(ws, f"K{r}", f"=$B${10 + k}")
        put(ws, f"L{r}", k, fmt="0")
        put(ws, f"M{r}", f'=IF(MID($K$4,{n - k},1)="1",2,1)', fmt="0")
    t0, t1 = 7, 6 + n
    c0 = 27                                       # the pairs, with the people who miss a course
    c1 = c0 + PAIR_ROWS - 1
    put(ws, "K18", "People who miss a course", BOLD)
    put(ws, "L18", f"=SUM(N{c0}:N{c1})", fmt="0")
    put(ws, "K19", "People booked on two courses", BOLD)
    put(ws, "L19", f"=SUM(M{c0}:M{c1})", fmt="0")
    put(ws, "K20", "Courses on day 1", BOLD)
    put(ws, "L20", f"=COUNTIF(M{t0}:M{t1},1)", fmt="0")
    put(ws, "K21", "Courses on day 2", BOLD)
    put(ws, "L21", f"=COUNTIF(M{t0}:M{t1},2)", fmt="0")
    found(ws, 22, n, every_choice(ws, n, end, "0"), "0")
    put(ws, "K24", "Fewest of all timetables", BOLD)
    put(ws, "L24", "=L22+L19", fmt="0")
    head(ws, c0 - 1, 11, ("Course", "Course", "People on both", "On one day"))
    right(ws, f"M{c0 - 1}:N{c0 - 1}")
    day, name = f"$M${t0}:$M${t1}", f"$B$10:$B${9 + n}"
    for k in range(PAIR_ROWS):
        r, d, e, f = c0 + k, f"$D${q0 + k}", f"$E${q0 + k}", f"$F${q0 + k}"
        put(ws, f"K{r}", f'=IF({f}="","",INDEX({name},{d}+1))')
        put(ws, f"L{r}", f'=IF({f}="","",INDEX({name},{e}+1))')
        put(ws, f"M{r}", f"={f}+0", fmt="0;;")
        put(ws, f"N{r}", f"=IF(INDEX({day},{d}+1)=INDEX({day},{e}+1),M{r},0)", fmt="0;;")
    notes(ws, c1 + 2, (
        "The rows of a pair add up to the people on both when the two courses share a day, and to nothing when they "
        "do not, less a constant: the cost is the people who miss a course - the people booked on two.",
        "Swapping the two days gives a timetable as good: there are always at least two best choices.",
        "The same table splits jobs between two shifts, or transmitters between two channels: whatever must be kept "
        "apart in pairs."))


def power(wb):
    n = len(UNITS)
    ws = sheet(wb, "Power", "Power: which units to run",
               "A bit for each unit: 1 when it runs. The cost of a choice is what the running units cost in an hour, "
               "and a penalty for capacity above or below the demand.")
    widths(ws, A=22, B=14, C=16, D=27)
    u0 = 11                                       # the first row of the units
    put(ws, "A6", "Demand, MW", BOLD)
    inp(ws, "B6", DEMAND, "0")
    put(ws, "A7", "Penalty per MW^2", BOLD)
    inp(ws, "B7", f"=2*MAX(D{u0}:D{u0 + n - 1})/MIN(C{u0}:C{u0 + n - 1})^2", "0.00")
    put(ws, f"A{u0 - 2}", "Units (sample data, invented)", BOLD)
    head(ws, u0 - 1, 1, ("Bit", "Unit", "Capacity, MW", "Cost when on, EUR an hour"))
    right(ws, f"C{u0 - 1}:D{u0 - 1}")
    for i, (name, mw, c) in enumerate(UNITS):
        bit_number(ws, f"A{u0 + i}", i)
        inp(ws, f"B{u0 + i}", name)
        inp(ws, f"C{u0 + i}", mw, "0")
        inp(ws, f"D{u0 + i}", c, "#,##0")
    mw, eur = lambda i: f"$C${u0 + i}", lambda i: f"$D${u0 + i}"

    rows = [(i, i, f"={eur(i)}+$B$7*{mw(i)}*({mw(i)}-2*$B$6)",
             f"Unit {i} on: its cost + penalty x its capacity x (its capacity - 2 x demand)") for i in range(n)]
    rows += [(i, j, f"=2*$B$7*{mw(i)}*{mw(j)}", f"Units {i} and {j} both on: 2 x penalty x the product of their capacities")
             for i in range(n) for j in range(i + 1, n)]
    end = cost_table(ws, rows, "#,##0")
    result(ws, end, "#,##0")

    head(ws, 6, 11, ("Unit", "Bit", "On", "Capacity, MW", "Cost, EUR an hour"))
    right(ws, "L6:O6")
    for i in range(n):
        r = 7 + i
        put(ws, f"K{r}", f"=$B${u0 + i}")
        put(ws, f"L{r}", i, fmt="0")
        put(ws, f"M{r}", "=" + bit(n, i), fmt=YES)
        put(ws, f"N{r}", f"=IF(M{r}=1,{mw(i)},0)", fmt="0;;")
        put(ws, f"O{r}", f"=IF(M{r}=1,{eur(i)},0)", fmt="#,##0;;")
    t0, t1 = 7, 6 + n
    put(ws, "K18", "Capacity on, MW", BOLD)
    put(ws, "L18", f"=SUM(N{t0}:N{t1})", fmt="0")
    put(ws, "K19", "Demand, MW", BOLD)
    put(ws, "L19", "=$B$6", fmt="0")
    put(ws, "K20", "Above (+) or below (-) the demand, MW", BOLD)
    put(ws, "L20", "=L18-L19", fmt="+0;-0;0")
    put(ws, "K21", "Cost, EUR an hour", BOLD)
    put(ws, "L21", f"=SUM(O{t0}:O{t1})", fmt="#,##0")
    found(ws, 22, n, every_choice(ws, n, end, "#,##0"), "#,##0")
    notes(ws, 25, (
        "The cost: the cost of the running units + penalty x (their capacity - demand)^2, without its constant.",
        "The penalty charges capacity above the demand as much as capacity below it: a choice a little off the demand "
        "can be the best one when it is much cheaper.",
        "The penalty in B7 is a formula: capacity as far off as the smallest unit costs twice the dearest unit. Type a "
        "number over it to set your own."))


def recipes(wb):
    ws = wb.create_sheet("Recipes")
    widths(ws, A=58, B=70, C=44)
    put(ws, "A1", "Recipes: from wishes to rows of the cost table", TITLE)
    put(ws, "A2", "A bit is a yes or a no. A row (i, i, w) costs w when bit i is 1; a row (i, j, w) costs w when bits i "
                  "and j are both 1. QAOA looks for the bits with the lowest sum. P is a penalty: the cost of a broken rule.")
    head(ws, 4, 1, ("The wish", "Its rows (bit i, bit j, cost w)", "Where"))
    for r, line in enumerate((
            ("Choosing i costs c", "i  i  c", "Depots (a site), Power (a unit)"),
            ("Choosing i earns g", "i  i  -g", "Portfolio (the return)"),
            ("Choosing i and j together costs c more", "i  j  c", "Portfolio (the covariance), Route (a leg)"),
            ("Not both i and j", "i  j  P", "Route (two stops in one visit)"),
            ("At least one of i and j", "i  i  -P;   j  j  -P;   i  j  P", "Depots (an area)"),
            ("i and j apart: w when they are equal", "i  i  -w;   j  j  -w;   i  j  2w", "Timetable (a pair of courses)"),
            ("If i, then j too", "i  i  P;   i  j  -P", ""),
            ("Exactly k of a set of bits", "for each i of the set: i  i  P (1 - 2k);   for each pair of the set: i  j  2P",
             "Portfolio; Route with k = 1"),
            ("Amounts a that add up to a target T", "for each i: i  i  P a(i) (a(i) - 2T);   for each pair: i  j  2P a(i) a(j)",
             "Power; Loading with T half the total and P = 4")), 5):
        for c, text in zip("ABC", line):
            put(ws, f"{c}{r}", text)
    for i, line in enumerate((
        "Rows on the same bits add up, so the rows of several wishes go into one table, one after another.",
        "Constants are left out: they are the same for every choice.",
        "A penalty must be larger than anything a broken rule could save, and not much larger: with penalties far above "
        "the costs QAOA finds the best choice less often.",
        "QAOA takes the table as a range or as text, and Z strings too: see the QAOA page of the documentation.",
        "Up to 20 bits are simulated on this computer; the time doubles with each bit.")):
        put(ws, f"A{15 + i}", line, NOTE)
    page(ws, "A1:C19")


def build():
    wb = Workbook()
    start(wb)
    portfolio(wb)
    route(wb)
    loading(wb)
    depots(wb)
    timetable(wb)
    power(wb)
    recipes(wb)
    wb.calculation.fullCalcOnLoad = True          # Excel calculates everything when it opens the file
    return wb


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "..", "examples", "excel", "QNative-usecases.xlsx")
    out = os.path.normpath(out)
    build().save(out)
    print(out)
