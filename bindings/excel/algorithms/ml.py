# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Quantum machine learning: kernel estimation, QSVM, QKNN, VQC, QNN, QPCA, QGAN, a Boltzmann machine, clustering
and linear regression. Models with trained weights were trained when the workbook was written (gradient descent
with the parameter-shift rule, as on the VQA sheet of the optimization workbook); the sheets compute everything else
live and let the weights be changed."""
import math

from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.formula import ArrayFormula

from .common import (A, BOLD, F, MONO, NOTE, R, RESULT_FILL, Sheet, TEXT, bits, energy, finish, glossary_sheet,
                     simulate, start_sheet)
from .optimization import line_chart

TITLE = "Quantum machine learning"
FILE = "QNative-quantum-machine-learning.xlsx"

DATA = ((0.62, 0.52, 1), (0.73, 0.56, 1), (0.5, 0.73, 1), (2.59, 2.51, 1), (2.49, 2.11, 1), (2.33, 2.14, 1),
        (0.57, 2.02, -1), (0.6, 2.6, -1), (1.03, 2.51, -1), (2.51, 0.59, -1), (2.17, 0.89, -1), (2.46, 1.05, -1))
TEST = ((1.03, 0.55, 1), (2.36, 2.4, 1), (0.8, 2.11, -1), (2.28, 0.55, -1))
P00 = (("II", 0.25), ("IZ", 0.25), ("ZI", 0.25), ("ZZ", 0.25))      # the projector on |00>
FMAP = (("ry", 0, "p0"), ("ry", 1, "p1"), ("cx", 0, 1), ("ry", 0, "p1"), ("ry", 1, "p0"))
FMAP_INV = (("ry", 1, "p2", -1), ("ry", 0, "p3", -1), ("cx", 0, 1), ("ry", 1, "p3", -1), ("ry", 0, "p2", -1))


def kernel(a, b):
    return energy(list(P00), list(FMAP + FMAP_INV), [a[0], a[1], b[0], b[1]], 2)


def data_table(s, top, rows=DATA, title=("Point", "x1", "x2", "Class"), inputs=True):
    s.table("A", top, title, [])
    for k, (x1, x2, y) in enumerate(rows):
        rr = top + 1 + k
        s.put(f"A{rr}", k, fmt="0")
        for c, v in zip("BCD", (x1, x2, y)):
            if inputs:
                s.inp(f"{c}{rr}", v, "0.00" if c != "D" else "0")
            else:
                s.put(f"{c}{rr}", v, fmt="0.00" if c != "D" else "0")
    s.row = top + len(rows) + 1
    return top + 1


def kernel_circuit(s, top=4):
    """The feature map, its inverse and the observable at J{top}: gives (observable range, ansatz range, next row)"""
    s.put(f"J{top - 1}", "The kernel circuit: feature map U(x), then U(x')^-1; measure the chance of |00>", BOLD)
    s.put(f"J{top}", "Observable |00><00| = (II + IZ + ZI + ZZ) / 4", NOTE)
    for k, (ps, c) in enumerate(P00):
        s.put(f"K{top + 1 + k}", ps, MONO)
        s.put(f"L{top + 1 + k}", c)
    obs = f"$K${top + 1}:$L${top + 4}"
    a0 = top + 6
    s.put(f"J{a0}", "U(x): x1 and x2 as angles (p0, p1), entangled, uploaded again crosswise", NOTE)
    rows = list(FMAP) + list(FMAP_INV)
    for k, row in enumerate(rows):
        if k == len(FMAP):
            s.put(f"J{a0 + k}", "U(x')^-1: the same gates backwards with x' (p2, p3) and minus signs", NOTE)
        for c, v in zip("KLMN", row):
            s.put(f"{c}{a0 + k}", v, MONO if c == "K" else TEXT)
    return obs, f"$K${a0}:$N${a0 + len(rows) - 1}", a0 + len(rows) + 1


def pair_params(s, col, top, pairs, rows_a, rows_b):
    """Four columns of parameters (x1, x2 of a, x1, x2 of b) from col at row top, one row per pair (i, j); the
    points are the rows of the data tables rows_a and rows_b (first rows). Gives the range."""
    c = [get_column_letter(col + k) for k in range(4)]
    for h, cc in zip(("x1", "x2", "x1'", "x2'"), c):
        s.put(f"{cc}{top - 1}", h, BOLD)
    for n, (i, j, pa, pb) in enumerate(pairs):
        rr = top + n
        s.put(f"{c[0]}{rr}", F(f"$B${rows_a + i}", pa[0]), NOTE, fmt="0.00")
        s.put(f"{c[1]}{rr}", F(f"$C${rows_a + i}", pa[1]), NOTE, fmt="0.00")
        s.put(f"{c[2]}{rr}", F(f"$B${rows_b + j}", pb[0]), NOTE, fmt="0.00")
        s.put(f"{c[3]}{rr}", F(f"$C${rows_b + j}", pb[1]), NOTE, fmt="0.00")
    return f"${c[0]}${top}:${c[3]}${top + len(pairs) - 1}"


def heat(s, rng):
    s.ws.conditional_formatting.add(rng, ColorScaleRule(start_type="num", start_value=0, start_color="FFFFFF",
                                                        end_type="num", end_value=1, end_color="5B9BD5"))


def scatter(s, anchor, series, title, x="x1", y="x2", width=11, height=8):
    ch = ScatterChart()
    ch.style = 13
    colors = ("1F4E79", "ED7D31", "70AD47", "7F7F7F")
    for k, (xr, yr, name) in enumerate(series):
        se = Series(Reference(s.ws, min_col=yr[0], min_row=yr[1], max_row=yr[2]),
                    Reference(s.ws, min_col=xr[0], min_row=xr[1], max_row=xr[2]), title=name)
        se.marker.symbol = "circle"
        se.marker.size = 7
        se.marker.graphicalProperties.solidFill = se.marker.graphicalProperties.line.solidFill = colors[k % 4]
        se.graphicalProperties.line.noFill = True
        ch.series.append(se)
    finish(ch, title, x, y, width, height)
    from openpyxl.chart.legend import Legend
    ch.legend = Legend()
    ch.legend.position = "b"
    ch.legend.overlay = False
    s.ws.add_chart(ch, anchor)


def solve(M, v):
    """Gaussian elimination"""
    n = len(v)
    a = [list(M[i]) + [v[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(a[r][c]))
        a[c], a[p] = a[p], a[c]
        for r in range(n):
            if r != c:
                f = a[r][c] / a[c][c]
                a[r] = [x - f * y for x, y in zip(a[r], a[c])]
    return [a[i][n] / a[i][i] for i in range(n)]


def wide(s, cols, width=7):
    for c in cols:
        s.ws.column_dimensions[c].width = width


# ==================================================================== kernel estimation
def kernel_estimation(book):
    s = Sheet(book, "Kernel estimation", "Quantum kernel estimation: similarity measured by a quantum computer",
              "Maps data into quantum states and measures how much two states overlap: a kernel, the similarity "
              "measure that kernel methods (SVMs, Gaussian processes, k-means) are built on.")
    wide(s, [get_column_letter(c) for c in range(16, 40)])
    s.heading("What it is for")
    s.para("Kernel methods compare data points through a kernel k(x, x'), a similarity that corresponds to an inner "
           "product in a large feature space. A quantum feature map puts x into a state |phi(x)> of n qubits, a "
           "vector of 2^n amplitudes; the kernel is |<phi(x')|phi(x)>|^2. If the map is hard to simulate, so may "
           "be the kernel: the hope of quantum kernel methods.")
    s.heading("The idea in plain words")
    s.bullets([
        "U(x): two features become two rotation angles, an entangling CNOT mixes them, and they are uploaded again.",
        "To compare x with x', run U(x) and then U(x') backwards. If the states are the same, the circuit undoes "
        "itself and returns to |00>.",
        "So the kernel is the chance of measuring |00>: QENERGY of the observable |00><00| gives it exactly (on "
        "exact) or from shots (on a device).",
        "One QENERGY call computes all 144 pairs of the 12 points: the 144 rows of parameters at the right."])
    s.heading("Inputs: 12 points in two classes")
    d0 = data_table(s, s.row)
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    obs, ans, nxt = kernel_circuit(s)
    n = len(DATA)
    pairs = [(i, j, DATA[i], DATA[j]) for i in range(n) for j in range(n)]
    p0 = 5
    s.put(f"P{p0 - 2}", "The 144 pairs (x, x') and their kernel values", BOLD)
    prng = pair_params(s, 16, p0, pairs, d0, d0)
    s.put(f"T{p0 - 1}", "k", BOLD)
    K = [[kernel(DATA[i], DATA[j]) for j in range(n)] for i in range(n)]

    def check(res):
        got = [r_[0] for r_ in res]
        assert all(abs(g - K[i][j]) < 1e-9 for g, (i, j, _, __) in zip(got, pairs)), "kernel"
        assert all(abs(K[i][i] - 1) < 1e-9 for i in range(n))
        same = sum(K[i][j] for i in range(n) for j in range(n) if i != j and DATA[i][2] == DATA[j][2]) / 60
        diff = sum(K[i][j] for i in range(n) for j in range(n) if DATA[i][2] != DATA[j][2]) / 72
        return f"Kernel: 144 values equal to the model's; mean {same:.2f} within a class, {diff:.2f} across"
    s.call(f"T{p0}:T{p0 + n * n - 1}", "QENERGY", [R(obs), R(ans), R(prng), None, R(A(b))], check, fmt="0.000")
    s.heading("The kernel matrix")
    # 12 x 12 does not fit in A-H: the matrix sits at the right, under the parameters' header
    m0 = p0
    s.put(f"V{m0 - 2}", "The kernel matrix (rows and columns: points 0-11)", BOLD)
    for j in range(n):
        s.put(f"{get_column_letter(23 + j)}{m0 - 1}", j, BOLD, align="center")
    for i in range(n):
        s.put(f"V{m0 + i}", i, BOLD)
        for j in range(n):
            s.put(f"{get_column_letter(23 + j)}{m0 + i}", F(f"INDEX($T${p0}:$T${p0 + n * n - 1},{i * n + j + 1})",
                                                            K[i][j]), fmt="0.00")
    heat(s, f"W{m0}:{get_column_letter(22 + n)}{m0 + n - 1}")
    s.put(f"U{p0 - 1}", "same class", BOLD)
    for k, (i, j, _, __) in enumerate(pairs):
        s.put(f"U{p0 + k}", F(f"IF($D${d0 + i}=$D${d0 + j},1,0)", 1 if DATA[i][2] == DATA[j][2] else 0), NOTE, fmt="0")
    s.para("The matrix is at the right (columns V to AH): blue is similar. Points 0-2, 3-5 are class +1, 6-8, 9-11 "
           "class -1.", NOTE)
    kr, ur = f"$T${p0}:$T${p0 + n * n - 1}", f"$U${p0}:$U${p0 + n * n - 1}"
    ns = sum(1 for i in range(n) for j in range(n) if i != j and DATA[i][2] == DATA[j][2])
    s.field("Mean kernel within a class", F(f"(SUMPRODUCT({kr},{ur})-{n})/(SUM({ur})-{n})", sum(K[i][j] for i in range(n) for j in range(n) if i != j and DATA[i][2] == DATA[j][2]) / ns),
            "off the diagonal", "0.00", inputs=False)
    s.field("Mean kernel across classes", F(f"(SUM({kr})-SUMPRODUCT({kr},{ur}))/({n * n}-SUM({ur}))",
                                            sum(K[i][j] for i in range(n) for j in range(n) if DATA[i][2] != DATA[j][2])
                                            / (n * n - ns - n)), "", "0.00", inputs=False)
    s.tries([
        ("Move point 0 next to point 9 (x1 = 2.5, x2 = 0.6).", "Its row in the matrix now looks like the rows of "
         "class -1: the kernel only sees where points are, not their labels."),
        ("Set Backend to simulator.", "The diagonal is no longer exactly 1: each value is estimated from 1024 shots. "
         "Kernel methods on devices must live with that noise."),
        ("Multiply all coordinates by 2 (type them in).", "The kernel becomes 'narrower': far points look less "
         "similar. The scale of the angles is the kernel's main knob.")])
    s.heading("What to notice")
    s.bullets([
        "The diagonal is 1: every point is identical to itself. The matrix is symmetric and positive semidefinite, "
        "as every kernel must be.",
        "A kernel that a classical computer can compute as fast gives no quantum advantage; this one (2 qubits) "
        "certainly can. The question is open for large, carefully designed feature maps.",
        "The next sheets use this kernel: QSVM classifies with it, QKNN looks for nearest neighbours with it."])
    s.page()
    return s


# ==================================================================== QSVM
QSVM_GAMMA = 0.1


def qsvm(book):
    s = Sheet(book, "QSVM", "QSVM: a support vector machine with a quantum kernel",
              "Classifies points with a kernel machine whose kernel is measured on a quantum computer; the training "
              "is a classical linear system.")
    wide(s, [get_column_letter(c) for c in range(16, 40)])
    s.heading("What it is for")
    s.para("A support vector machine separates two classes with the widest possible margin in the kernel's feature "
           "space. Only the kernel values are needed, so a quantum kernel can be plugged in: the quantum computer "
           "measures the kernel, a classical computer trains. This sheet uses the least-squares SVM, whose training "
           "is one linear system that Excel's MINVERSE and MMULT solve.")
    s.heading("The idea in plain words")
    s.bullets([
        "Measure the kernel K between the 12 training points, and between each test point and the training points "
        "(one QENERGY call, 192 pairs).",
        "Training: solve (K + gamma I) alpha = y for the weights alpha (y: the classes, +1 or -1). gamma > 0 keeps "
        "the system stable and the boundary smooth.",
        "Prediction: f(x) = sum of alpha_i k(x_i, x); the class is the sign of f."])
    s.heading("Inputs")
    d0 = data_table(s, s.row)
    s.para("Test points:", BOLD)
    t0 = data_table(s, s.row, TEST, ("Test", "x1", "x2", "True class"))
    gam = s.field("gamma", QSVM_GAMMA, "regularization", "0.00")
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    obs, ans, nxt = kernel_circuit(s)
    n, m = len(DATA), len(TEST)
    pairs = [(i, j, DATA[i], DATA[j]) for i in range(n) for j in range(n)]
    tpairs = [(i, j, TEST[i], DATA[j]) for i in range(m) for j in range(n)]
    p0 = 5
    s.put(f"P{p0 - 2}", "Pairs: training x training (144), then test x training (48)", BOLD)
    prng1 = pair_params(s, 16, p0, pairs, d0, d0)
    c = [get_column_letter(16 + k) for k in range(4)]
    for k, (i, j, pa, pb) in enumerate(tpairs):
        rr = p0 + n * n + k
        s.put(f"{c[0]}{rr}", F(f"$B${t0 + i}", pa[0]), NOTE, fmt="0.00")
        s.put(f"{c[1]}{rr}", F(f"$C${t0 + i}", pa[1]), NOTE, fmt="0.00")
        s.put(f"{c[2]}{rr}", F(f"$B${d0 + j}", pb[0]), NOTE, fmt="0.00")
        s.put(f"{c[3]}{rr}", F(f"$C${d0 + j}", pb[1]), NOTE, fmt="0.00")
    end = p0 + n * n + m * n - 1
    s.put(f"T{p0 - 1}", "k", BOLD)
    K = [[kernel(DATA[i], DATA[j]) for j in range(n)] for i in range(n)]
    KT = [[kernel(TEST[i], DATA[j]) for j in range(n)] for i in range(m)]

    def check(res):
        got = [r_[0] for r_ in res]
        exp = [K[i][j] for i in range(n) for j in range(n)] + [KT[i][j] for i in range(m) for j in range(n)]
        assert all(abs(g - e) < 1e-9 for g, e in zip(got, exp)), "kernel"
        return "QSVM: 192 kernel values equal to the model's"
    s.call(f"T{p0}:T{end}", "QENERGY", [R(obs), R(ans), R(f"$P${p0}:$S${end}"), None, R(A(b))], check, fmt="0.000")
    # K + gamma I, at the right
    m0 = p0
    s.put(f"V{m0 - 2}", "K + gamma I", BOLD)
    for i in range(n):
        for j in range(n):
            s.put(f"{get_column_letter(22 + j)}{m0 + i}", F(f"INDEX($T${p0}:$T${end},{i * n + j + 1})+IF({i}={j},{A(gam)},0)",
                                                            K[i][j] + (QSVM_GAMMA if i == j else 0)), fmt="0.00")
    km = f"$V${m0}:${get_column_letter(21 + n)}${m0 + n - 1}"
    alpha = solve([[K[i][j] + (QSVM_GAMMA if i == j else 0) for j in range(n)] for i in range(n)], [d[2] for d in DATA])
    s.put(f"AI{m0 - 1}", "alpha", BOLD)
    s.ws[f"AI{m0}"] = ArrayFormula(f"AI{m0}:AI{m0 + n - 1}", f"=MMULT(MINVERSE({km}),$D${d0}:$D${d0 + n - 1})")
    for i in range(n):
        s.book.values[s.name, f"AI{m0 + i}"] = alpha[i]
        s.book.formulas[s.name, f"AI{m0 + i}"] = "array"
        s.ws[f"AI{m0 + i}"].number_format = "0.000"
    s.heading("Training and prediction")
    r0 = s.row
    for k, h in enumerate(("Point", "f(x)", "Predicted", "True", "Right?")):
        s.put(f"{'ABCDE'[k]}{r0}", h, BOLD)
    preds = []
    for i in range(n + m):
        rr = r0 + 1 + i
        is_test = i >= n
        k = i - n if is_test else i
        s.put(f"A{rr}", f"test {k}" if is_test else k)
        if is_test:
            fx = sum(alpha[j] * KT[k][j] for j in range(n))
            kr = f"INDEX($T${p0}:$T${end},{n * n + k * n + 1}):INDEX($T${p0}:$T${end},{n * n + k * n + n})"
            s.put(f"B{rr}", F(f"SUMPRODUCT($AI${m0}:$AI${m0 + n - 1},{kr})", fx), fmt="0.000")
            yv = TEST[k][2]
            s.put(f"D{rr}", F(f"$D${t0 + k}", yv), fmt="0")
        else:
            fx = sum(alpha[j] * K[k][j] for j in range(n))
            kr = f"INDEX($T${p0}:$T${end},{k * n + 1}):INDEX($T${p0}:$T${end},{k * n + n})"
            s.put(f"B{rr}", F(f"SUMPRODUCT($AI${m0}:$AI${m0 + n - 1},{kr})", fx), fmt="0.000")
            yv = DATA[k][2]
            s.put(f"D{rr}", F(f"$D${d0 + k}", yv), fmt="0")
        s.put(f"C{rr}", F(f"IF(B{rr}>=0,1,-1)", 1 if fx >= 0 else -1), fmt="0")
        s.put(f"E{rr}", F(f'IF(C{rr}=D{rr},"yes","no")', "yes" if (fx >= 0) == (yv > 0) else "no"))
        preds.append((fx >= 0) == (yv > 0))
    assert all(preds), preds
    s.row = r0 + n + m + 1
    s.field("Training accuracy", F(f'COUNTIF(E{r0 + 1}:E{r0 + n},"yes")/{n}', 1.0), "", "0%", inputs=False)
    s.field("Test accuracy", F(f'COUNTIF(E{r0 + n + 1}:E{r0 + n + m},"yes")/{m}', 1.0), "", "0%", inputs=False)
    s.para("K + gamma I and the weights alpha (MMULT of MINVERSE) are at the right, from column V.", NOTE)
    s.tries([
        ("Change a test point, such as test 0 to x1 = 2.4, x2 = 0.7.", "It now lies among class -1, and the "
         "prediction follows (its true class, typed in column D, decides 'Right?')."),
        ("Flip the class of one training point.", "The machine tries to fit it: with a small gamma the boundary "
         "bends around it; with gamma = 2 it ignores it."),
        ("Set gamma to 0.", "Exact interpolation of the training points: it still works here, but on noisy kernels "
         "(simulator) the inverse becomes unstable.")])
    s.heading("What to notice")
    s.bullets([
        "Only kernel values cross from the quantum to the classical side: n^2 for training, n per new point. For "
        "large data sets that is many circuit runs.",
        "A standard SVM would keep only the 'support vectors' (some alpha = 0); the least-squares SVM keeps all. "
        "Both use the same quantum kernel."])
    s.page()
    return s


# ==================================================================== QKNN
KNN_K = 3


def fmap_gates(x1, x2, q0, q1):
    """the feature map as gates with numbers or formulas for the angles"""
    return [("ry", q0, x1), ("ry", q1, x2), ("cx", q0, q1), ("ry", q0, x2), ("ry", q1, x1)]


def qknn(book):
    s = Sheet(book, "QKNN", "Quantum k-nearest neighbours: voting among the most similar",
              "Classifies a new point by the classes of its k most similar training points, with the similarity "
              "(the fidelity of two quantum states) measured by a swap test or a kernel circuit.")
    wide(s, [get_column_letter(c) for c in range(16, 40)])
    s.heading("What it is for")
    s.para("k-nearest neighbours is the simplest classifier: find the k training points closest to the new one and "
           "take the majority class. Quantum versions measure closeness as the overlap of quantum states. With "
           "amplitude-encoded data the overlap of 2^n-dimensional vectors comes from a short circuit, which is the "
           "proposed advantage; here the states are small and the circuit is shown gate by gate.")
    s.heading("The idea in plain words")
    s.bullets([
        "Each point becomes a 2-qubit state with the feature map of the Kernel estimation sheet.",
        "The swap test compares two states: a helper qubit in superposition controls a swap of the two states. "
        "The helper is then 0 with probability (1 + F) / 2, where F = |<a|b>|^2 is the fidelity.",
        "Part A runs the swap test for one pair with QCOUNTS (5 qubits). Part B gets all fidelities test x training "
        "at once with the kernel circuit (QENERGY), which gives F directly, and votes among the 3 most similar."])
    s.heading("Inputs")
    d0 = data_table(s, s.row)
    s.para("Test points:", BOLD)
    t0 = data_table(s, s.row, TEST, ("Test", "x1", "x2", "True class"))
    kk = s.field("k", KNN_K, "neighbours that vote (odd)", "0", choices=(1, 3, 5, 7))
    b, sh = s.settings()
    # Part A: swap test for test 0 against training point 0
    pa = s.field("Part A: test point", 0, "", "0", choices=range(len(TEST)))
    pb = s.field("against training point", 0, "", "0", choices=range(len(DATA)))
    top = 4
    tx = (F(f"INDEX($B${t0}:$B${t0 + 3},{A(pa)}+1)", TEST[0][0]), F(f"INDEX($C${t0}:$C${t0 + 3},{A(pa)}+1)", TEST[0][1]))
    dx = (F(f"INDEX($B${d0}:$B${d0 + 11},{A(pb)}+1)", DATA[0][0]), F(f"INDEX($C${d0}:$C${d0 + 11},{A(pb)}+1)", DATA[0][1]))
    blocks = [("Qubits 1-2: the state of the test point", fmap_gates(tx[0], tx[1], 1, 2)),
              ("Qubits 3-4: the state of the training point", fmap_gates(dx[0], dx[1], 3, 4)),
              ("Swap test: H on qubit 0, controlled swaps 1<->3 and 2<->4, H", [("h 0",), ("cx 3 1; ccx 0 1 3; cx 3 1",),
                                                                               ("cx 4 2; ccx 0 2 4; cx 4 2",), ("h 0",)])]
    gates, last = s.circuit(blocks, top, "Part A: the swap test circuit")
    fid = kernel(TEST[0][:2], DATA[0][:2])
    s.heading("Part A. The swap test")
    r0 = s.row
    s.table("A", r0, ("Outcome", "Count", "Helper 0?"), [])
    first, lastr = r0 + 1, r0 + 32
    for rr in range(first, lastr + 1):
        s.put(f"C{rr}", F(f'IF(ISNUMBER(B{rr}),IF(RIGHT(A{rr},1)="0",B{rr},0),"")', None), fmt="0")

    def check_a(res):
        rows = [r_ for r_ in res if r_ and r_[0] not in (None, "")]
        p0 = sum(r_[1] for r_ in rows if r_[0][-1] == "0") / 1000
        assert abs(2 * p0 - 1 - fid) < 0.07, (p0, fid)
        return f"QKNN swap test: helper 0 in {p0:.0%}, so F = {2 * p0 - 1:.2f} (exact {fid:.2f})"
    s.call(f"A{first}:B{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b))], check_a, fmt="0")
    s.ws[f"A{first}"].number_format = "@"
    s.row = lastr + 1
    pz = s.field("Chance of helper 0", F(f"SUM(C{first}:C{lastr})/{A(sh)}", None), "", "0.0%", inputs=False)
    s.field("Fidelity F = 2 P(0) - 1", F(f"2*{A(pz)}-1", None), "", "0.00", inputs=False)
    # Part B
    obs, ans, nxt = kernel_circuit(s, last + 4)
    n, m = len(DATA), len(TEST)
    tpairs = [(i, j, TEST[i], DATA[j]) for i in range(m) for j in range(n)]
    p0 = 5
    s.put(f"P{p0 - 2}", "Part B: test x training pairs and their fidelities", BOLD)
    prng = pair_params(s, 16, p0, tpairs, t0, d0)
    s.put(f"T{p0 - 1}", "F", BOLD)
    FT = [[kernel(TEST[i][:2], DATA[j][:2]) for j in range(n)] for i in range(m)]

    def check_b(res):
        got = [r_[0] for r_ in res]
        assert all(abs(g - FT[i][j]) < 1e-9 for g, (i, j, _, __) in zip(got, tpairs))
        return "QKNN: 48 fidelities equal to the model's"
    s.call(f"T{p0}:T{p0 + m * n - 1}", "QENERGY", [R(obs), R(ans), R(prng), None, R(A(b))], check_b, fmt="0.000")
    s.heading("Part B. The vote")
    v0 = s.row
    for k, h in enumerate(("Test", "k-th largest F", "Votes for +1", "Votes for -1", "Predicted", "True", "Right?")):
        s.put(f"{'ABCDEFG'[k]}{v0}", h, BOLD)
    for i in range(m):
        rr = v0 + 1 + i
        rng = f"INDEX($T${p0}:$T${p0 + m * n - 1},{i * n + 1}):INDEX($T${p0}:$T${p0 + m * n - 1},{i * n + n})"
        lab = f"$D${d0}:$D${d0 + n - 1}"
        srt = sorted(FT[i], reverse=True)
        thr = srt[KNN_K - 1]
        up = sum(1 for j in range(n) if FT[i][j] >= thr and DATA[j][2] > 0)
        dn = sum(1 for j in range(n) if FT[i][j] >= thr and DATA[j][2] < 0)
        s.put(f"A{rr}", i, fmt="0")
        s.put(f"B{rr}", F(f"LARGE({rng},{A(kk)})", thr), fmt="0.000")
        s.put(f"C{rr}", F(f"SUMPRODUCT(({rng}>=B{rr})*({lab}=1))", up), fmt="0")
        s.put(f"D{rr}", F(f"SUMPRODUCT(({rng}>=B{rr})*({lab}=-1))", dn), fmt="0")
        s.put(f"E{rr}", F(f"IF(C{rr}>D{rr},1,-1)", 1 if up > dn else -1), fmt="0")
        s.put(f"F{rr}", F(f"$D${t0 + i}", TEST[i][2]), fmt="0")
        s.put(f"G{rr}", F(f'IF(E{rr}=F{rr},"yes","no")', "yes" if (up > dn) == (TEST[i][2] > 0) else "no"))
    s.row = v0 + m + 1
    s.field("Test accuracy", F(f'COUNTIF(G{v0 + 1}:G{v0 + m},"yes")/{m}', 1.0), "", "0%", inputs=False)
    s.tries([
        ("In Part A, compare test 0 with training point 0, then with point 9.", "Point 0 is in the same corner: F "
         "near 1, the helper almost always 0. Point 9 is far: F about 0.1, the helper 0 only a little more than "
         "half the time."),
        ("Set k to 1, then 7.", "With k = 1 the nearest point decides alone; with 7, points from the other class "
         "vote too and can tip the balance."),
        ("Set Shots to 100.", "The swap test's estimate of F becomes rough: the error of a probability from N shots "
         "is about 1/sqrt(N).")])
    s.heading("What to notice")
    s.bullets([
        "The swap test needs both states at once and 2n + 1 qubits; the kernel circuit needs only n qubits but must "
        "run U(x') backwards. Both give the fidelity.",
        "F = 1 for equal states and 0 for orthogonal ones: 1 - F works as a distance."])
    s.page()
    return s


# ==================================================================== VQC
VQC_ANSATZ = (("ry", 0, "p0"), ("ry", 1, "p1"), ("cx", 0, 1), ("ry", 0, "p2"), ("ry", 1, "p3"), ("cx", 0, 1),
              ("ry", 0, "p4"), ("ry", 1, "p5"))
VQC_START = (1.2, -0.9, 0.5, 0.8)
VQC_RATE, VQC_EPOCHS = 0.5, 60


def vqc_model(w, x):
    return energy([("ZZ", 1.0)], list(VQC_ANSATZ), [x[0], x[1]] + list(w), 2)


def vqc_train():
    w, hist = list(VQC_START), []
    loss = lambda w: sum((vqc_model(w, d) - d[2]) ** 2 for d in DATA) / len(DATA)
    acc = lambda w: sum((vqc_model(w, d) > 0) == (d[2] > 0) for d in DATA)
    hist.append((0, list(w), loss(w), acc(w)))
    for it in range(1, VQC_EPOCHS + 1):
        g = []
        for k in range(4):
            wp, wm = list(w), list(w)
            wp[k] += math.pi / 2
            wm[k] -= math.pi / 2
            g.append(sum(2 * (vqc_model(w, d) - d[2]) * (vqc_model(wp, d) - vqc_model(wm, d)) / 2 for d in DATA) / len(DATA))
        w = [a - VQC_RATE * b for a, b in zip(w, g)]
        if it in (1, 2, 5, 10, 20, 60):
            hist.append((it, list(w), loss(w), acc(w)))
    return hist


def vqc(book):
    s = Sheet(book, "VQC", "The variational quantum classifier (VQC)",
              "A quantum circuit with data angles and trainable angles; the sign of a measured expectation value is "
              "the class. Training adjusts the angles like the weights of a neural network.")
    wide(s, [get_column_letter(c) for c in range(16, 40)])
    s.heading("What it is for")
    s.para("A VQC is the quantum counterpart of a small neural network classifier: the data are encoded as rotation "
           "angles, trainable rotations and entangling gates follow, and <Z0 Z1> (between -1 and 1) is the output. "
           "The data here have an XOR pattern: classes +1 on one diagonal, -1 on the other, which no straight line "
           "separates.")
    s.heading("The idea in plain words")
    s.bullets([
        "Encode: RY(x1) on qubit 0, RY(x2) on qubit 1 (p0, p1 in the ansatz), then a CNOT.",
        "Trainable layer: RY(w1), RY(w2), CNOT, RY(w3), RY(w4) (p2-p5).",
        "Output: f(x) = <Z0 Z1>; the predicted class is its sign. The loss is the mean of (f(x) - y)^2.",
        "Training: gradient descent on w with the parameter-shift rule (as on the VQA sheet of the optimization "
        "workbook). It was run when this workbook was written; the history table shows it, and the weights are "
        "inputs: type the start weights to see the untrained classifier."])
    s.heading("Inputs")
    d0 = data_table(s, s.row)
    s.para("Test points:", BOLD)
    t0 = data_table(s, s.row, TEST, ("Test", "x1", "x2", "True class"))
    hist = vqc_train()
    wf = hist[-1][1]
    ws_ = [s.field(f"w{k + 1}", round(wf[k], 4), "trained" if k == 0 else "", "0.0000") for k in range(4)]
    w_used = [round(v, 4) for v in wf]
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    top = 4
    s.put(f"J{top - 1}", "The circuit (an ansatz: p0, p1 the point, p2-p5 the weights) and the observable ZZ", BOLD)
    for k, row in enumerate(VQC_ANSATZ):
        for c, v in zip("KLM", row):
            s.put(f"{c}{top + k}", v, MONO if c == "K" else TEXT)
    ans = f"$K${top}:$M${top + len(VQC_ANSATZ) - 1}"
    s.put(f"K{top + len(VQC_ANSATZ) + 1}", "ZZ", MONO)
    s.put(f"L{top + len(VQC_ANSATZ) + 1}", 1)
    obs = f"$K${top + len(VQC_ANSATZ) + 1}:$L${top + len(VQC_ANSATZ) + 1}"
    # parameter rows: training, test, then the 7 x 7 grid
    p0 = 5
    pts = [(f"$B${d0 + i}", f"$C${d0 + i}", DATA[i][:2]) for i in range(len(DATA))] + \
          [(f"$B${t0 + i}", f"$C${t0 + i}", TEST[i][:2]) for i in range(len(TEST))]
    G = 7
    grid = [(math.pi * gx / (G - 1), math.pi * gy / (G - 1)) for gy in range(G) for gx in range(G)]
    s.put(f"P{p0 - 2}", "Parameter rows: the 16 points, then a 7 x 7 grid over [0, pi]^2; and f(x)", BOLD)
    for k, h in enumerate(("x1", "x2", "w1", "w2", "w3", "w4", "f(x)")):
        s.put(f"{get_column_letter(16 + k)}{p0 - 1}", h, BOLD)
    rows = []
    for n_, (cx, cy, xv) in enumerate(pts):
        rows.append((F(cx, xv[0]), F(cy, xv[1]), xv))
    for gx, gy in grid:
        rows.append((F(f"PI()*{round(gx / math.pi * (G - 1))}/{G - 1}", gx), F(f"PI()*{round(gy / math.pi * (G - 1))}/{G - 1}", gy),
                     (gx, gy)))
    outs = []
    for n_, (a, c, xv) in enumerate(rows):
        rr = p0 + n_
        s.put(f"P{rr}", a, NOTE, fmt="0.00")
        s.put(f"Q{rr}", c, NOTE, fmt="0.00")
        for k in range(4):
            s.put(f"{get_column_letter(18 + k)}{rr}", F(A(ws_[k]), w_used[k]), NOTE, fmt="0.000")
        outs.append(vqc_model(w_used, xv))
    end = p0 + len(rows) - 1

    def check(res):
        got = [r_[0] for r_ in res]
        assert all(abs(g - e) < 1e-9 for g, e in zip(got, outs)), "vqc"
        acc = sum((got[i] > 0) == (DATA[i][2] > 0) for i in range(len(DATA)))
        tacc = sum((got[len(DATA) + i] > 0) == (TEST[i][2] > 0) for i in range(len(TEST)))
        assert acc == 12 and tacc == 4, (acc, tacc)
        return f"VQC: {len(got)} outputs equal to the model's; training 12/12, test 4/4 right"
    s.call(f"V{p0}:V{end}", "QENERGY", [R(obs), R(ans), R(f"$P${p0}:$U${end}"), None, R(A(b))], check, fmt="0.000")
    s.heading("Predictions")
    r0 = s.row
    for k, h in enumerate(("Point", "f(x)", "Predicted", "True", "Right?")):
        s.put(f"{'ABCDE'[k]}{r0}", h, BOLD)
    for i in range(len(pts)):
        rr = r0 + 1 + i
        is_test = i >= len(DATA)
        k = i - len(DATA) if is_test else i
        yv = (TEST if is_test else DATA)[k][2]
        s.put(f"A{rr}", f"test {k}" if is_test else k)
        s.put(f"B{rr}", F(f"V{p0 + i}", outs[i]), fmt="0.000")
        s.put(f"C{rr}", F(f"IF(B{rr}>=0,1,-1)", 1 if outs[i] >= 0 else -1), fmt="0")
        s.put(f"D{rr}", F(f"$D${(t0 if is_test else d0) + k}", yv), fmt="0")
        s.put(f"E{rr}", F(f'IF(C{rr}=D{rr},"yes","no")', "yes" if (outs[i] >= 0) == (yv > 0) else "no"))
    s.row = r0 + len(pts) + 1
    s.field("Loss on the training points", F(f"SUMPRODUCT((B{r0 + 1}:B{r0 + 12}-D{r0 + 1}:D{r0 + 12})^2)/12",
                                              sum((outs[i] - DATA[i][2]) ** 2 for i in range(12)) / 12), "", "0.000",
            inputs=False)
    s.field("Training accuracy", F(f'COUNTIF(E{r0 + 1}:E{r0 + 12},"yes")/12', 1.0), "", "0%", inputs=False)
    s.field("Test accuracy", F(f'COUNTIF(E{r0 + 13}:E{r0 + 16},"yes")/4', 1.0), "", "0%", inputs=False)
    s.heading("The decision map: f over the square (blue +1, red -1)")
    g0 = s.row
    s.put(f"A{g0}", "x2 \\ x1", BOLD)
    for gx in range(G):
        s.put(f"{get_column_letter(2 + gx)}{g0}", F(f"PI()*{gx}/{G - 1}", math.pi * gx / (G - 1)), BOLD, fmt="0.00")
    for gy in range(G):
        rr = g0 + 1 + gy
        s.put(f"A{rr}", F(f"PI()*{gy}/{G - 1}", math.pi * gy / (G - 1)), BOLD, fmt="0.00")
        for gx in range(G):
            idx = len(pts) + gy * G + gx
            s.put(f"{get_column_letter(2 + gx)}{rr}", F(f"V{p0 + idx}", outs[idx]), fmt="0.00")
    s.ws.conditional_formatting.add(f"B{g0 + 1}:{get_column_letter(1 + G)}{g0 + G}",
                                    ColorScaleRule(start_type="num", start_value=-1, start_color="F8696B",
                                                   mid_type="num", mid_value=0, mid_color="FFFFFF",
                                                   end_type="num", end_value=1, end_color="5B9BD5"))
    s.row = g0 + G + 2
    s.heading("How the training went (computed when the workbook was written)")
    h0 = s.row
    for k, h in enumerate(("Epoch", "w1", "w2", "w3", "w4", "Loss", "Right of 12")):
        s.put(f"{'ABCDEFG'[k]}{h0}", h, BOLD)
    for i, (ep, w, l, a) in enumerate(hist):
        rr = h0 + 1 + i
        s.put(f"A{rr}", ep, fmt="0")
        for k in range(4):
            s.put(f"{'BCDE'[k]}{rr}", round(w[k], 4), fmt="0.0000")
        s.put(f"F{rr}", round(l, 4), fmt="0.0000")
        s.put(f"G{rr}", a, fmt="0")
    s.row = h0 + len(hist) + 1
    s.tries([
        ("Type the weights of epoch 0 (1.2, -0.9, 0.5, 0.8).", "The untrained classifier gets half the points "
         "wrong; the decision map is a different pattern."),
        ("Type the weights of epoch 1, then 10.", "After one step 7 of 12 points are right; after 10 all 12, and "
         "the loss has levelled off."),
        ("Move a test point into the other corner.", "The prediction follows the decision map.")])
    s.heading("What to notice")
    s.bullets([
        "The loss stops near 0.24, not 0: <Z0 Z1> cannot reach +-1 at every point with this circuit. The signs, "
        "which decide the classes, are all right.",
        "Four trainable angles here; real VQCs have more qubits and layers, and then the gradients can vanish "
        "('barren plateaus'): a central difficulty of the field."])
    s.page()
    return s


# ==================================================================== QNN
QNN_X = [round(-1 + 0.2 * k, 1) for k in range(11)]
QNN_A0, QNN_B0 = (1.0, 1.0, 1.0), (0.3, 0.2, -0.2, 0.4, 0.1)
QNN_RATE, QNN_EPOCHS = 0.3, 300


def qnn_ansatz(a):
    return [("ry", 0, "p0", a[0]), ("ry", 0, "p1"), ("rz", 0, "p2"), ("ry", 0, "p0", a[1]), ("ry", 0, "p3"),
            ("rz", 0, "p4"), ("ry", 0, "p0", a[2]), ("ry", 0, "p5")]


def qnn_model(a, b_, x):
    return energy([("Z", 1.0)], qnn_ansatz(a), [x] + list(b_), 1)


def qnn_target(x):
    return 0.8 * math.sin(math.pi * x)


def qnn_train():
    a, b_ = list(QNN_A0), list(QNN_B0)
    loss = lambda a, b_: sum((qnn_model(a, b_, x) - qnn_target(x)) ** 2 for x in QNN_X) / len(QNN_X)
    hist = [(0, list(a), list(b_), loss(a, b_))]
    for it in range(1, QNN_EPOCHS + 1):
        gb = []
        for k in range(5):
            bp, bm = list(b_), list(b_)
            bp[k] += math.pi / 2
            bm[k] -= math.pi / 2
            gb.append(sum(2 * (qnn_model(a, b_, x) - qnn_target(x)) * (qnn_model(a, bp, x) - qnn_model(a, bm, x)) / 2
                          for x in QNN_X) / len(QNN_X))
        ga = []
        for k in range(3):
            ap, am = list(a), list(a)
            ap[k] += 1e-4
            am[k] -= 1e-4
            ga.append((loss(ap, b_) - loss(am, b_)) / 2e-4)
        b_ = [v - QNN_RATE * g for v, g in zip(b_, gb)]
        a = [v - QNN_RATE * g for v, g in zip(a, ga)]
        if it in (1, 10, 50, 300):
            hist.append((it, list(a), list(b_), loss(a, b_)))
    return hist


def qnn(book):
    s = Sheet(book, "QNN", "A quantum neural network: fitting a curve with one qubit",
              "A circuit that uploads the input several times between trainable rotations is a function "
              "approximator, like a small neural network; training fits it to data.")
    s.heading("What it is for")
    s.para("Quantum neural networks (QNNs) are parameterized circuits used as learnable functions. The 'data "
           "re-uploading' model shows that even one qubit can fit non-trivial functions when the input enters "
           "several times. Here the target is 0.8 sin(pi x) on [-1, 1].")
    s.heading("The idea in plain words")
    s.bullets([
        "Three layers. In each, the input x is uploaded as RY(a_k x) (a_k is a trainable scale), then RY(b) and "
        "RZ(c) trainable rotations follow.",
        "The output is <Z> of the qubit, between -1 and 1: one number per input, a curve over x.",
        "Training adjusted the 3 scales and 5 angles to make the curve match the target (gradient descent; it was "
        "run when this workbook was written). The weights are inputs: change them and watch the curve.",
        "QENERGY evaluates the network on all 11 inputs at once: each input is a row of parameters."])
    s.heading("Inputs: the weights")
    hist = qnn_train()
    af, bf = hist[-1][1], hist[-1][2]
    a_c = [s.field(f"Scale a{k + 1}", round(af[k], 4), "how strongly layer " + str(k + 1) + " sees x", "0.0000")
           for k in range(3)]
    b_c = [s.field(f"Angle {k + 1}", round(bf[k], 4), "", "0.0000") for k in range(5)]
    a_u, b_u = [round(v, 4) for v in af], [round(v, 4) for v in bf]
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    top = 4
    s.put(f"J{top - 1}", "The network as an ansatz (p0 = x; p1-p5 the angles; the scales in column N)", BOLD)
    ans_rows = [("ry", 0, "p0", F(A(a_c[0]), a_u[0])), ("ry", 0, "p1"), ("rz", 0, "p2"),
                ("ry", 0, "p0", F(A(a_c[1]), a_u[1])), ("ry", 0, "p3"), ("rz", 0, "p4"),
                ("ry", 0, "p0", F(A(a_c[2]), a_u[2])), ("ry", 0, "p5")]
    for k, row in enumerate(ans_rows):
        for c, v in zip("KLMN", row):
            s.put(f"{c}{top + k}", v, MONO if c == "K" else TEXT, fmt="0.0000" if c == "N" else None)
    ans = f"$K${top}:$N${top + len(ans_rows) - 1}"
    s.put(f"K{top + 9}", "Z", MONO)
    s.put(f"L{top + 9}", 1)
    obs = f"$K${top + 9}:$L${top + 9}"
    s.heading("The fit")
    r0 = s.row
    for k, h in enumerate(("x", "Target", "Network", "Error^2")):
        s.put(f"{'ABCD'[k]}{r0}", h, BOLD)
    s.put(f"P{r0 - 1}", "Parameter rows: x, then the 5 angles", NOTE)
    outs = []
    for i, x in enumerate(QNN_X):
        rr = r0 + 1 + i
        s.put(f"A{rr}", x, fmt="0.0")
        s.put(f"B{rr}", F(f"0.8*SIN(PI()*A{rr})", qnn_target(x)), fmt="0.000")
        s.put(f"P{rr}", F(f"A{rr}", x), NOTE, fmt="0.0")
        for k in range(5):
            s.put(f"{get_column_letter(17 + k)}{rr}", F(A(b_c[k]), b_u[k]), NOTE, fmt="0.000")
        o = qnn_model(a_u, b_u, x)
        outs.append(o)
        s.put(f"D{rr}", F(f"(C{rr}-B{rr})^2", (o - qnn_target(x)) ** 2), fmt="0.0000")

    def check(res):
        got = [r_[0] for r_ in res]
        assert all(abs(g - e) < 1e-9 for g, e in zip(got, outs))
        mse = sum((g - qnn_target(x)) ** 2 for g, x in zip(got, QNN_X)) / len(QNN_X)
        assert mse < 1e-3, mse
        return f"QNN: 11 outputs equal to the model's; mean squared error {mse:.1e}"
    s.call(f"C{r0 + 1}:C{r0 + len(QNN_X)}", "QENERGY", [R(obs), R(ans), R(f"$P${r0 + 1}:$U${r0 + len(QNN_X)}"), None,
                                                       R(A(b))], check, fmt="0.000")
    s.row = r0 + len(QNN_X) + 1
    s.field("Mean squared error", F(f"AVERAGE(D{r0 + 1}:D{r0 + len(QNN_X)})", sum((o - qnn_target(x)) ** 2 for o, x
                                                                                  in zip(outs, QNN_X)) / len(QNN_X)),
            "", "0.00000", inputs=False)
    ch = line_chart(s, (1, r0 + 1, r0 + len(QNN_X)), (2, r0 + 1, r0 + len(QNN_X)), "Target and network", "x", "")
    from openpyxl.chart import Reference as Rf
    ch.add_data(Rf(s.ws, min_col=3, min_row=r0 + 1, max_row=r0 + len(QNN_X)), titles_from_data=False)
    s.ws.add_chart(ch, f"J{top + 12}")
    s.heading("How the training went (computed when the workbook was written)")
    h0 = s.row
    for k, h in enumerate(("Epoch", "a1", "a2", "a3", "Loss")):
        s.put(f"{'ABCDE'[k]}{h0}", h, BOLD)
    for i, (ep, a, b_, l) in enumerate(hist):
        rr = h0 + 1 + i
        s.put(f"A{rr}", ep, fmt="0")
        for k in range(3):
            s.put(f"{'BCD'[k]}{rr}", round(a[k], 4), fmt="0.0000")
        s.put(f"E{rr}", round(l, 5), fmt="0.00000")
    s.row = h0 + len(hist) + 1
    s.para(f"Epoch 0 had scales 1, 1, 1 and angles {', '.join(str(v) for v in QNN_B0)}.", NOTE)
    s.tries([
        ("Set all three scales to 0.", "The input no longer enters: the network outputs a constant."),
        ("Set a2 and a3 to 0.", "One upload only: the output is a single cosine-like wave, which cannot match the "
         "target as well. Re-uploading is what makes the model expressive."),
        ("Change the target in column B (for example 0.8*x).", "The trained weights no longer fit: a network must "
         "be trained for each task.")])
    s.heading("What to notice")
    s.bullets([
        "One qubit with re-uploading is a sum of a few sines and cosines of x: a Fourier series whose frequencies "
        "the scales set. That is why it can fit a sine well.",
        "Gradients for the angles come from the parameter-shift rule; for the scales, which multiply x, the rule "
        "needs one shift per upload, so finite differences were used in the training."])
    s.page()
    return s



# ==================================================================== QPCA
PCA_DATA = ((1.2, 0.9), (2.1, 1.8), (0.4, 0.6), (3.0, 2.2), (1.8, 1.1), (2.6, 2.4), (0.9, 0.4), (1.5, 1.6),
            (2.9, 2.7), (0.6, 0.9), (2.2, 1.4), (1.1, 1.3))


def cov2(pts):
    n = len(pts)
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts) / (n - 1)
    syy = sum((p[1] - my) ** 2 for p in pts) / (n - 1)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pts) / (n - 1)
    return sxx, sxy, syy


def qpca(book):
    s = Sheet(book, "QPCA", "Quantum principal component analysis (QPCA)",
              "Finds the directions in which data vary most (the principal components): the top eigenvectors of "
              "the covariance matrix, treated as a quantum state, a density matrix.")
    s.heading("What it is for")
    s.para("Principal component analysis compresses data to the few directions that carry most of the variance. "
           "Lloyd, Mohseni and Rebentrost proposed QPCA: a covariance matrix divided by its trace is a density "
           "matrix rho, and phase estimation of exp(-i rho t) reveals its large eigenvalues and eigenvectors, for "
           "huge matrices given as quantum states. This sheet uses the variational version: VQE finds the top "
           "eigenvector of rho.")
    s.heading("The idea in plain words")
    s.bullets([
        "The covariance matrix of 2-dimensional data is 2 x 2: one qubit. Divided by its trace it is rho, with "
        "eigenvalues that add up to 1: the shares of the variance.",
        "rho as a Hamiltonian: rho = (I + r_x X + r_z Z) / 2 (no Y: it is real). The largest eigenvalue of rho is "
        "the lowest energy of -rho.",
        "QVQE with the ansatz RY(p0) finds it; the state cos(p0/2)|0> + sin(p0/2)|1> is the first principal "
        "component as a direction (cos, sin).",
        "Compare with the classical eigenvector, computed by formulas."])
    s.heading("Inputs: 12 points")
    d0 = s.row
    s.table("A", d0, ("Point", "x", "y"), [])
    for k, (x, y) in enumerate(PCA_DATA):
        s.put(f"A{d0 + 1 + k}", k, fmt="0")
        s.inp(f"B{d0 + 1 + k}", x, "0.00")
        s.inp(f"C{d0 + 1 + k}", y, "0.00")
    n = len(PCA_DATA)
    xs, ys = f"$B${d0 + 1}:$B${d0 + n}", f"$C${d0 + 1}:$C${d0 + n}"
    s.row = d0 + n + 1
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    sxx, sxy, syy = cov2(PCA_DATA)
    tr = sxx + syy
    cxx = s.field("Variance of x", F(f"VAR({xs})", sxx), "", "0.0000", inputs=False)
    cyy = s.field("Variance of y", F(f"VAR({ys})", syy), "", "0.0000", inputs=False)
    cxy = s.field("Covariance", F(f"COVAR({xs},{ys})*{n}/{n - 1}", sxy), "", "0.0000", inputs=False)
    top = 4
    s.put(f"J{top - 1}", "-rho as a Hamiltonian: rho = covariance / trace", BOLD)
    T = f"({A(cxx)}+{A(cyy)})"
    for k, (ps, fx, v) in enumerate((("I", f"-0.5", -0.5), ("X", f"-{A(cxy)}/{T}", -sxy / tr),
                                     ("Z", f"-({A(cxx)}-{A(cyy)})/(2*{T})", -(sxx - syy) / (2 * tr)))):
        s.put(f"K{top + k}", ps, MONO)
        s.put(f"L{top + k}", F(fx, v), fmt="0.0000")
    ham = f"$K${top}:$L${top + 2}"
    s.put(f"K{top + 4}", "ry 0 p0", MONO)
    s.put(f"J{top + 4}", "the ansatz", NOTE)
    s.put(f"K{top + 5}", 1)
    s.put(f"J{top + 5}", "start", NOTE)
    s.put(f"J{top + 7}", "QVQE: lowest energy of -rho, p0", BOLD)
    lam = (sxx + syy) / 2 + math.sqrt(((sxx - syy) / 2) ** 2 + sxy ** 2)
    ang = math.atan2(lam - sxx, sxy)                  # direction of the eigenvector (sxy, lam - sxx)
    vx, vy = math.cos(ang), math.sin(ang)

    def check(res):
        e, p = res[0]
        assert abs(-e - lam / tr) < 1e-7, (e, lam / tr)
        dx, dy = math.cos(p / 2), math.sin(p / 2)
        assert abs(abs(dx * vx + dy * vy) - 1) < 1e-6, (dx, dy, vx, vy)
        return f"QPCA: largest eigenvalue of rho {-e:.4f} ({-e:.0%} of the variance), direction ({abs(dx):.3f}, {abs(dy):.3f})"
    s.call(f"K{top + 8}:L{top + 8}", "QVQE", [R(ham), R(f"$K${top + 4}"), R(f"$K${top + 5}"), R(A(b))], check,
           fmt="0.0000")
    vq = lambda: book.result("QPCA", f"K{top + 8}")[0]
    s.heading("Result")
    sh_ = s.field("Share of the variance on PC 1", F(f"-$K${top + 8}", lambda r: -vq()[0]), "the largest eigenvalue of "
                  "rho", "0.0%", inputs=False)
    q1 = s.field("PC 1 from the quantum state: x", F(f"COS($L${top + 8}/2)", lambda r: math.cos(vq()[1] / 2)), "", "0.0000",
                 inputs=False)
    q2 = s.field("y", F(f"SIN($L${top + 8}/2)", lambda r: math.sin(vq()[1] / 2)), "", "0.0000", inputs=False)
    lm = s.field("Classical largest eigenvalue", F(f"({A(cxx)}+{A(cyy)})/2+SQRT((({A(cxx)}-{A(cyy)})/2)^2+{A(cxy)}^2)", lam),
                 "of the covariance", "0.0000", inputs=False)
    c1 = s.field("Classical PC 1: x", F(f"{A(cxy)}/SQRT({A(cxy)}^2+({A(lm)}-{A(cxx)})^2)", vx), "", "0.0000",
                 inputs=False)
    s.field("y", F(f"({A(lm)}-{A(cxx)})/SQRT({A(cxy)}^2+({A(lm)}-{A(cxx)})^2)", vy), "", "0.0000", inputs=False)
    s.field("Agreement |quantum . classical|", F(f"ABS({A(q1)}*{A(c1)}+{A(q2)}*$B${int(c1[1:]) + 1})",
                                                 lambda r: abs(math.cos(vq()[1] / 2) * vx + math.sin(vq()[1] / 2) * vy)),
            "1 means the same direction (a sign may differ)", "0.000000", inputs=False)
    # the line of PC 1 through the mean, for the chart
    l0 = s.row + 1
    mx = sum(p[0] for p in PCA_DATA) / n
    my = sum(p[1] for p in PCA_DATA) / n
    s.put(f"A{l0}", "PC 1 line", BOLD)
    for k, t_ in enumerate((-1.8, 1.8)):
        s.put(f"B{l0 + k}", F(f"AVERAGE({xs})+{t_}*{A(q1)}", lambda r, t_=t_: mx + t_ * math.cos(vq()[1] / 2)), fmt="0.00")
        s.put(f"C{l0 + k}", F(f"AVERAGE({ys})+{t_}*{A(q2)}", lambda r, t_=t_: my + t_ * math.sin(vq()[1] / 2)), fmt="0.00")
    s.row = l0 + 3
    ch = ScatterChart()
    ch.style = 13
    se = Series(Reference(s.ws, min_col=3, min_row=d0 + 1, max_row=d0 + n), Reference(s.ws, min_col=2, min_row=d0 + 1,
                                                                                      max_row=d0 + n), title="Data")
    se.marker.symbol = "circle"
    se.graphicalProperties.line.noFill = True
    ch.series.append(se)
    se2 = Series(Reference(s.ws, min_col=3, min_row=l0, max_row=l0 + 1), Reference(s.ws, min_col=2, min_row=l0,
                                                                                   max_row=l0 + 1), title="PC 1")
    ch.series.append(se2)
    finish(ch, "Data and the first principal component", "x", "y", 12, 8)
    s.ws.add_chart(ch, f"J{top + 11}")
    s.tries([
        ("Make the data a cloud without direction (type y values unrelated to x).", "The share of PC 1 drops "
         "towards 50%: no direction is special."),
        ("Make y exactly equal to x.", "PC 1 carries 100% of the variance, along the diagonal (0.707, 0.707)."),
        ("Set Backend to simulator.", "The energy is measured: the direction found is close, not exact.")])
    s.heading("What to notice")
    s.bullets([
        "rho has trace 1, so its eigenvalues are the shares of the variance: QPCA reads 'how important' and 'which "
        "direction' from the same state.",
        "The original QPCA needs many copies of rho and phase estimation; its exponential speed-up assumes the data "
        "already live in quantum memory. Dequantized classical algorithms match it in some settings."])
    s.page()
    return s


# ==================================================================== QGAN
GAN_SIG = 1.3
GAN_MU = 2.5
GAN_SNAP = (0, 25, 100, 400)


def gan_target():
    raw = [math.exp(-((k - GAN_MU) ** 2) / (2 * GAN_SIG ** 2)) for k in range(8)]
    return [r / sum(raw) for r in raw]


def gan_rows(t):
    return [("ry", 0, t[0]), ("ry", 1, t[1]), ("ry", 2, t[2]), ("cx", 0, 1), ("cx", 1, 2), ("ry", 0, t[3]),
            ("ry", 1, t[4]), ("ry", 2, t[5])]


def gan_train():
    T = gan_target()
    sig = lambda z: 1 / (1 + math.exp(-z))
    t, d, snaps = [0.1] * 6, [0.0] * 8, {}
    for it in range(max(GAN_SNAP) + 1):
        p = simulate(gan_rows(t), 3)
        if it in GAN_SNAP:
            snaps[it] = ([round(v, 4) for v in t], sum(a * math.log(a / max(b, 1e-12)) for a, b in zip(T, p)))
        for _ in range(3):
            d = [di + 0.5 * (T[k] * (1 - sig(di)) - p[k] * sig(di)) for k, di in enumerate(d)]
        g = []
        for k in range(6):
            tp, tm = list(t), list(t)
            tp[k] += math.pi / 2
            tm[k] -= math.pi / 2
            pp, pm = simulate(gan_rows(tp), 3), simulate(gan_rows(tm), 3)
            g.append(sum(-(pp[x] - pm[x]) / 2 * math.log(sig(d[x])) for x in range(8)))
        t = [a - 0.4 * b for a, b in zip(t, g)]
    return snaps


def qgan(book):
    s = Sheet(book, "QGAN", "A quantum generative adversarial network (QGAN)",
              "A quantum circuit (the generator) learns to produce samples that look like the data, trained against a "
              "classical discriminator that tries to tell them apart.")
    s.heading("What it is for")
    s.para("Generative models learn a probability distribution from samples. In a QGAN the generator is a circuit: "
           "measuring it draws a sample, and its distribution is the Born rule's |amplitude|^2. A trained "
           "generator can load a distribution into a quantum state, the first step of quantum Monte Carlo methods "
           "(option pricing in the Finance workbook). Here: a bell-shaped distribution over 8 values, 3 qubits.")
    s.heading("The idea in plain words")
    s.bullets([
        "Generator: RY on each qubit, a chain of CNOTs, RY again: 6 angles. Its outcomes 0-7 are the samples.",
        "Discriminator: for each value x a number D(x) between 0 and 1, 'how much x looks like real data'. It "
        "learns to give real-looking values high D and generated ones low D.",
        "They take turns: the discriminator improves, then the generator changes its angles (parameter-shift "
        "gradients) to raise D on its samples. At the balance point the generator reproduces the data.",
        "The training ran when this workbook was written; the table keeps four snapshots. Pick one: its circuit runs "
        "and the chart compares it with the target."])
    s.heading("Inputs")
    snaps = gan_train()
    tgt = gan_target()
    t0 = s.row
    s.table("A", t0, ("Value", "Target"), [])
    for k in range(8):
        s.put(f"A{t0 + 1 + k}", k, fmt="0")
        s.put(f"B{t0 + 1 + k}", F(f"EXP(-((A{t0 + 1 + k}-{GAN_MU})^2)/(2*{GAN_SIG}^2))/SUMPRODUCT(EXP(-((A${t0 + 1}:A${t0 + 8}-"
                                  f"{GAN_MU})^2)/(2*{GAN_SIG}^2)))".replace("A$", "$A$"), tgt[k]), fmt="0.000")
    s.row = t0 + 10
    s.para("The target: a normal curve with mean 2.5 and width 1.3, over 0-7.", NOTE)
    s.heading("The training snapshots")
    h0 = s.row
    for k, h in enumerate(("Step", "a1", "a2", "a3", "a4", "a5", "a6", "KL")):
        s.put(f"{'ABCDEFGH'[k]}{h0}", h, BOLD)
    for i, it in enumerate(GAN_SNAP):
        rr = h0 + 1 + i
        s.put(f"A{rr}", it, fmt="0")
        for k in range(6):
            s.put(f"{get_column_letter(2 + k)}{rr}", snaps[it][0][k], fmt="0.0000")
        s.put(f"H{rr}", round(snaps[it][1], 4), fmt="0.0000")
    s.row = h0 + len(GAN_SNAP) + 1
    s.para("KL: the Kullback-Leibler divergence of the target from the generator, 0 for a perfect match.", NOTE)
    pick = s.field("Run the generator of step", GAN_SNAP[-1], "", "0", choices=GAN_SNAP)
    b, sh = s.settings()
    top = 4
    sel = lambda k: F(f"INDEX(${get_column_letter(2 + k)}${h0 + 1}:${get_column_letter(2 + k)}${h0 + len(GAN_SNAP)},"
                      f"MATCH({A(pick)},$A${h0 + 1}:$A${h0 + len(GAN_SNAP)},0))", snaps[GAN_SNAP[-1]][0][k])
    blocks = [("Generator layer 1: RY on each qubit", [("ry", q, sel(q)) for q in range(3)]),
              ("Entangle: a chain of CNOTs", [("cx", 0, 1), ("cx", 1, 2)]),
              ("Generator layer 2: RY on each qubit", [("ry", q, sel(3 + q)) for q in range(3)])]
    gates, last = s.circuit(blocks, top, "The generator")
    s.heading("Samples of the generator")
    r0 = s.row
    s.table("A", r0, ("Value", "Outcome", "Count", "Generated", "Target"), [])
    for k in range(8):
        rr = r0 + 1 + k
        s.put(f"A{rr}", k, fmt="0")
        s.put(f"B{rr}", bits(k, 3), NOTE)
        s.put(f"D{rr}", F(f"IF({A(sh)}=0,0,C{rr}/{A(sh)})", None), fmt="0.0%")
        s.put(f"E{rr}", F(f"B{t0 + 1 + k}", tgt[k]), fmt="0.0%")
    p_final = simulate(gan_rows(snaps[GAN_SNAP[-1]][0]), 3)

    def check(res):
        got = [r_[0] / 1000 for r_ in res]
        assert all(abs(g - p) < 0.05 for g, p in zip(got, p_final)), (got, p_final)
        assert snaps[GAN_SNAP[-1]][1] < 0.02
        return f"QGAN: the trained generator's samples follow the target (KL {snaps[GAN_SNAP[-1]][1]:.4f})"
    s.call(f"C{r0 + 1}:C{r0 + 8}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$B${r0 + 1}:$B${r0 + 8}")], check, fmt="0")
    s.row = r0 + 9
    s.field("KL divergence of these samples", F(f"SUMPRODUCT(E{r0 + 1}:E{r0 + 8},LN(E{r0 + 1}:E{r0 + 8}/"
                                                 f"(D{r0 + 1}:D{r0 + 8}+0.0001)))", None), "near 0: a good match",
            "0.000", inputs=False)
    s.bars(f"J{last + 3}", (1, r0 + 1, r0 + 8), (4, r0 + 1, r0 + 8), "Generated", "Value", "Share", width=14, height=7,
           series=[(5, r0 + 1, r0 + 8, "Target")], name="Generated")
    s.tries([
        ("Pick step 0, 25, 100, 400 in turn.", "At step 0 the generator outputs almost only 0; at 25 it has spread "
         "out; by 400 it matches the bell shape."),
        ("Change one angle of step 400 a little.", "The distribution shifts: the generator's knowledge is in its "
         "6 angles."),
        ("Change the target's width in the formulas (1.3).", "The generator no longer matches: it would have to be "
         "trained again.")])
    s.heading("What to notice")
    s.bullets([
        "With 3 qubits the generator could be any distribution over 8 values; the point of QGANs is n qubits for 2^n "
        "values, with circuits much smaller than the table of probabilities.",
        "Adversarial training can oscillate or collapse onto a few values ('mode collapse'), as with classical GANs."])
    s.page()
    return s



# ==================================================================== Boltzmann machine
BM_J = ((0, 1, -0.8), (1, 2, 0.5), (0, 2, 0.3))
BM_H = (0.4, -0.2, 0.1)
BM_DATA_J, BM_DATA_H = ((0, 1, -1.0), (1, 2, 0.6), (0, 2, 0.0)), (0.5, -0.3, 0.2)
BM_RATE = 0.5


def bm_probs(J, h):
    w = []
    for x in range(8):
        sp = [1 - 2 * (x >> q & 1) for q in range(3)]
        e = sum(c * sp[i] * sp[j] for i, j, c in J) + sum(h[q] * sp[q] for q in range(3))
        w.append(math.exp(-e))
    z = sum(w)
    return [v / z for v in w]


def bm_angles(p):
    """the angles of the tree that prepares sqrt(p): q0, then q1 given q0, then q2 given (q0, q1)"""
    a0 = 2 * math.asin(math.sqrt(sum(p[x] for x in range(8) if x & 1)))
    a1 = {}
    for b0 in (0, 1):
        tot = sum(p[x] for x in range(8) if (x & 1) == b0)
        a1[b0] = 2 * math.asin(math.sqrt(sum(p[x] for x in range(8) if (x & 1) == b0 and x >> 1 & 1) / tot))
    a2 = {}
    for b0 in (0, 1):
        for b1 in (0, 1):
            tot = sum(p[x] for x in range(8) if (x & 1) == b0 and (x >> 1 & 1) == b1)
            a2[b0, b1] = 2 * math.asin(math.sqrt(sum(p[x] for x in range(8) if (x & 1) == b0 and (x >> 1 & 1) == b1
                                                     and x >> 2 & 1) / tot))
    return a0, a1, a2


def boltzmann(book):
    s = Sheet(book, "Boltzmann machine", "A Boltzmann machine with a quantum sampler",
              "A Boltzmann machine models data with an energy E(x): p(x) is proportional to exp(-E(x)). Learning "
              "needs samples of the model; a quantum circuit can produce them.")
    s.heading("What it is for")
    s.para("Boltzmann machines are probabilistic models: spins with couplings J and fields h give each pattern x an "
           "energy, and low energies are likely. Training compares correlations in the data with those of the "
           "model, and the model's correlations need samples, which is slow classically (Markov chains). Quantum "
           "Boltzmann machines add quantum terms to E and sample with quantum hardware; this sheet keeps the classical "
           "model and uses a circuit that prepares the 'qsample' sum of sqrt(p(x)) |x>: measuring it samples p.")
    s.heading("The idea in plain words")
    s.bullets([
        "Three spins s = +1 or -1 (bit 0 is s = +1). E(x) = sum J_ij s_i s_j + sum h_i s_i; p(x) = exp(-E) / Z.",
        "The circuit: RY on qubit 0 sets P(x0 = 1); controlled RYs on qubit 1 set P(x1 = 1 | x0); doubly controlled "
        "RYs on qubit 2 (with helper qubit 3) set P(x2 = 1 | x0, x1). Formulas compute the 7 angles from p.",
        "QCOUNTS samples it. From the samples, the model's correlations <s_i s_j> and <s_i>.",
        "Learning: each parameter moves by rate x (model correlation - data correlation): the gradient of the log-"
        "likelihood. The last table suggests the next values."])
    s.heading("Inputs: the model")
    j0 = s.row
    s.table("A", j0, ("Spin i", "Spin j", "Coupling J"), [])
    for k, (i, j, c) in enumerate(BM_J):
        s.put(f"A{j0 + 1 + k}", i, fmt="0")
        s.put(f"B{j0 + 1 + k}", j, fmt="0")
        s.inp(f"C{j0 + 1 + k}", c, "0.00")
    h0 = j0 + 5
    s.table("A", h0, ("Spin", "Field h"), [])
    for q in range(3):
        s.put(f"A{h0 + 1 + q}", q, fmt="0")
        s.inp(f"B{h0 + 1 + q}", BM_H[q], "0.00")
    s.row = h0 + 5
    b, sh = s.settings(shots=4000)
    p = bm_probs(BM_J, BM_H)
    a0, a1, a2 = bm_angles(p)
    s.heading("The model's probabilities, by formulas")
    t0 = s.row
    s.table("A", t0, ("x", "Bits", "s0", "s1", "s2", "Energy", "exp(-E)", "p(x)"), [])
    for x in range(8):
        rr = t0 + 1 + x
        s.put(f"A{rr}", x, fmt="0")
        s.put(f"B{rr}", bits(x, 3), MONO)
        for q in range(3):
            s.put(f"{'CDE'[q]}{rr}", F(f"1-2*MOD(INT(A{rr}/{2 ** q}),2)", 1 - 2 * (x >> q & 1)), fmt="0")
        sp = [1 - 2 * (x >> q & 1) for q in range(3)]
        e = sum(c * sp[i] * sp[j] for i, j, c in BM_J) + sum(BM_H[q] * sp[q] for q in range(3))
        ef = "+".join(f"$C${j0 + 1 + k}*{'CDE'[i]}{rr}*{'CDE'[j]}{rr}" for k, (i, j, _) in enumerate(BM_J)) + "+" + \
            "+".join(f"$B${h0 + 1 + q}*{'CDE'[q]}{rr}" for q in range(3))
        s.put(f"F{rr}", F(ef, e), fmt="0.00")
        s.put(f"G{rr}", F(f"EXP(-F{rr})", math.exp(-e)), fmt="0.000")
        s.put(f"H{rr}", F(f"G{rr}/SUM($G${t0 + 1}:$G${t0 + 8})", p[x]), fmt="0.000")
    s.row = t0 + 10
    P = f"$H${t0 + 1}:$H${t0 + 8}"
    pr = lambda x: f"$H${t0 + 1 + x}"
    # angles, at the right of the circuit
    top = 4
    q1 = lambda b0: "+".join(pr(x) for x in range(8) if (x & 1) == b0 and x >> 1 & 1)
    q1t = lambda b0: "+".join(pr(x) for x in range(8) if (x & 1) == b0)
    q2 = lambda b0, b1: "+".join(pr(x) for x in range(8) if (x & 1) == b0 and (x >> 1 & 1) == b1 and x >> 2 & 1)
    q2t = lambda b0, b1: "+".join(pr(x) for x in range(8) if (x & 1) == b0 and (x >> 1 & 1) == b1)
    ang0 = F(f"2*ASIN(SQRT({'+'.join(pr(x) for x in range(8) if x & 1)}))", a0)
    ang1 = {b0: F(f"2*ASIN(SQRT(({q1(b0)})/({q1t(b0)})))", a1[b0]) for b0 in (0, 1)}
    ang2 = {(b0, b1): F(f"2*ASIN(SQRT(({q2(b0, b1)})/({q2t(b0, b1)})))", a2[b0, b1]) for b0 in (0, 1) for b1 in (0, 1)}

    def cry_rows(theta, c, t):
        h = F(f"({theta.text[1:]})/2", theta.value / 2)
        mh = F(f"-({theta.text[1:]})/2", -theta.value / 2)
        return [("ry", t, h), ("cx", c, t), ("ry", t, mh), ("cx", c, t)]
    blocks = [("Qubit 0 is 1 with probability P(x0 = 1)", [("ry", 0, ang0)]),
              ("Qubit 1, if qubit 0 is 1", cry_rows(ang1[1], 0, 1)),
              ("Qubit 1, if qubit 0 is 0 (X around the control)", [("x", 0)] + cry_rows(ang1[0], 0, 1) + [("x", 0)])]
    model_rows = [("ry", 0, a0)] + [(g, a, v.value if isinstance(v, type(ang0)) else v) for g, a, v in cry_rows(ang1[1], 0, 1)]
    for b0 in (0, 1):
        for b1 in (0, 1):
            xs = [f"x {q}" for q, bb in ((0, b0), (1, b1)) if bb == 0]
            pre = [(x_,) for x_ in xs]
            rows = pre + [("ccx 0 1 3",)] + cry_rows(ang2[b0, b1], 3, 2) + [("ccx 0 1 3",)] + pre
            blocks.append((f"Qubit 2, if qubits 0, 1 are {b0}, {b1} (helper qubit 3)", rows))
    gates, last = s.circuit(blocks, top, "The sampler: it prepares sum of sqrt(p(x)) |x>")
    # model: assemble
    mrows = []
    for _, rows in blocks:
        for r_ in rows:
            mrows.append(tuple(v.value if hasattr(v, "value") else v for v in r_))
    probs = simulate(mrows, 4)
    assert all(abs(probs[x] - p[x]) < 1e-9 for x in range(8)), (probs[:8], p)
    s.heading("Samples of the circuit")
    r0 = s.row
    s.table("A", r0, ("x", "Outcome", "Count", "Sampled", "Model p(x)"), [])
    for x in range(8):
        rr = r0 + 1 + x
        s.put(f"A{rr}", x, fmt="0")
        s.put(f"B{rr}", "0" + bits(x, 3), NOTE)
        s.put(f"D{rr}", F(f"IF({A(sh)}=0,0,C{rr}/{A(sh)})", None), fmt="0.0%")
        s.put(f"E{rr}", F(f"H{t0 + 1 + x}", p[x]), fmt="0.0%")

    def check(res):
        got = [r_[0] / 4000 for r_ in res]
        assert all(abs(g - q) < 0.03 for g, q in zip(got, p)), (got, p)
        return "Boltzmann machine: the circuit's samples follow p(x) within 3 points (4000 shots)"
    s.call(f"C{r0 + 1}:C{r0 + 8}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$B${r0 + 1}:$B${r0 + 8}")], check, fmt="0")
    s.row = r0 + 9
    # learning
    s.heading("Learning from data: one step")
    pdat = bm_probs(BM_DATA_J, BM_DATA_H)
    counts = [round(1000 * v) for v in pdat]
    l0 = s.row
    s.table("A", l0, ("x", "Data count"), [])
    for x in range(8):
        s.put(f"A{l0 + 1 + x}", x, fmt="0")
        s.inp(f"B{l0 + 1 + x}", counts[x], "0")
    s.row = l0 + 10
    s.para("The data: 1000 observed patterns (counts typed in; here drawn from a Boltzmann machine with other "
           "parameters).", NOTE)
    cnt = f"$B${l0 + 1}:$B${l0 + 8}"
    smp = f"$D${r0 + 1}:$D${r0 + 8}"
    g0 = s.row
    s.table("A", g0, ("Parameter", "Data <.>", "Model <.> (samples)", "Gradient", "Next value"), [])
    pars = [(f"J{i}{j}", f"$C${j0 + 1 + k}", (i, j)) for k, (i, j, _) in enumerate(BM_J)] + \
           [(f"h{q}", f"$B${h0 + 1 + q}", (q,)) for q in range(3)]
    for k, (name, cell, idx) in enumerate(pars):
        rr = g0 + 1 + k
        sp = lambda q: f"$" + "CDE"[q] + f"${t0 + 1}:$" + "CDE"[q] + f"${t0 + 8}"
        prod = "*".join(sp(q) for q in idx)
        s.put(f"A{rr}", name, BOLD)
        dv = sum(pdat_[x] * math.prod(1 - 2 * (x >> q & 1) for q in idx) for x, pdat_ in [(x, [c / sum(counts) for c in counts]) for x in range(8)])
        s.put(f"B{rr}", F(f"SUMPRODUCT({cnt},{prod})/SUM({cnt})", dv), fmt="0.000")
        s.put(f"C{rr}", F(f"SUMPRODUCT({smp},{prod})", None), fmt="0.000")
        s.put(f"D{rr}", F(f"C{rr}-B{rr}", None), fmt="0.000")
        s.put(f"E{rr}", F(f"{cell}+{BM_RATE}*D{rr}", None), fmt="0.000")
    s.row = g0 + len(pars) + 1
    s.field("Log-likelihood of the data per pattern", F(f"SUMPRODUCT({cnt},LN({P}))/SUM({cnt})",
                                                         sum(c * math.log(q) for c, q in zip(counts, p)) / sum(counts)),
            "higher is better", "0.0000", inputs=False)
    s.para("Copy the Next values into the yellow cells (as values) and recalculate: the log-likelihood rises. Repeat "
           "to train. The gradient of log p for a coupling is <s_i s_j>_model - <s_i s_j>_data, since p = exp(-E)/Z.",
           NOTE)
    s.tries([
        ("Do three learning steps by copying the Next values.", "The log-likelihood rises, from about -1.654 to "
         "-1.625, towards -1.619 of the parameters the data came from (J01 -1, J12 0.6, J02 0, h 0.5, -0.3, 0.2); "
         "the parameters creep towards them."),
        ("Set Shots to 200.", "The model correlations get noisy, and so do the steps: sampling cost is what makes "
         "Boltzmann machines slow to train."),
        ("Set all couplings and fields to 0.", "p is uniform (1/8 each), and the circuit is H on every qubit in "
         "disguise.")])
    s.heading("What to notice")
    s.bullets([
        "Here the formulas know p, so the circuit is not needed to compute it; the point is the sampler. For many "
        "spins p cannot be listed, and a quantum sampler (or annealer) is one proposed way to draw from it.",
        "In a quantum Boltzmann machine the energy gets transverse-field terms (X's), and the model is the Gibbs "
        "state of a quantum Hamiltonian."])
    s.page()
    return s


# ==================================================================== clustering
CL_PTS = ((0.6, 0.9), (0.9, 1.2), (0.5, 1.3), (1.0, 0.7), (0.8, 1.0), (2.3, 2.1), (2.6, 1.8), (2.1, 2.4),
          (2.5, 2.3), (2.2, 1.7))
CL_START = ((1.5, 0.4), (1.4, 1.6))
CL_ITER = 3


def cluster_path():
    cents, out = [list(c) for c in CL_START], []
    for it in range(CL_ITER):
        f = [[kernel(p, c) for c in cents] for p in CL_PTS]
        lab = [0 if a >= b_ else 1 for a, b_ in f]
        out.append((([list(c) for c in cents]), f, lab))
        new = []
        for k in range(2):
            mem = [p for p, l in zip(CL_PTS, lab) if l == k]
            new.append([sum(p[0] for p in mem) / len(mem), sum(p[1] for p in mem) / len(mem)] if mem else cents[k])
        cents = new
    out.append(([list(c) for c in cents], None, None))
    return out


def clustering(book):
    s = Sheet(book, "Clustering", "Quantum clustering: k-means with a quantum similarity",
              "Groups points into clusters around centres; the similarity between a point and a centre is the "
              "fidelity of their quantum states, measured by the kernel circuit.")
    s.heading("What it is for")
    s.para("k-means puts each point in the cluster of its nearest centre, then moves each centre to the mean of its "
           "points, and repeats. Quantum k-means measures 'nearest' with quantum states: with amplitude encoding "
           "the distance between long vectors comes from a short circuit (swap test), the proposed speed-up. Here "
           "the fidelity of the feature map of the Kernel estimation sheet decides.")
    s.heading("The idea in plain words")
    s.bullets([
        "Two centres start at the yellow positions. For every point and centre, QENERGY measures the fidelity F "
        "(one call, 20 pairs, per iteration).",
        "Each point joins the centre with the larger F. The new centres are the means of their points (AVERAGEIF).",
        "The next iteration measures again with the new centres. Three iterations are enough here."])
    s.heading("Inputs")
    d0 = s.row
    s.table("A", d0, ("Point", "x1", "x2"), [])
    for k, (x, y) in enumerate(CL_PTS):
        s.put(f"A{d0 + 1 + k}", k, fmt="0")
        s.inp(f"B{d0 + 1 + k}", x, "0.00")
        s.inp(f"C{d0 + 1 + k}", y, "0.00")
    n = len(CL_PTS)
    s.row = d0 + n + 1
    c0 = s.row
    s.table("A", c0, ("Start centre", "x1", "x2"), [])
    for k, (x, y) in enumerate(CL_START):
        s.put(f"A{c0 + 1 + k}", k, fmt="0")
        s.inp(f"B{c0 + 1 + k}", x, "0.00")
        s.inp(f"C{c0 + 1 + k}", y, "0.00")
    s.row = c0 + 3
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    obs, ans, nxt = kernel_circuit(s)
    path = cluster_path()
    xs, ys = f"$B${d0 + 1}:$B${d0 + n}", f"$C${d0 + 1}:$C${d0 + n}"
    cent_rows = [c0 + 1]                          # where the centres of each iteration are
    p0 = 5
    for it in range(CL_ITER):
        cents, f, lab = path[it]
        s.heading(f"Iteration {it + 1}")
        i0 = s.row
        crow = cent_rows[-1]
        # parameter rows at the right
        col = 16 + 6 * it
        cc = [get_column_letter(col + k) for k in range(5)]
        s.put(f"{cc[0]}{p0 - 2}", f"Iteration {it + 1}: point x centre pairs, F", BOLD)
        for h, c_ in zip(("x1", "x2", "c1", "c2", "F"), cc):
            s.put(f"{c_}{p0 - 1}", h, BOLD)
        for i in range(n):
            for k in range(2):
                rr = p0 + 2 * i + k
                s.put(f"{cc[0]}{rr}", F(f"$B${d0 + 1 + i}", CL_PTS[i][0]), NOTE, fmt="0.00")
                s.put(f"{cc[1]}{rr}", F(f"$C${d0 + 1 + i}", CL_PTS[i][1]), NOTE, fmt="0.00")
                s.put(f"{cc[2]}{rr}", F(f"$B${crow + k}", cents[k][0]), NOTE, fmt="0.00")
                s.put(f"{cc[3]}{rr}", F(f"$C${crow + k}", cents[k][1]), NOTE, fmt="0.00")
        fl = [f[i][k] for i in range(n) for k in range(2)]

        def check(res, fl=fl, it=it):
            got = [r_[0] for r_ in res]
            assert all(abs(g - e) < 1e-9 for g, e in zip(got, fl))
            return f"Clustering: iteration {it + 1}, 20 fidelities equal to the model's" if it == CL_ITER - 1 else None
        s.call(f"{cc[4]}{p0}:{cc[4]}{p0 + 2 * n - 1}", "QENERGY", [R(obs), R(ans), R(f"${cc[0]}${p0}:${cc[3]}${p0 + 2 * n - 1}"),
                                                               None, R(A(b))], check, fmt="0.000")
        s.table("A", i0, ("Point", "F to centre 0", "F to centre 1", "Cluster"), [])
        for i in range(n):
            rr = i0 + 1 + i
            s.put(f"A{rr}", i, fmt="0")
            s.put(f"B{rr}", F(f"{cc[4]}{p0 + 2 * i}", f[i][0]), fmt="0.000")
            s.put(f"C{rr}", F(f"{cc[4]}{p0 + 2 * i + 1}", f[i][1]), fmt="0.000")
            s.put(f"D{rr}", F(f"IF(B{rr}>=C{rr},0,1)", lab[i]), fmt="0")
        nc = i0 + n + 1
        s.put(f"A{nc}", "New centre", BOLD)
        s.put(f"B{nc}", "x1", BOLD)
        s.put(f"C{nc}", "x2", BOLD)
        nxt_c = path[it + 1][0]
        lr = f"$D${i0 + 1}:$D${i0 + n}"
        for k in range(2):
            s.put(f"A{nc + 1 + k}", k, fmt="0")
            s.put(f"B{nc + 1 + k}", F(f"IFERROR(AVERAGEIF({lr},{k},{xs}),$B${crow + k})", nxt_c[k][0]), fmt="0.00")
            s.put(f"C{nc + 1 + k}", F(f"IFERROR(AVERAGEIF({lr},{k},{ys}),$C${crow + k})", nxt_c[k][1]), fmt="0.00")
        cent_rows.append(nc + 1)
        s.row = nc + 3
    final = path[-1][0]
    assert path[-2][2] == [0] * 5 + [1] * 5, path[-2][2]
    s.tries([
        ("Move the start centres to (0.5, 2.5) and (2.5, 0.5).", "The first assignment is different, but after an "
         "iteration or two the clusters are the same two groups."),
        ("Move point 4 to (1.6, 1.6), between the groups.", "It joins whichever centre's state it overlaps more: the "
         "quantum similarity, not the straight-line distance, decides."),
        ("Set Backend to simulator.", "Fidelities from shots: points near the middle may switch clusters between "
         "recalculations.")])
    s.heading("What to notice")
    s.bullets([
        "The fidelity is a similarity, 1 for the same point; 'nearest' means the largest F.",
        "The quantum part is only the distance estimate. Its proposed advantage needs data in quantum memory "
        "(amplitude encoding), which is itself an open engineering question."])
    s.page()
    return s


# ==================================================================== linear regression
LR_X = (-0.9, -0.7, -0.5, -0.3, -0.1, 0.1, 0.3, 0.5, 0.7, 0.9)
LR_Y = (-0.48, -0.25, -0.12, 0.21, 0.37, 0.66, 0.82, 1.01, 1.33, 1.52)


def linear_regression(book):
    s = Sheet(book, "Linear regression", "Quantum linear regression: least squares by a quantum linear solver",
              "Fits a straight line y = w0 + w1 x by solving the normal equations, a linear system, with a "
              "variational quantum linear solver.")
    s.heading("What it is for")
    s.para("Least squares is the most used fitting method. Its normal equations (X'X) w = X'y are a linear system; "
           "quantum algorithms for regression (Wiebe-Braun-Lloyd, and variational solvers) prepare the solution w as "
           "a quantum state. Here the system is 2 x 2 (intercept and slope): one qubit.")
    s.heading("The idea in plain words")
    s.bullets([
        "Normal equations: A w = b with A = [[n, sum x], [sum x, sum x^2]] and b = [sum y, sum x y].",
        "VQLS: the state |w> that makes H = A (I - |b><b|) A zero is proportional to the solution, |b> = b / |b|. "
        "QVQE finds it with RY(p0).",
        "The state gives the direction of w; one classical number gives its length: w = |b| |w> / (b' A |w>).",
        "Compare with Excel's INTERCEPT and SLOPE."])
    s.heading("Inputs: 10 points")
    d0 = s.row
    s.table("A", d0, ("x", "y"), [])
    for k, (x, y) in enumerate(zip(LR_X, LR_Y)):
        s.inp(f"A{d0 + 1 + k}", x, "0.00")
        s.inp(f"B{d0 + 1 + k}", y, "0.00")
    n = len(LR_X)
    xs, ys = f"$A${d0 + 1}:$A${d0 + n}", f"$B${d0 + 1}:$B${d0 + n}"
    s.row = d0 + n + 1
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    sx, sxx = sum(LR_X), sum(x * x for x in LR_X)
    sy, sxy = sum(LR_Y), sum(x * y for x, y in zip(LR_X, LR_Y))
    M = [[n, sx], [sx, sxx]]
    r = [sy, sxy]
    m11 = s.field("A11 = n", F(f"COUNT({xs})", n), "", "0.000", inputs=False)
    m12 = s.field("A12 = sum x", F(f"SUM({xs})", sx), "", "0.000", inputs=False)
    m22 = s.field("A22 = sum x^2", F(f"SUMSQ({xs})", sxx), "", "0.000", inputs=False)
    r1 = s.field("b1 = sum y", F(f"SUM({ys})", sy), "", "0.000", inputs=False)
    r2 = s.field("b2 = sum x y", F(f"SUMPRODUCT({xs},{ys})", sxy), "", "0.000", inputs=False)
    hI, hX, hZ = vqls_h(M, r)
    nr = math.hypot(*r)
    top = 4
    s.put(f"J{top - 1}", "VQLS: H = A (I - |b><b|) A, b = (b1, b2) / |b|", BOLD)
    s.put(f"J{top}", "|b|", NOTE)
    s.put(f"K{top}", F(f"SQRT({A(r1)}^2+{A(r2)}^2)", nr), fmt="0.0000")
    s.put(f"J{top + 1}", "b normalised", NOTE)
    s.put(f"K{top + 1}", F(f"{A(r1)}/$K${top}", r[0] / nr), fmt="0.0000")
    s.put(f"L{top + 1}", F(f"{A(r2)}/$K${top}", r[1] / nr), fmt="0.0000")
    b1, b2 = f"$K${top + 1}", f"$L${top + 1}"
    a11, a12, a22 = A(m11), A(m12), A(m22)
    P11, P12, P22 = f"(1-{b1}^2)", f"(-{b1}*{b2})", f"(1-{b2}^2)"
    MP11, MP12 = f"({a11}*{P11}+{a12}*{P12})", f"({a11}*{P12}+{a12}*{P22})"
    MP21, MP22 = f"({a12}*{P11}+{a22}*{P12})", f"({a12}*{P12}+{a22}*{P22})"
    H11, H12, H22 = f"({MP11}*{a11}+{MP12}*{a12})", f"({MP11}*{a12}+{MP12}*{a22})", f"({MP21}*{a12}+{MP22}*{a22})"
    s.put(f"J{top + 3}", "The Hamiltonian", BOLD)
    for i, (ps, fx, v) in enumerate((("I", f"({H11}+{H22})/2", hI), ("X", H12, hX), ("Z", f"({H11}-{H22})/2", hZ))):
        s.put(f"K{top + 4 + i}", ps, MONO)
        s.put(f"L{top + 4 + i}", F(fx, v), fmt="0.000000")
    ham = f"$K${top + 4}:$L${top + 6}"
    s.put(f"K{top + 8}", "ry 0 p0", MONO)
    s.put(f"J{top + 8}", "the ansatz", NOTE)
    s.put(f"K{top + 9}", 1)
    s.put(f"J{top + 9}", "start", NOTE)
    s.put(f"J{top + 11}", "QVQE: energy (0 at the solution), p0", BOLD)
    det = M[0][0] * M[1][1] - M[0][1] ** 2
    w = ((M[1][1] * r[0] - M[0][1] * r[1]) / det, (M[0][0] * r[1] - M[1][0] * r[0]) / det)

    def check(res):
        e, p = res[0]
        psi = (math.cos(p / 2), math.sin(p / 2))
        assert abs(e) < 1e-8 and abs(psi[0] * w[1] - psi[1] * w[0]) < 1e-6 * math.hypot(*w), (res, w)
        return f"Linear regression: VQLS energy {e:.1e}; its state is along w = ({w[0]:.4f}, {w[1]:.4f})"
    s.call(f"K{top + 12}:L{top + 12}", "QVQE", [R(ham), R(f"$K${top + 8}"), R(f"$K${top + 9}"), R(A(b))], check,
           fmt="0.000000")
    vq = lambda: book.result("Linear regression", f"K{top + 12}")[0]
    s.heading("Result")
    q = s.row
    s.field("|w> = (cos(p0/2), sin(p0/2))", F(f"COS($L${top + 12}/2)", lambda res: math.cos(vq()[1] / 2)), "", "0.0000",
            inputs=False)
    s.put(f"C{q}", F(f"SIN($L${top + 12}/2)", lambda res: math.sin(vq()[1] / 2)), fmt="0.0000")
    p1_, p2_ = f"$B${q}", f"$C${q}"
    sc = s.field("Scale |b| / (b' A |w>)", F(f"$K${top}/({b1}*({a11}*{p1_}+{a12}*{p2_})+{b2}*({a12}*{p1_}+{a22}*{p2_}))",
                                             lambda res: None), "", "0.0000", inputs=False)
    book.values[s.name, sc] = (lambda res: nr / ((r[0] / nr) * (M[0][0] * math.cos(vq()[1] / 2) + M[0][1] * math.sin(vq()[1] / 2))
                                              + (r[1] / nr) * (M[0][1] * math.cos(vq()[1] / 2) + M[1][1] * math.sin(vq()[1] / 2))))
    i_q = s.field("Intercept w0 (quantum)", F(f"{A(sc)}*{p1_}", lambda res: w[0]), "", "0.0000", inputs=False)
    s_q = s.field("Slope w1 (quantum)", F(f"{A(sc)}*{p2_}", lambda res: w[1]), "", "0.0000", inputs=False)
    s.field("INTERCEPT (Excel)", F(f"INTERCEPT({ys},{xs})", w[0]), "", "0.0000", inputs=False)
    s.field("SLOPE (Excel)", F(f"SLOPE({ys},{xs})", w[1]), "", "0.0000", inputs=False)
    l0 = s.row + 1
    s.put(f"A{l0}", "Fitted line", BOLD)
    for k, xv in enumerate((-1, 1)):
        s.put(f"A{l0 + 1 + k}", xv, fmt="0")
        s.put(f"B{l0 + 1 + k}", F(f"{A(i_q)}+{A(s_q)}*A{l0 + 1 + k}", lambda res, xv=xv: w[0] + w[1] * xv), fmt="0.00")
    s.row = l0 + 4
    ch = ScatterChart()
    ch.style = 13
    se = Series(Reference(s.ws, min_col=2, min_row=d0 + 1, max_row=d0 + n), Reference(s.ws, min_col=1, min_row=d0 + 1,
                                                                                      max_row=d0 + n), title="Data")
    se.marker.symbol = "circle"
    se.graphicalProperties.line.noFill = True
    ch.series.append(se)
    ch.series.append(Series(Reference(s.ws, min_col=2, min_row=l0 + 1, max_row=l0 + 2),
                            Reference(s.ws, min_col=1, min_row=l0 + 1, max_row=l0 + 2), title="Fit"))
    finish(ch, "Data and the fitted line", "x", "y", 12, 8)
    s.ws.add_chart(ch, f"J{top + 15}")
    s.tries([
        ("Change a few y values.", "The quantum fit and Excel's SLOPE and INTERCEPT move together."),
        ("Make all x values large (add 10 to each).", "A becomes badly conditioned: sum x^2 dwarfs n. Quantum linear "
         "solvers slow down with the condition number, like classical ones; centring the data helps both."),
        ("Set Backend to simulator.", "The state is measured with noise; small errors in the direction become larger "
         "errors in w when A is badly conditioned.")])
    s.heading("What to notice")
    s.bullets([
        "With one feature the system is 2 x 2; with 2^n features it would be n qubits. The proposed speed-ups need "
        "the data matrix as a quantum state and give w as a state, not as numbers.",
        "The same VQLS step appears in the optimization workbook's Interior point sheet: solving linear systems is a "
        "building block across quantum algorithms."])
    s.page()
    return s


def vqls_h(M, r):
    n = math.hypot(*r)
    b = (r[0] / n, r[1] / n)
    P = [[1 - b[0] * b[0], -b[0] * b[1]], [-b[0] * b[1], 1 - b[1] * b[1]]]
    MP = [[sum(M[i][k] * P[k][j] for k in range(2)) for j in range(2)] for i in range(2)]
    H = [[sum(MP[i][k] * M[k][j] for k in range(2)) for j in range(2)] for i in range(2)]
    return (H[0][0] + H[1][1]) / 2, H[0][1], (H[0][0] - H[1][1]) / 2


# ==================================================================== the workbook
INTRO = (
    "Quantum machine learning uses quantum circuits as models or as subroutines of learning algorithms: kernels "
    "measured on a quantum computer, circuits trained like neural networks, quantum samplers and quantum linear "
    "algebra. This workbook runs each idea at a size that a spreadsheet can follow: 1 to 5 qubits and a dozen data "
    "points.",
    "Models with trained weights (VQC, QNN, QGAN) were trained when the workbook was written, with the parameter-shift "
    "rule; their training histories are on the sheets, and the weights are inputs you can change. Everything else is "
    "computed live. Whether quantum machine learning beats classical methods on real data is an open research "
    "question; these sheets show how the methods work, not an advantage.")
LESSONS = (
    ("Kernel estimation", "A quantum feature map and the kernel matrix of 12 points", "2", "-"),
    ("QSVM", "A least-squares SVM with the quantum kernel", "2", "Kernel estimation"),
    ("QKNN", "k nearest neighbours by the swap test and the kernel", "5", "Kernel estimation"),
    ("Clustering", "k-means with quantum fidelities", "2", "Kernel estimation"),
    ("VQC", "A trained variational classifier for XOR-like data", "2", "-"),
    ("QNN", "A one-qubit network with data re-uploading fits a sine", "1", "VQC"),
    ("QGAN", "A 3-qubit generator trained against a discriminator", "3", "-"),
    ("Boltzmann machine", "A quantum sampler for a Boltzmann machine, and a learning step", "4", "-"),
    ("QPCA", "The principal component as the top eigenvector of a density matrix", "1", "-"),
    ("Linear regression", "Least squares through a variational quantum linear solver", "1", "QPCA"))
PATH = (
    "Kernels: Kernel estimation, then QSVM, QKNN and Clustering, which all use its kernel.",
    "Trainable circuits: VQC, then QNN, then QGAN.",
    "Sampling: Boltzmann machine.",
    "Linear algebra: QPCA, then Linear regression.")


def build(book):
    for f in (kernel_estimation, qsvm, qknn, clustering, vqc, qnn, qgan, boltzmann, qpca, linear_regression):
        f(book)
    start_sheet(book, INTRO, LESSONS, PATH)
    glossary_sheet(book, (
        ("Feature map", "A circuit that turns a data point into a quantum state, usually with the data as rotation "
                        "angles."),
        ("Kernel", "A similarity k(x, x') that is an inner product in some feature space; here the fidelity "
                   "|<phi(x')|phi(x)>|^2."),
        ("Fidelity", "|<a|b>|^2: 1 for equal states, 0 for orthogonal ones."),
        ("Swap test", "A circuit with a helper qubit whose chance of 0 is (1 + F)/2: it measures the fidelity of two "
                      "states."),
        ("Parameter-shift rule", "dE/dp = (E(p + pi/2) - E(p - pi/2))/2 for a rotation angle p: exact gradients from "
                                 "the same circuit."),
        ("Data re-uploading", "Feeding the input into a circuit several times, between trainable gates, to make the "
                              "model more expressive."),
        ("Density matrix", "A matrix rho >= 0 with trace 1 that describes a quantum state, also a mixed one."),
        ("Born rule", "The chance of an outcome is the squared size of its amplitude: a circuit is a probability "
                      "distribution.")))
