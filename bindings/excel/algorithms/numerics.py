# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Numerical and mathematical algorithms: HHL, the family of quantum linear solvers, quantum signal processing,
the quantum singular value transformation, quantum Monte Carlo, quantum counting, reversible arithmetic, mean
estimation, and a differential equation solved by Hamiltonian simulation."""
import math

from openpyxl.utils import get_column_letter

from .common import (A, BOLD, F, Formula, MONO, NOTE, R, Sheet, TEXT, bits, cry, crz, energy, finish,
                     glossary_sheet, simulate, start_sheet)
from .fundamental import inverse_qft_rows
from .ml import vqls_h
from .optimization import line_chart

TITLE = "Numerical and mathematical quantum algorithms"
FILE = "QNative-numerical-algorithms.xlsx"


def val(v):
    return v.value if isinstance(v, Formula) else v


def plain(rows):
    return [tuple(val(v) for v in r) for r in rows]


def neg(v):
    if isinstance(v, Formula):
        return F(f"-({v.text[1:]})", -v.value)
    if isinstance(v, str):
        return v[1:] if v.startswith("-") else "-" + v
    return -v


def dagger(rows):
    """the inverse of rows of gates: reversed, rotation angles negated (h, x, z, cx, ccx, swap are their own)"""
    out = []
    for r in reversed(rows):
        if len(r) == 1 and isinstance(val(r[0]), str) and " " in val(r[0]):
            st = [x.strip() for x in val(r[0]).split(";") if x.strip()]
            back = []
            for x in reversed(st):
                g = x.split()
                if g[0] in ("rx", "ry", "rz"):
                    g[2] = g[2][1:] if g[2].startswith("-") else "-" + g[2]
                back.append(" ".join(g))
            out.append(("; ".join(back),))
        elif r[0] in ("rx", "ry", "rz"):
            out.append((r[0], r[1], neg(r[2])))
        else:
            out.append(r)
    return out


def qft_rows(n, top=0):
    """the QFT: the inverse QFT's statements in reverse order with the angles negated"""
    st = []
    for t, _ in inverse_qft_rows(n, top):
        st += [x.strip() for x in t.split(";") if x.strip()]
    out = []
    for x in reversed(st):
        g = x.split()
        if g[0] == "rz":
            g[2] = g[2][1:] if g[2].startswith("-") else "-" + g[2]
        out.append(" ".join(g))
    return "; ".join(out)


# ==================================================================== HHL
HHL_B = 1.0                                       # |b> = RY(1.0)|0>


def hhl_cu(c, k):
    th = 0.5 * math.pi / 2 * 2 ** k              # A = 1.5 I + 0.5 X, t = pi/2
    ph = 1.5 * math.pi / 2 * 2 ** k
    return [("rz", c, f"{ph / math.pi:g}*pi".replace("1*pi", "pi")), ("h", 0)] + \
        [(g, q, f"{v / math.pi:g}*pi") if g == "rz" else (g, q, v) for g, q, v in crz(-2 * th, c, 0)] + [("h", 0)]


def hhl(book):
    s = Sheet(book, "HHL", "HHL: solving a linear system on a quantum computer",
              "The Harrow-Hassidim-Lloyd algorithm prepares a state proportional to the solution x of A x = b, "
              "in time that grows with log N for an N x N matrix (under strong conditions).")
    s.heading("What it is for")
    s.para("Linear systems are everywhere: simulations, optimization, machine learning. HHL (2009) showed that a "
           "quantum computer can prepare |x> = A^-1 |b> / |A^-1 b| with a cost that grows with log N, the condition "
           "number of A and the precision, instead of N. The catch: |x> is a quantum state, not a list of numbers. "
           "It pays off when only a property of x is needed. Here the full circuit runs on a 2 x 2 system.")
    s.heading("The idea in plain words")
    s.bullets([
        "A = [[1.5, 0.5], [0.5, 1.5]] has eigenvalues 1 and 2. |b> is prepared on qubit 0 by RY.",
        "Phase estimation of U = exp(i A pi/2) writes each eigenvalue lambda into the counting qubits 1-2: "
        "lambda = 1 gives 01, lambda = 2 gives 10.",
        "A controlled rotation puts amplitude C / lambda on the ancilla qubit 3 (C = 1): RY(pi) for lambda = 1, "
        "RY(pi/3) for lambda = 2. This is the 'division by the eigenvalue'.",
        "Inverse phase estimation clears the counting qubits. When the ancilla is measured 1, qubit 0 holds |x>. "
        "The chance of that is |x|^2 here: a 'post-selection'."])
    s.heading("Inputs")
    bb = s.field("|b> = RY(angle) |0>: angle", HHL_B, "b = (cos(angle/2), sin(angle/2))", "0.000")
    b, sh = s.settings(shots=4000)
    b0 = s.field("b1", F(f"COS({A(bb)}/2)", math.cos(HHL_B / 2)), "", "0.0000", inputs=False)
    b1 = s.field("b2", F(f"SIN({A(bb)}/2)", math.sin(HHL_B / 2)), "", "0.0000", inputs=False)
    blocks = [("Prepare |b> on qubit 0", [("ry", 0, F(A(bb), HHL_B))]),
              ("Counting qubits 1-2 in superposition", [("h 1; h 2",)]),
              ("Controlled U = exp(i A pi/2) from qubit 1: a phase, and exp(i (pi/4) X) as H, controlled RZ, H",
               hhl_cu(1, 0)),
              ("Controlled U^2 from qubit 2", hhl_cu(2, 1)),
              ("Inverse QFT: the eigenvalue's bits appear", [(t_,) for t_, _ in inverse_qft_rows(2, 1)]),
              ("Rotate the ancilla by 1/lambda: RY(pi) if lambda = 1 (qubit 1), RY(pi/3) if lambda = 2 (qubit 2)",
               cry(math.pi, 1, 3) + cry(math.pi / 3, 2, 3)),
              ("Undo phase estimation: QFT, the inverse controlled U's, H", [(qft_rows(2, 1),)] +
               dagger(hhl_cu(2, 1)) + dagger(hhl_cu(1, 0)) + [("h 1; h 2",)])]
    gates, last = s.circuit(blocks)
    mrows = []
    for _, rows in blocks:
        mrows += plain(rows)
    probs = simulate(mrows, 4)
    bv = (math.cos(HHL_B / 2), math.sin(HHL_B / 2))
    x = ((1.5 * bv[0] - 0.5 * bv[1]) / 2, (1.5 * bv[1] - 0.5 * bv[0]) / 2)
    nx = x[0] ** 2 + x[1] ** 2
    assert abs(probs[8] - x[0] ** 2) < 1e-9 and abs(probs[9] - x[1] ** 2) < 1e-9, (probs, x)
    s.heading("Result")
    r0 = s.row
    s.table("A", r0, ("Outcome", "Meaning", "Count", "Share"), [])
    outs = (("1000", "ancilla 1, x component 1"), ("1001", "ancilla 1, x component 2"))
    for k, (o, m) in enumerate(outs):
        s.put(f"A{r0 + 1 + k}", o, MONO)
        s.put(f"B{r0 + 1 + k}", m, NOTE)
        s.put(f"D{r0 + 1 + k}", F(f"IF({A(sh)}=0,0,C{r0 + 1 + k}/{A(sh)})", None), fmt="0.0%")

    def check(res):
        c0, c1 = res[0][0], res[1][0]
        r = c0 / (c0 + c1)
        assert abs(r - x[0] ** 2 / nx) < 0.04 and abs((c0 + c1) / 4000 - nx) < 0.04, (c0, c1, x)
        return f"HHL: the ancilla 1 in {(c0 + c1) / 40:.1f}% of shots (|x|^2 = {nx:.1%}); x1^2 share {r:.3f} (exact {x[0] ** 2 / nx:.3f})"
    s.call(f"C{r0 + 1}:C{r0 + 2}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$A${r0 + 1}:$A${r0 + 2}")], check, fmt="0")
    s.row = r0 + 4
    succ = s.field("Chance of success (ancilla 1)", F(f"(C{r0 + 1}+C{r0 + 2})/{A(sh)}", None), "= |x|^2 when C = 1",
                   "0.0%", inputs=False)
    q1 = s.field("|x1| / |x| from the counts", F(f"SQRT(C{r0 + 1}/(C{r0 + 1}+C{r0 + 2}))", None), "", "0.0000",
                 inputs=False)
    q2 = s.field("|x2| / |x| from the counts", F(f"SQRT(C{r0 + 2}/(C{r0 + 1}+C{r0 + 2}))", None), "", "0.0000",
                 inputs=False)
    c1 = s.field("Classical x1", F(f"(1.5*{A(b0)}-0.5*{A(b1)})/2", x[0]), "x = A^-1 b", "0.0000", inputs=False)
    c2 = s.field("Classical x2", F(f"(1.5*{A(b1)}-0.5*{A(b0)})/2", x[1]), "", "0.0000", inputs=False)
    s.field("Classical |x1| / |x|", F(f"ABS({A(c1)})/SQRT({A(c1)}^2+{A(c2)}^2)", abs(x[0]) / math.sqrt(nx)), "",
            "0.0000", inputs=False)
    s.field("Classical |x2| / |x|", F(f"ABS({A(c2)})/SQRT({A(c1)}^2+{A(c2)}^2)", abs(x[1]) / math.sqrt(nx)), "",
            "0.0000", inputs=False)
    s.tries([
        ("Set the angle to 0 (b = (1, 0)).", "x = (0.75, -0.25): 90% of the successful shots on component 1, 10% on "
         "component 2. The signs are not visible in counts."),
        ("Set the angle to pi/2 = 1.5708 (b along the eigenvector (1, 1)/sqrt(2)).", "x = b / 2: equal shares, and "
         "the success chance is |x|^2 = 25%."),
        ("Set the angle to -1.5708 (b along (1, -1)/sqrt(2), eigenvalue 1).", "x = b: success 100%; only the "
         "lambda = 1 branch is used.")])
    s.heading("What to notice")
    s.bullets([
        "The eigenvalues fit the 2 counting bits exactly; in general they do not, and more counting qubits and "
        "error analysis are needed.",
        "Success needs post-selection: its chance falls with the condition number. Amplitude amplification "
        "restores it at a cost.",
        "Reading all of x needs about N repetitions: the exponential speed-up survives only for properties of x, "
        "such as <x|M|x>."])
    s.page()
    return s


# ==================================================================== QLSA: the family
QLSA_A = ((2.0, 0.6), (0.6, 1.0))
QLSA_B = (1.0, 0.5)


def qlsa(book):
    s = Sheet(book, "QLSA", "Quantum linear system algorithms (QLSA): the family",
              "HHL was the first; later algorithms reach better scaling or fit today's machines. All prepare a "
              "state proportional to A^-1 b. This sheet compares them and runs the variational one on a 2 x 2 "
              "system of your choice.")
    s.heading("The family")
    s.table("A", s.row, ("Algorithm", "Idea", "Cost grows with", "Machine"), [])
    t0 = s.row + 1
    rows = (("HHL (2009)", "phase estimation, 1/lambda rotation", "kappa^2 / eps", "fault-tolerant"),
            ("Ambainis, Childs-Kothari-Somma", "variable-time AA, LCU, Fourier/Chebyshev", "kappa log(1/eps)",
             "fault-tolerant"),
            ("QSVT (Gilyen et al.)", "a polynomial approximating 1/x", "kappa log(1/eps)", "fault-tolerant"),
            ("Adiabatic (An-Lin, Costa et al.)", "slowly change a Hamiltonian", "kappa log(1/eps)", "fault-tolerant"),
            ("VQLS (Bravo-Prieto et al.)", "variational: minimise a cost", "unknown, heuristic", "today's noisy"))
    for i, r_ in enumerate(rows):
        for c, v in zip("ACEG", r_):
            s.put(f"{c}{t0 + i}", v)
    s.row = t0 + len(rows) + 1
    s.para("kappa: the condition number of A (largest / smallest singular value); eps: the precision. Every one gives "
           "x as a state and needs A given in a form a circuit can use (a block encoding or a sum of unitaries).",
           NOTE)
    s.heading("The variational one, live: VQLS")
    s.bullets([
        "Find |x> that makes H = A (I - |b><b|) A zero: H's ground state is A^-1 b, normalised. QVQE does that with "
        "RY(p0) (real solutions).",
        "Then the scale |b| / (b' A |x>) gives x itself. Compare with the classical solution by MINVERSE."])
    s.heading("Inputs")
    s.table("A", s.row, ("A", "", "b"), [])
    m0 = s.row + 1
    for i in range(2):
        for j in range(2):
            s.inp(f"{'AB'[j]}{m0 + i}", QLSA_A[i][j], "0.00")
        s.inp(f"C{m0 + i}", QLSA_B[i], "0.00")
    s.row = m0 + 2
    s.para("A must be symmetric.", NOTE)
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    M, r = QLSA_A, QLSA_B
    hI, hX, hZ = vqls_h(M, r)
    nr = math.hypot(*r)
    a11, a12, a22 = f"$A${m0}", f"$B${m0}", f"$B${m0 + 1}"
    r1, r2 = f"$C${m0}", f"$C${m0 + 1}"
    top = 4
    s.put(f"J{top - 1}", "VQLS: H = A (I - |b><b|) A", BOLD)
    s.put(f"J{top}", "|b|, b normalised", NOTE)
    s.put(f"K{top}", F(f"SQRT({r1}^2+{r2}^2)", nr), fmt="0.0000")
    s.put(f"L{top}", F(f"{r1}/$K${top}", r[0] / nr), fmt="0.0000")
    s.put(f"M{top}", F(f"{r2}/$K${top}", r[1] / nr), fmt="0.0000")
    b1, b2 = f"$L${top}", f"$M${top}"
    P11, P12, P22 = f"(1-{b1}^2)", f"(-{b1}*{b2})", f"(1-{b2}^2)"
    MP11, MP12 = f"({a11}*{P11}+{a12}*{P12})", f"({a11}*{P12}+{a12}*{P22})"
    MP21, MP22 = f"({a12}*{P11}+{a22}*{P12})", f"({a12}*{P12}+{a22}*{P22})"
    H11, H12, H22 = f"({MP11}*{a11}+{MP12}*{a12})", f"({MP11}*{a12}+{MP12}*{a22})", f"({MP21}*{a12}+{MP22}*{a22})"
    for i, (ps, fx, v) in enumerate((("I", f"({H11}+{H22})/2", hI), ("X", H12, hX), ("Z", f"({H11}-{H22})/2", hZ))):
        s.put(f"K{top + 2 + i}", ps, MONO)
        s.put(f"L{top + 2 + i}", F(fx, v), fmt="0.000000")
    ham = f"$K${top + 2}:$L${top + 4}"
    s.put(f"K{top + 6}", "ry 0 p0", MONO)
    s.put(f"J{top + 6}", "the ansatz; start 1", NOTE)
    s.put(f"L{top + 6}", 1)
    s.put(f"J{top + 8}", "QVQE: energy, p0", BOLD)
    det = M[0][0] * M[1][1] - M[0][1] ** 2
    w = ((M[1][1] * r[0] - M[0][1] * r[1]) / det, (M[0][0] * r[1] - M[1][0] * r[0]) / det)

    def check(res):
        e, p = res[0]
        psi = (math.cos(p / 2), math.sin(p / 2))
        assert abs(e) < 1e-8 and abs(psi[0] * w[1] - psi[1] * w[0]) < 1e-6 * math.hypot(*w), (res, w)
        return f"QLSA: VQLS solves the 2 x 2 system: x = ({w[0]:.4f}, {w[1]:.4f})"
    s.call(f"K{top + 9}:L{top + 9}", "QVQE", [R(ham), R(f"$K${top + 6}"), R(f"$L${top + 6}"), R(A(b))], check,
           fmt="0.000000")
    vq = lambda: book.result("QLSA", f"K{top + 9}")[0]
    s.heading("Result")
    q = s.row
    s.field("|x> = (cos(p0/2), sin(p0/2))", F(f"COS($L${top + 9}/2)", lambda res: math.cos(vq()[1] / 2)), "", "0.0000",
            inputs=False)
    s.put(f"C{q}", F(f"SIN($L${top + 9}/2)", lambda res: math.sin(vq()[1] / 2)), fmt="0.0000")
    p1_, p2_ = f"$B${q}", f"$C${q}"
    sc = s.field("Scale |b| / (b' A |x>)", F(f"$K${top}/({b1}*({a11}*{p1_}+{a12}*{p2_})+{b2}*({a12}*{p1_}+{a22}*{p2_}))",
                                             None), "", "0.0000", inputs=False)
    book.values[s.name, sc] = lambda res: nr / ((r[0] / nr) * (M[0][0] * math.cos(vq()[1] / 2) + M[0][1] * math.sin(vq()[1] / 2))
                                                + (r[1] / nr) * (M[0][1] * math.cos(vq()[1] / 2) + M[1][1] * math.sin(vq()[1] / 2)))
    s.field("x1 (quantum)", F(f"{A(sc)}*{p1_}", lambda res: w[0]), "", "0.0000", inputs=False)
    s.field("x2 (quantum)", F(f"{A(sc)}*{p2_}", lambda res: w[1]), "", "0.0000", inputs=False)
    s.field("x1 (classical)", F(f"({a22}*{r1}-{a12}*{r2})/({a11}*{a22}-{a12}^2)", w[0]), "", "0.0000", inputs=False)
    s.field("x2 (classical)", F(f"({a11}*{r2}-{a12}*{r1})/({a11}*{a22}-{a12}^2)", w[1]), "", "0.0000", inputs=False)
    lam = [(M[0][0] + M[1][1]) / 2 + sg * math.sqrt(((M[0][0] - M[1][1]) / 2) ** 2 + M[0][1] ** 2) for sg in (1, -1)]
    s.field("Condition number kappa", F(f"(({a11}+{a22})/2+SQRT((({a11}-{a22})/2)^2+{a12}^2))/ABS(({a11}+{a22})/2-"
                                        f"SQRT((({a11}-{a22})/2)^2+{a12}^2))", lam[0] / abs(lam[1])),
            "largest / smallest |eigenvalue|", "0.00", inputs=False)
    s.tries([
        ("Make A nearly singular: A22 = 0.2.", "kappa jumps above 100: x becomes large and sensitive. Every "
         "QLSA's cost grows with kappa."),
        ("Change b.", "The quantum and classical solutions follow together."),
        ("Set Backend to simulator.", "The variational minimum is found from noisy energies: x is approximate.")])
    s.heading("What to notice")
    s.bullets([
        "The algorithms differ in their dependence on kappa and eps; all assume the matrix can be applied as a "
        "circuit efficiently, which is the hard part in practice.",
        "The HHL sheet runs the original algorithm gate by gate; the optimization and machine-learning workbooks use "
        "VQLS inside larger methods."])
    s.page()
    return s


# ==================================================================== QSP
QSP_PHASES = (0.0, 0.0, 0.0, 0.0)
QSP_XS = [round(-1 + 0.1 * k, 1) for k in range(21)]


def qsp_ansatz(d):
    rows = [("rot", "Z", "p1", -1)]
    for k in range(d):
        rows += [("rot", "X", "p0", -1), ("rot", "Z", f"p{2 + k}", -1)]
    return rows


def qsp_value(phases, x):
    d = len(phases) - 1
    return energy([("I", 0.5), ("Z", 0.5)], qsp_ansatz(d), [math.acos(x)] + list(phases), 1)


def qsp(book):
    s = Sheet(book, "QSP", "Quantum signal processing (QSP): polynomials from one qubit",
              "Alternating a 'signal' rotation by arccos(x) with chosen phase rotations makes the qubit's amplitude a "
              "polynomial in x. Choosing the phases chooses the polynomial.")
    s.heading("What it is for")
    s.para("QSP (Low and Chuang) is the engine behind the most efficient quantum algorithms known: Hamiltonian "
           "simulation, linear systems, search and phase estimation can all be written as a polynomial applied to a "
           "signal. One qubit is enough to see the idea: the amplitude <0|U|0> is a polynomial P(x) of degree d, "
           "where d is the number of signal rotations.")
    s.heading("The idea in plain words")
    s.bullets([
        "The signal: W(x) = exp(i arccos(x) X), a rotation whose angle encodes x in [-1, 1].",
        "The sequence: exp(i phi0 Z) W(x) exp(i phi1 Z) W(x) ... W(x) exp(i phid Z), with d = 3 here.",
        "With every phase 0 the result is the Chebyshev polynomial: <0|U|0> = T3(x) = 4x^3 - 3x.",
        "QENERGY measures |P(x)|^2 (the chance of 0) for 21 values of x in one call; the chart compares it with "
        "T3(x)^2."])
    s.heading("Inputs: the phases")
    ph = [s.field(f"phi{k}", QSP_PHASES[k], "", "0.000") for k in range(4)]
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    top = 4
    s.put(f"J{top - 1}", "The sequence as an ansatz: p0 = arccos(x), p1-p4 the phases", BOLD)
    an = qsp_ansatz(3)
    for k, row in enumerate(an):
        for c, v in zip("KLMN", row):
            s.put(f"{c}{top + k}", v, MONO if c in "KL" else TEXT)
    ans = f"$K${top}:$N${top + len(an) - 1}"
    s.put(f"J{top}", "rot P p -1 is exp(+i p P)", NOTE)
    s.put(f"K{top + len(an) + 1}", "I", MONO)
    s.put(f"L{top + len(an) + 1}", 0.5)
    s.put(f"K{top + len(an) + 2}", "Z", MONO)
    s.put(f"L{top + len(an) + 2}", 0.5)
    s.put(f"J{top + len(an) + 1}", "|0><0| = (I + Z)/2", NOTE)
    obs = f"$K${top + len(an) + 1}:$L${top + len(an) + 2}"
    s.heading("P(x) over [-1, 1]")
    r0 = s.row
    for k, h in enumerate(("x", "|P(x)|^2", "T3(x)^2")):
        s.put(f"{'ABC'[k]}{r0}", h, BOLD)
    s.put(f"P{r0 - 1}", "Parameter rows: arccos(x), phi0-phi3", NOTE)
    outs = []
    for i, x in enumerate(QSP_XS):
        rr = r0 + 1 + i
        s.put(f"A{rr}", x, fmt="0.0")
        s.put(f"C{rr}", F(f"(4*A{rr}^3-3*A{rr})^2", (4 * x ** 3 - 3 * x) ** 2), fmt="0.000")
        s.put(f"P{rr}", F(f"ACOS(A{rr})", math.acos(x)), NOTE, fmt="0.000")
        for k in range(4):
            s.put(f"{get_column_letter(17 + k)}{rr}", F(A(ph[k]), QSP_PHASES[k]), NOTE, fmt="0.000")
        outs.append(qsp_value(QSP_PHASES, x))
    assert all(abs(o - (4 * x ** 3 - 3 * x) ** 2) < 1e-9 for o, x in zip(outs, QSP_XS))

    def check(res):
        got = [r_[0] for r_ in res]
        assert all(abs(g - o) < 1e-9 for g, o in zip(got, outs))
        return "QSP: |P(x)|^2 equals T3(x)^2 at all 21 points (phases 0)"
    s.call(f"B{r0 + 1}:B{r0 + len(QSP_XS)}", "QENERGY", [R(obs), R(ans), R(f"$P${r0 + 1}:$T${r0 + len(QSP_XS)}"), None,
                                                        R(A(b))], check, fmt="0.000")
    s.row = r0 + len(QSP_XS) + 1
    ch = line_chart(s, (1, r0 + 1, r0 + len(QSP_XS)), (2, r0 + 1, r0 + len(QSP_XS)), "|P(x)|^2 and T3(x)^2", "x", "")
    from openpyxl.chart import Reference
    ch.add_data(Reference(s.ws, min_col=3, min_row=r0 + 1, max_row=r0 + len(QSP_XS)), titles_from_data=False)
    s.ws.add_chart(ch, f"J{top + 13}")
    s.tries([
        ("Set phi1 = phi2 = pi/2 (1.5708).", "Now |P(x)|^2 = x^2: the inner phases made two of the signal "
         "rotations cancel, leaving P(x) = x. Try 0.5 for both: a polynomial between the two."),
        ("Set phi0 = 0.785 and phi3 = -0.785.", "Outer phases change only which amplitude is read; the inner ones "
         "change the polynomial."),
        ("Set all phases back to 0.", "T3 again: three applications of the signal give degree 3.")])
    s.heading("What to notice")
    s.bullets([
        "Any polynomial of degree d with |P(x)| <= 1 on [-1, 1] (and the right parity) can be made with suitable "
        "phases; finding them is a classical computation done once.",
        "QSVT (next sheet) applies the same sequence to every singular value of a matrix at once."])
    s.page()
    return s


# ==================================================================== QSVT
QSVT_L = (0.3, 0.8)


def qsvt(book):
    s = Sheet(book, "QSVT", "The quantum singular value transformation (QSVT)",
              "Applies a polynomial to every singular value (here: eigenvalue) of a matrix at once, by running the "
              "QSP sequence on a block encoding of the matrix.")
    s.heading("What it is for")
    s.para("QSVT (Gilyen, Su, Low, Wiebe 2019) unifies quantum algorithms: with P(x) ~ 1/x it solves linear systems, "
           "with P(x) ~ exp(-ixt) it simulates Hamiltonians, with a step function it searches or estimates phases. "
           "The matrix enters through a block encoding: a unitary whose top-left block is the matrix.")
    s.heading("The idea in plain words")
    s.bullets([
        "The matrix: A = diag(lambda1, lambda2), eigenvalues in [-1, 1]. Qubit 1 says which eigenvector the state "
        "is in; H on it puts it in both.",
        "The block encoding acts on qubit 0 as the signal rotation W(lambda), with lambda depending on qubit 1: an "
        "RX for lambda1, then a controlled extra RX for the difference.",
        "The QSP sequence with phases phi (here all 0, degree 3) makes the amplitude on qubit 0 equal T3(lambda) "
        "for each branch at once.",
        "QCOUNTS measures: the share of outcome 00 is |T3(lambda1)|^2 / 2, of 10 is |T3(lambda2)|^2 / 2."])
    s.heading("Inputs: the eigenvalues")
    l1 = s.field("lambda1", QSVT_L[0], "between -1 and 1", "0.000")
    l2 = s.field("lambda2", QSVT_L[1], "", "0.000")
    b, sh = s.settings(shots=4000)
    t1 = F(f"-2*ACOS({A(l1)})", -2 * math.acos(QSVT_L[0]))
    t21 = F(f"-2*(ACOS({A(l2)})-ACOS({A(l1)}))", -2 * (math.acos(QSVT_L[1]) - math.acos(QSVT_L[0])))
    def signal():
        h = F(f"({t21.text[1:]})/2", t21.value / 2)
        mh = F(f"-({t21.text[1:]})/2", -t21.value / 2)
        return [("rx", 0, t1), ("h", 0), ("rz", 0, h), ("cx", 1, 0), ("rz", 0, mh), ("cx", 1, 0), ("h", 0)]
    blocks = [("Qubit 1 in both eigenvectors at once", [("h", 1)])]
    for k in range(3):
        blocks.append((f"Signal W(lambda) {k + 1}: RX(-2 arccos lambda1), then controlled RX for lambda2 (H, RZ, CX)",
                       signal()))
    gates, last = s.circuit(blocks)
    mrows = []
    for _, rows in blocks:
        mrows += plain(rows)
    probs = simulate(mrows, 2)
    T3 = lambda x: 4 * x ** 3 - 3 * x
    assert abs(probs[0] - T3(QSVT_L[0]) ** 2 / 2) < 1e-9 and abs(probs[2] - T3(QSVT_L[1]) ** 2 / 2) < 1e-9, probs
    s.heading("Result")
    r0 = s.row
    s.table("A", r0, ("Outcome", "Meaning", "Count", "|T3|^2 measured", "|T3|^2 exact"), [])
    for k, (o, m, lc) in enumerate((("00", "branch lambda1, qubit 0 at 0", l1), ("10", "branch lambda2, qubit 0 at 0", l2))):
        rr = r0 + 1 + k
        s.put(f"A{rr}", o, MONO)
        s.put(f"B{rr}", m, NOTE)
        s.put(f"D{rr}", F(f"2*C{rr}/{A(sh)}", None), fmt="0.000")
        s.put(f"E{rr}", F(f"(4*{A(lc)}^3-3*{A(lc)})^2", T3(QSVT_L[k]) ** 2), fmt="0.000")

    def check(res):
        got = [2 * r_[0] / 4000 for r_ in res]
        assert all(abs(g - T3(l) ** 2) < 0.05 for g, l in zip(got, QSVT_L)), (got, [T3(l) ** 2 for l in QSVT_L])
        return f"QSVT: |T3(lambda)|^2 measured {got[0]:.3f} and {got[1]:.3f} (exact {T3(QSVT_L[0]) ** 2:.3f}, {T3(QSVT_L[1]) ** 2:.3f})"
    s.call(f"C{r0 + 1}:C{r0 + 2}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$A${r0 + 1}:$A${r0 + 2}")], check, fmt="0")
    s.row = r0 + 4
    s.tries([
        ("Set lambda1 = 0.5.", "T3(0.5) = -1: |T3|^2 = 1, the whole branch stays at 0."),
        ("Set lambda2 = 0.866 (cos 30 degrees).", "T3 = cos(3 x 30 degrees) = 0: the branch never gives 0. T3 "
         "is cos(3 theta) for lambda = cos(theta)."),
        ("Compare with the QSP sheet.", "The same sequence; here it acts on two eigenvalues in one run.")])
    s.heading("What to notice")
    s.bullets([
        "The phases here are all 0; with phases from a classical design step, P can approximate 1/x (linear "
        "systems), exp(-ixt) (simulation) or sign(x) (search).",
        "A real block encoding of a non-diagonal matrix needs more qubits and gates; the diagonal case shows the "
        "core: one circuit, every eigenvalue transformed at once."])
    s.page()
    return s


# ==================================================================== quantum Monte Carlo: shared machinery
QMC_P = (0.15, 0.35, 0.3, 0.2)
QMC_C0, QMC_C1 = 0.3, 0.35
S0 = "x 0; x 1; x 2; h 2; ccx 0 1 2; h 2; x 0; x 1; x 2"


def qmc_a(p, c0, c1):
    """the rows of A (numbers): load p on qubits 0-1, rotate qubit 2 by the payoff g(x) = sin^2(c0 + c1 x)"""
    t1 = 2 * math.asin(math.sqrt(p[2] + p[3]))
    t00 = 2 * math.asin(math.sqrt(p[1] / (p[0] + p[1])))
    t01 = 2 * math.asin(math.sqrt(p[3] / (p[2] + p[3])))
    return [("ry", 1, t1), ("x", 1)] + cry(t00, 1, 0) + [("x", 1)] + cry(t01, 1, 0) + \
        [("ry", 2, 2 * c0)] + cry(2 * c1, 0, 2) + cry(4 * c1, 1, 2)


def qmc_exact(p, c0, c1):
    return sum(p[x] * math.sin(c0 + c1 * x) ** 2 for x in range(4))


def qmc_inputs(s):
    """the distribution and the payoff: gives the cells and the angle Formulas"""
    t0 = s.row
    s.table("A", t0, ("x", "Weight", "p(x)", "g(x)"), [])
    tot = sum(QMC_P)
    for x in range(4):
        s.put(f"A{t0 + 1 + x}", x, fmt="0")
        s.inp(f"B{t0 + 1 + x}", QMC_P[x], "0.00")
    s.row = t0 + 5
    c0 = s.field("Payoff g(x) = sin^2(c0 + c1 x): c0", QMC_C0, "", "0.000")
    c1 = s.field("c1", QMC_C1, "", "0.000")
    for x in range(4):
        rr = t0 + 1 + x
        s.put(f"C{rr}", F(f"B{rr}/SUM($B${t0 + 1}:$B${t0 + 4})", QMC_P[x] / tot), fmt="0.000")
        s.put(f"D{rr}", F(f"SIN({A(c0)}+{A(c1)}*A{rr})^2", math.sin(QMC_C0 + QMC_C1 * x) ** 2), fmt="0.000")
    P = [f"$C${t0 + 1 + x}" for x in range(4)]
    p = [v / tot for v in QMC_P]
    ang = dict(
        t1=F(f"2*ASIN(SQRT({P[2]}+{P[3]}))", 2 * math.asin(math.sqrt(p[2] + p[3]))),
        t00=F(f"2*ASIN(SQRT({P[1]}/({P[0]}+{P[1]})))", 2 * math.asin(math.sqrt(p[1] / (p[0] + p[1])))),
        t01=F(f"2*ASIN(SQRT({P[3]}/({P[2]}+{P[3]})))", 2 * math.asin(math.sqrt(p[3] / (p[2] + p[3])))),
        a0=F(f"2*{A(c0)}", 2 * QMC_C0), a1=F(f"2*{A(c1)}", 2 * QMC_C1), a2=F(f"4*{A(c1)}", 4 * QMC_C1))
    ex = s.field("Exact E[g(X)] (formulas)", F(f"SUMPRODUCT($C${t0 + 1}:$C${t0 + 4},$D${t0 + 1}:$D${t0 + 4})",
                                                qmc_exact(p, QMC_C0, QMC_C1)), "what the quantum methods estimate",
                 "0.0000", inputs=False)
    return ang, ex, p


def qmc_a_rows(ang):
    return [("ry", 1, ang["t1"]), ("x", 1)] + cry(ang["t00"], 1, 0) + [("x", 1)] + cry(ang["t01"], 1, 0) + \
        [("ry", 2, ang["a0"])] + cry(ang["a1"], 0, 2) + cry(ang["a2"], 1, 2)


def qmc_circuits(s, ang, ks, top, col_note="Circuits"):
    """circuits A Q^k for each k, stacked at J..N from row top: their ranges, and the model probabilities"""
    arows = qmc_a_rows(ang)
    q_rows = [("z 2",)] + dagger(arows) + [(S0,)] + arows
    s.put(f"J{top - 1}", "A Q^k for each k: A loads p and the payoff; Q = A S0 A^-1 S_chi rotates towards 'good'", BOLD)
    out, r = [], top
    for k in ks:
        rows = list(arows) + q_rows * k
        s.put(f"J{r}", f"k = {k}: A, then Q {k} times ({len(rows)} rows)", NOTE)
        for i, row in enumerate(rows, r):
            row = tuple(row) + (None,) * (4 - len(row))
            for c, v in zip("KLMN", row[:4]):
                if v is not None:
                    s.put(f"{c}{i}", v, MONO if c == "K" else TEXT, fmt="0.0000" if c == "M" and not isinstance(v, str) else None)
        rng = f"$K${r}:$N${r + len(rows) - 1}"
        p = simulate(plain(rows), 3)
        out.append((k, rng, sum(p[4:])))
        r += len(rows) + 1
    return out


def mlae_grid(s, hits, shots, ks, col, top, n=200, label="MLAE"):
    """the log-likelihood over a grid of theta for the hit counts (cells) at col, from row top: gives the cell
    of the estimate a = sin^2(theta*)"""
    c_t, c_l = get_column_letter(col), get_column_letter(col + 1)
    s.put(f"{c_t}{top - 1}", "theta", BOLD)
    s.put(f"{c_l}{top - 1}", "log L", BOLD)
    for j in range(n):
        rr = top + j
        th = (j + 0.5) / n * math.pi / 2
        s.put(f"{c_t}{rr}", F(f"({j}+0.5)/{n}*PI()/2", th), NOTE, fmt="0.0000")
        terms = "+".join(f"{h}*LN(SIN({2 * k + 1}*{c_t}{rr})^2+1E-12)+({sh}-{h})*LN(COS({2 * k + 1}*{c_t}{rr})^2+1E-12)"
                         for k, h, sh in zip(ks, hits, shots))
        s.put(f"{c_l}{rr}", F(terms, None), NOTE, fmt="0.0")
    return f"SIN(INDEX(${c_t}${top}:${c_t}${top + n - 1},MATCH(MAX(${c_l}${top}:${c_l}${top + n - 1}),${c_l}${top}:${c_l}${top + n - 1},0)))^2"


def mlae_estimate(hits, shots, ks, n=200):
    best, bt = None, None
    for j in range(n):
        th = (j + 0.5) / n * math.pi / 2
        ll = sum(h * math.log(math.sin((2 * k + 1) * th) ** 2 + 1e-12) + (sh - h) * math.log(math.cos((2 * k + 1) * th) ** 2 + 1e-12)
                 for k, h, sh in zip(ks, hits, shots))
        if best is None or ll > best:
            best, bt = ll, th
    return math.sin(bt) ** 2


QMC_KS, QMC_SHOTS = (0, 1, 2, 4), 200


def quantum_monte_carlo(book):
    s = Sheet(book, "Quantum Monte Carlo", "Quantum Monte Carlo integration: an expectation with fewer samples",
              "Estimates E[g(X)] for a random X by loading its distribution into a state and estimating one "
              "probability with amplitude estimation: error about 1/M after M uses, instead of 1/sqrt(M).")
    wide(s, ["P", "Q", "R", "S"])
    s.heading("What it is for")
    s.para("Monte Carlo methods estimate averages by sampling: pricing, risk, physics, integration. Their error "
           "falls like 1/sqrt(samples). Quantum Monte Carlo (Montanaro; Woerner-Egger in finance) loads the "
           "distribution and the payoff into a circuit A such that P(qubit 2 = 1) = E[g(X)], and estimates that "
           "probability with amplitude estimation: error like 1/samples.")
    s.heading("The idea in plain words")
    s.bullets([
        "Qubits 0-1 hold x = 0..3 with probability p(x) (RY rotations: a binary tree).",
        "Qubit 2 is rotated by 2(c0 + c1 x): it is 1 with probability g(x) = sin^2(c0 + c1 x). Overall, P(qubit 2 "
        "= 1) = sum p(x) g(x) = E[g(X)] = a = sin^2(theta).",
        "Grover's operator Q turns theta into (2k + 1) theta after k uses: P(1) = sin^2((2k + 1) theta). Deep "
        "circuits are sensitive to theta: that is where the precision comes from.",
        "Maximum-likelihood amplitude estimation (MLAE, Suzuki et al.): run A Q^k for k = 0, 1, 2, 4, count the 1s, "
        "and find the theta that best explains all counts (the grid at the right). No phase estimation needed."])
    s.heading("Inputs")
    ang, ex, p = qmc_inputs(s)
    b, sh = s.settings(shots=QMC_SHOTS)
    circs = qmc_circuits(s, ang, QMC_KS, 4)
    a_true = qmc_exact(p, QMC_C0, QMC_C1)
    assert abs(circs[0][2] - a_true) < 1e-9
    def est_val(res):
        h = [sum(book.result(s.name, f"B{r0 + 1 + i}")[0]) for i in range(len(circs))]
        return mlae_estimate(h, [QMC_SHOTS] * len(circs), QMC_KS)
    s.heading("Runs")
    ocol = s.row
    r0 = ocol + 1
    s.table("A", r0, ("k", "Out 100", "Out 101", "Out 110", "Out 111", "Hits (q2 = 1)", "Share", "Theory"), [])
    for k_i, h in enumerate(("100", "101", "110", "111")):
        s.put(f"{get_column_letter(2 + k_i)}{ocol}", h, NOTE)
    s.put(f"A{ocol}", "outcomes:", NOTE)
    hits = []
    th = math.asin(math.sqrt(a_true))
    for i, (k, rng, pk) in enumerate(circs):
        rr = r0 + 1 + i
        s.put(f"A{rr}", k, fmt="0")
        s.put(f"F{rr}", F(f"SUM(B{rr}:E{rr})", (lambda rr: lambda res: sum(book.result(s.name, f"B{rr}")[0]))(rr)), fmt="0")
        s.put(f"G{rr}", F(f"F{rr}/{A(sh)}", None), fmt="0.0%")
        s.put(f"H{rr}", F(f"SIN((2*A{rr}+1)*ASIN(SQRT({A(ex)})))^2", math.sin((2 * k + 1) * th) ** 2), fmt="0.0%")
        assert abs(pk - math.sin((2 * k + 1) * th) ** 2) < 1e-9, (k, pk)

        def check(res, k=k, pk=pk):
            got = sum(res[0]) / QMC_SHOTS
            assert abs(got - pk) < 0.12, (k, got, pk)
            if k == QMC_KS[-1]:
                e = est_val(None)
                assert abs(e - a_true) < 0.03, (e, a_true)
                return f"Quantum Monte Carlo: MLAE estimate {e:.4f}, exact {a_true:.4f}"
            return None
        s.call(f"B{rr}:E{rr}", "QCOUNTS", [R(rng), R(A(sh)), R(A(b)), R(f"$B${ocol}:$E${ocol}")], check, fmt="0")
        hits.append(f"$F${rr}")
    s.row = r0 + len(circs) + 1
    est = mlae_grid(s, hits, [A(sh)] * len(circs), QMC_KS, 16, 6)
    s.put("P3", "MLAE: the log-likelihood of theta given all the counts", BOLD)

    e1 = s.field("Estimate from k = 0 only (plain sampling)", F(f"G{r0 + 1}", None), "", "0.0000", inputs=False)
    e2 = s.field("MLAE estimate from all runs", F(est, est_val), "", "0.0000", inputs=False)
    s.field("Error of plain sampling", F(f"{A(e1)}-{A(ex)}", None), "", "0.0000", inputs=False)
    s.field("Error of MLAE", F(f"{A(e2)}-{A(ex)}", None), "", "0.0000", inputs=False)
    s.field("Uses of A by plain sampling", F(f"{A(sh)}", QMC_SHOTS), "the k = 0 shots", "0", inputs=False)
    s.field("Uses of A by MLAE", F(f"{A(sh)}*({'+'.join(str(2 * k + 1) for k in QMC_KS)})",
                                   QMC_SHOTS * sum(2 * k + 1 for k in QMC_KS)), "A Q^k uses A 2k + 1 times", "0",
            inputs=False)
    s.tries([
        ("Press F9 a few times.", "Each run gives new counts. The MLAE estimate stays closer to the exact value than "
         "plain sampling with the k = 0 shots does (though it uses 16 times more A's)."),
        ("Change the weights or the payoff.", "The circuits follow; the exact value moves, and so do both estimates."),
        ("Set Shots to 2000.", "Both estimates improve; plain sampling by about sqrt(10), MLAE faster when deeper "
         "circuits (larger k) are added.")])
    s.heading("What to notice")
    s.bullets([
        "Plain sampling: error about sqrt(a(1-a)/N) after N uses of A. Amplitude estimation: about 1/N_A, where N_A "
        "counts every use of A, inside Q too. For high precision the quantum method needs far fewer uses.",
        "The price is depth: A Q^4 runs A nine times. On noisy machines depth is limited, which is why MLAE and "
        "iterative variants (IQAE, in the Finance workbook) choose the k's carefully.",
        "The payoff is encoded as sin^2 of a linear function; other payoffs use approximations of this kind or "
        "quantum arithmetic."])
    s.page()
    return s


def wide(s, cols, width=9):
    for c in cols:
        s.ws.column_dimensions[c].width = width



# ==================================================================== mean estimation: error against cost
ME_KS, ME_SHOTS = (0, 1, 2, 4, 8), 100


def mean_estimation(book):
    s = Sheet(book, "Mean estimation", "Quantum mean estimation: the error against the cost",
              "Estimates the mean of a random variable with a quadratic saving in the number of samples: error "
              "about 1/N with N uses of the sampling circuit, against 1/sqrt(N) classically.")
    wide(s, [get_column_letter(c) for c in range(16, 27)])
    s.heading("What it is for")
    s.para("Estimating a mean is the core of statistics and of Monte Carlo simulation. Montanaro showed that a "
           "quantum computer that can run the sampling procedure as a circuit needs quadratically fewer runs for "
           "the same accuracy. The Quantum Monte Carlo sheet shows one estimate; this one shows how the error falls "
           "as deeper runs are added, and compares with classical sampling at the same cost.")
    s.heading("The idea in plain words")
    s.bullets([
        "The random variable is g(X) of the Quantum Monte Carlo sheet; its mean a is P(qubit 2 = 1) for the circuit A.",
        "Runs of A Q^k for k = 0, 1, 2, 4, 8 with 100 shots each. Each run of A Q^k costs 2k + 1 uses of A.",
        "After each new k, MLAE re-estimates a from all the runs so far (five likelihood grids at the right).",
        "The table compares the MLAE error with the typical error sqrt(a(1-a)/N) of classical sampling with the same "
        "number N of uses of A."])
    s.heading("Inputs")
    ang, ex, p = qmc_inputs(s)
    b, sh = s.settings(shots=ME_SHOTS)
    circs = qmc_circuits(s, ang, ME_KS, 4)
    a_true = qmc_exact(p, QMC_C0, QMC_C1)
    s.heading("Runs")
    ocol = s.row
    r0 = ocol + 1
    s.table("A", r0, ("k", "Out 100", "Out 101", "Out 110", "Out 111", "Hits"), [])
    for k_i, h in enumerate(("100", "101", "110", "111")):
        s.put(f"{get_column_letter(2 + k_i)}{ocol}", h, NOTE)
    s.put(f"A{ocol}", "outcomes:", NOTE)
    hits = []
    for i, (k, rng, pk) in enumerate(circs):
        rr = r0 + 1 + i
        s.put(f"A{rr}", k, fmt="0")
        s.put(f"F{rr}", F(f"SUM(B{rr}:E{rr})", (lambda rr: lambda res: sum(book.result(s.name, f"B{rr}")[0]))(rr)),
              fmt="0")

        def check(res, k=k, pk=pk, i=i):
            got = sum(res[0]) / ME_SHOTS
            assert abs(got - pk) < 0.15, (k, got, pk)
            if i == len(ME_KS) - 1:
                h = [sum(book.result(s.name, f"B{r0 + 1 + j}")[0]) for j in range(len(ME_KS))]
                e = mlae_estimate(h, [ME_SHOTS] * len(ME_KS), ME_KS)
                assert abs(e - a_true) < 0.03, (e, a_true)
                return f"Mean estimation: with k up to 8, MLAE gives {e:.4f} (exact {a_true:.4f})"
            return None
        s.call(f"B{rr}:E{rr}", "QCOUNTS", [R(rng), R(A(sh)), R(A(b)), R(f"$B${ocol}:$E${ocol}")], check, fmt="0")
        hits.append(f"$F${rr}")
    s.row = r0 + len(circs) + 1
    s.heading("Error against cost")
    t0 = s.row
    s.table("A", t0, ("Runs up to k", "Uses of A", "MLAE estimate", "MLAE error", "Classical error (typical)"), [])
    s.put("P3", "MLAE log-likelihoods, one grid for each set of runs k = 0..K", BOLD)
    for j, K in enumerate(ME_KS):
        rr = t0 + 1 + j
        ks = ME_KS[:j + 1]
        est = mlae_grid(s, hits[:j + 1], [A(sh)] * (j + 1), ks, 16 + 2 * j, 6)
        s.put(f"{get_column_letter(16 + 2 * j)}4", f"k <= {K}", NOTE)
        s.put(f"A{rr}", K, fmt="0")
        s.put(f"B{rr}", F(f"{A(sh)}*({'+'.join(str(2 * k + 1) for k in ks)})", ME_SHOTS * sum(2 * k + 1 for k in ks)),
              fmt="0")

        def ev(res, j=j):
            h = [sum(book.result(s.name, f"B{r0 + 1 + i}")[0]) for i in range(j + 1)]
            return mlae_estimate(h, [ME_SHOTS] * (j + 1), ME_KS[:j + 1])
        s.put(f"C{rr}", F(est, ev), fmt="0.0000")
        s.put(f"D{rr}", F(f"ABS(C{rr}-{A(ex)})", None), fmt="0.0000")
        s.put(f"E{rr}", F(f"SQRT({A(ex)}*(1-{A(ex)})/B{rr})", math.sqrt(a_true * (1 - a_true) / (ME_SHOTS * sum(2 * k + 1 for k in ks)))),
              fmt="0.0000")
    s.row = t0 + len(ME_KS) + 1
    ch = line_chart(s, (2, t0 + 1, t0 + len(ME_KS)), (5, t0 + 1, t0 + len(ME_KS)), "Classical error and MLAE error",
                    "Uses of A", "Error")
    from openpyxl.chart import Reference
    ch.add_data(Reference(s.ws, min_col=4, min_row=t0 + 1, max_row=t0 + len(ME_KS)), titles_from_data=False)
    s.ws.add_chart(ch, f"A{s.row + 1}")
    s.row += 16
    s.tries([
        ("Press F9 several times and watch the MLAE error column.", "It jumps around (one run is one sample of the "
         "error), but with k up to 8 it is usually below the classical typical error, which falls only like "
         "1/sqrt(uses)."),
        ("Set Shots to 1000.", "Ten times the cost: the classical error falls by sqrt(10) = 3.2. Adding a deeper k "
         "costs less for the same gain."),
        ("Change the payoff so that a is near 0.5.", "The classical error is largest there (a(1-a) is largest); the "
         "quantum estimate does not mind.")])
    s.heading("What to notice")
    s.bullets([
        "The saving is in uses of A, the expensive sampling circuit. Each use of A inside Q counts: A Q^8 is 17 uses.",
        "At these small sizes the two errors are close; the quadratic gap opens at high precision (thousands of "
        "uses), where the quantum method needs the square root of the classical cost.",
        "Deep circuits on noisy hardware lose the advantage: today's experiments use small k."])
    s.page()
    return s


# ==================================================================== quantum counting
CNT_MARKED = (3, 7, 11)


def cmcz(c):
    return f"ccx {c} 0 4; ccx 1 4 5; ccx 2 5 6; cz 6 3; ccx 2 5 6; ccx 1 4 5; ccx {c} 0 4"


def flips(m):
    return "".join(f"x {i}; " for i in range(4) if not m >> i & 1)


HALL = "h 0; h 1; h 2; h 3"
XALL = "x 0; x 1; x 2; x 3"


def cg_text(c, marked):
    return "".join(flips(m) + cmcz(c) + "; " + flips(m) for m in marked) + HALL + "; " + XALL + "; " + cmcz(c) + \
        "; " + XALL + "; " + HALL


def counting(book):
    s = Sheet(book, "Quantum counting", "Quantum counting: how many solutions are there?",
              "Counts the marked items among N by phase estimation of Grover's operator, with about sqrt(N) uses of "
              "the oracle instead of N.")
    wide(s, ["P", "Q"])
    s.heading("What it is for")
    s.para("Grover's algorithm needs to know how many items are marked to choose its number of rounds; many problems "
           "ask for that number itself (how many solutions, how large a set). Quantum counting (Brassard, Hoyer, "
           "Tapp) estimates it: Grover's operator rotates by an angle theta with sin^2(theta/2) = M/N, and phase "
           "estimation reads theta.")
    s.heading("The idea in plain words")
    s.bullets([
        "Qubits 0-3 hold the 16 items in superposition; qubits 4-6 help the multi-controlled Z's; qubits 7-10 count.",
        "Counting qubit k controls Grover's operator applied 2^k times: 15 controlled rounds in all. The oracle marks "
        "the items with a 1 in the table.",
        "Inverse QFT on the counting qubits gives y; Grover's operator here has eigen-angles pi +- theta, so y is "
        "near 8 +- 16 theta / (2 pi).",
        "Then M = 16 sin^2(pi |y - 8| / 16). With 4 counting qubits M can only be 0, 0.6, 2.3, 4.9, 8, ...: the "
        "answer is the nearest of these; more counting qubits make the grid finer."])
    s.heading("Inputs: which items are marked")
    m0 = s.row
    s.table("A", m0, ("Item", "Marked (1/0)"), [])
    for i in range(16):
        s.put(f"A{m0 + 1 + i}", i, fmt="0")
        s.inp(f"B{m0 + 1 + i}", 1 if i in CNT_MARKED else 0, "0")
    s.row = m0 + 17
    mc = s.field("True number marked", F(f"SUM(B{m0 + 1}:B{m0 + 16})", len(CNT_MARKED)), "", "0", inputs=False)
    b, sh = s.settings()
    top = 4

    def cg_formula(c):
        parts = "&".join(f'IF($B${m0 + 1 + i}=1,"{flips(i) + cmcz(c) + "; " + flips(i)}","")' for i in range(16))
        return F(f'{parts}&"{HALL}; {XALL}; {cmcz(c)}; {XALL}; {HALL}"', cg_text(c, CNT_MARKED))
    blocks = [("Items 0-3 and counting qubits 7-10 in superposition", [(HALL + "; h 7; h 8; h 9; h 10",)])]
    for k in range(4):
        rows = [(cg_formula(7 + k),) for _ in range(2 ** k)]
        blocks.append((f"Grover's operator controlled by qubit {7 + k}, {2 ** k} time(s): oracle, then diffusion", rows))
    blocks.append(("Inverse QFT on the counting qubits 7-10", [(t_,) for t_, _ in inverse_qft_rows(4, 7)]))
    gates, last = s.circuit(blocks)
    mrows = []
    for _, rows in blocks:
        mrows += plain(rows)
    probs = simulate(mrows, 11)
    py = [0.0] * 16
    for i, v in enumerate(probs):
        py[(i >> 7) & 15] += v
    # outcomes at the right
    s.put("P3", "QCOUNTS: every outcome that came (counting bits first)", BOLD)
    s.put("P4", "Outcome", BOLD)
    s.put("Q4", "Count", BOLD)
    ROWS = 300

    def check(res):
        rows = [r_ for r_ in res if r_ and r_[0] not in (None, "")]
        cnt = [0] * 16
        for o, c in rows:
            cnt[int(o[:4], 2)] += c
        y = max(range(16), key=lambda i: cnt[i])
        m_est = 16 * math.sin(math.pi * abs(y - 8) / 16) ** 2
        assert y in (6, 10), (y, cnt)
        return f"Quantum counting: y = {y}, so M = {m_est:.2f}: the grid value nearest to the true 3"
    s.call(f"P5:Q{4 + ROWS}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b))], check, fmt="0")
    s.ws["P5"].number_format = "@"
    s.heading("Result: the counting register")
    r0 = s.row
    s.table("A", r0, ("y", "Count", "Share", "Theory", "M from y"), [])
    for y in range(16):
        rr = r0 + 1 + y
        s.put(f"A{rr}", y, fmt="0")
        s.put(f"B{rr}", F(f'SUMIF($P$5:$P${4 + ROWS},"{bits(y, 4)}*",$Q$5:$Q${4 + ROWS})', None), fmt="0")
        s.put(f"C{rr}", F(f"B{rr}/{A(sh)}", None), fmt="0.0%")
        s.put(f"D{rr}", round(py[y], 4), fmt="0.0%")
        s.put(f"E{rr}", F(f"16*SIN(PI()*ABS(A{rr}-8)/16)^2", 16 * math.sin(math.pi * abs(y - 8) / 16) ** 2), fmt="0.00")
    s.row = r0 + 17
    yb = s.field("Most frequent y", F(f"INDEX(A{r0 + 1}:A{r0 + 16},MATCH(MAX(B{r0 + 1}:B{r0 + 16}),B{r0 + 1}:B{r0 + 16},0))",
                                      None), "", "0", inputs=False)
    s.field("Estimated number marked", F(f"16*SIN(PI()*ABS({A(yb)}-8)/16)^2", None), "", "0.00", inputs=False)
    s.para("Theory: the model's probabilities for the sample marks (3, 7, 11), written when the workbook was made.",
           NOTE)
    s.bars(f"J{last + 3}", (1, r0 + 1, r0 + 16), (3, r0 + 1, r0 + 16), "Counting register", "y", "Share", width=14,
           height=7)
    s.tries([
        ("Mark only item 5.", "Peaks at y = 7 and 9: M = 16 sin^2(pi/16) = 0.6, the nearest value 4 counting bits "
         "allow to 1."),
        ("Mark 4 items.", "Peaks at y = 5 and 11: M = 16 sin^2(3 pi/16) = 4.9; the true 4 lies between grid values."),
        ("Mark 8 items.", "theta = pi/2: y = 4 and 12, M = 8 exactly.")])
    s.heading("What to notice")
    s.bullets([
        "15 controlled Grover rounds here; classical counting needs all 16 checks. For N items quantum counting "
        "needs about sqrt(N) uses for a fixed relative precision.",
        "Controlling the diffusion only needs its central Z controlled: the H and X around it cancel when the "
        "control is 0. The global sign of the diffusion is why the peaks sit around 8."])
    s.page()
    return s


# ==================================================================== quantum arithmetic
AR_A, AR_B = 5, 6


def maj(c, b, a):
    return f"cx {a} {b}; cx {a} {c}; ccx {c} {b} {a}"


def uma(c, b, a):
    return f"ccx {c} {b} {a}; cx {a} {c}; cx {c} {b}"


ADDER = (("MAJ on carry 0, b0, a0", maj(0, 4, 1)), ("MAJ on a0, b1, a1", maj(1, 5, 2)), ("MAJ on a1, b2, a2", maj(2, 6, 3)),
         ("Copy the carry out to qubit 7", "cx 3 7"), ("UMA on a1, b2, a2", uma(2, 6, 3)),
         ("UMA on a0, b1, a1", uma(1, 5, 2)), ("UMA on carry 0, b0, a0", uma(0, 4, 1)))


def arithmetic(book):
    s = Sheet(book, "Arithmetic", "Quantum arithmetic: a reversible adder",
              "Adds two 3-bit numbers with reversible gates (CNOT and Toffoli), the building block of Shor's "
              "algorithm, of quantum Monte Carlo payoffs and of oracles.")
    s.heading("What it is for")
    s.para("Quantum computers do arithmetic with reversible circuits: no information may be erased, so an adder "
           "writes a + b into b and keeps a. The Cuccaro ripple-carry adder needs only one helper qubit. Run on a "
           "superposition of inputs, it adds them all at once, which is how oracles compute functions of "
           "superpositions.")
    s.heading("The idea in plain words")
    s.bullets([
        "a sits in qubits 1-3, b in qubits 4-6 (lowest bit first); qubit 0 is the carry in (0), qubit 7 receives the "
        "carry out.",
        "MAJ blocks (CNOT, CNOT, Toffoli) compute the carries upwards, storing them in the a qubits; UMA blocks undo "
        "that and leave the sum in b. a is restored.",
        "Part A adds two numbers. Part B puts a in superposition (H on qubits 1-3): the measurement gives one of "
        "the 8 sums a + b, with a and the sum always consistent."])
    s.heading("Inputs")
    a = s.field("a (0-7)", AR_A, "", "0", choices=range(8))
    bb = s.field("b (0-7)", AR_B, "", "0", choices=range(8))
    b, sh = s.settings(shots=100)
    prep = F("&".join(f'IF(MOD(INT({A(a)}/{2 ** i}),2)=1,"x {1 + i}; ","")' for i in range(3)) + "&" +
             "&".join(f'IF(MOD(INT({A(bb)}/{2 ** i}),2)=1,"x {4 + i}; ","")' for i in range(3)),
             "".join(f"x {1 + i}; " for i in range(3) if AR_A >> i & 1) + "".join(f"x {4 + i}; " for i in range(3) if AR_B >> i & 1))
    blocks = [("Part A. Write a into qubits 1-3 and b into qubits 4-6 (X where a bit is 1)", [(prep,)])] + \
        [(w, [(t,)]) for w, t in ADDER]
    gates, last = s.circuit(blocks, 4, "Part A: a + b")
    s.heading("Part A. Result")
    r0 = s.row
    s.table("A", r0, ("Outcome", "Count"), [])

    def check(res):
        o = res[0][0]
        x = int(o, 2)
        sb = (x >> 4 & 7) + 8 * (x >> 7 & 1)
        assert sb == AR_A + AR_B and (x >> 1 & 7) == AR_A and res[0][1] == 100, res
        return f"Arithmetic: {AR_A} + {AR_B} = {sb} ({o}), a kept"
    s.call(f"A{r0 + 1}:B{r0 + 2}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b))], check, fmt="0")
    s.ws[f"A{r0 + 1}"].number_format = "@"
    s.row = r0 + 3
    o = f"$A${r0 + 1}"
    s.field("a read back (qubits 1-3)", F(f"BIN2DEC(MID({o},5,3))", AR_A), "", "0", inputs=False)
    s.field("Sum (qubit 7, then qubits 4-6)", F(f"BIN2DEC(LEFT({o},4))", AR_A + AR_B), "carry out, then b", "0",
            inputs=False)
    s.field("Check", F(f'IF(BIN2DEC(LEFT({o},4))={A(a)}+{A(bb)},"right","wrong")', "right"), inputs=False)
    # part B
    prep_b = F("&".join(f'IF(MOD(INT({A(bb)}/{2 ** i}),2)=1,"x {4 + i}; ","")' for i in range(3)),
               "".join(f"x {4 + i}; " for i in range(3) if AR_B >> i & 1))
    blocks_b = [("Part B. a = every value at once (H on qubits 1-3); b as above", [("h 1; h 2; h 3",), (prep_b,)])] + \
        [(w, [(t,)]) for w, t in ADDER]
    gates_b, last_b = s.circuit(blocks_b, last + 4, "Part B: every a + b at once")
    s.heading("Part B. Result: every a, each with its sum")
    t0 = s.row
    s.table("A", t0, ("a", "Outcome", "Count", "Sum a + b"), [])
    for av in range(8):
        rr = t0 + 1 + av
        sm = av + AR_B
        s.put(f"A{rr}", av, fmt="0")
        s.put(f"B{rr}", F(f'DEC2BIN(INT((A{rr}+{A(bb)})/8),1)&DEC2BIN(MOD(A{rr}+{A(bb)},8),3)&DEC2BIN(A{rr},3)&"0"',
                          bits(sm >> 3, 1) + bits(sm & 7, 3) + bits(av, 3) + "0"), MONO)
        s.put(f"D{rr}", F(f"A{rr}+{A(bb)}", sm), fmt="0")

    def check_b(res):
        got = [r_[0] for r_ in res]
        assert sum(got) == 100 and all(g > 0 for g in got), got
        return "Arithmetic: a in superposition: all 8 sums a + 6 appear, each with its own a"
    s.call(f"C{t0 + 1}:C{t0 + 8}", "QCOUNTS", [R(gates_b), R(A(sh)), R(A(b)), R(f"$B${t0 + 1}:$B${t0 + 8}")], check_b,
           fmt="0")
    s.row = t0 + 10
    s.para("The outcomes asked for are the consistent ones: carry and b hold a + b, then a, then the carry-in qubit 0. "
           "Their counts add up to the shots: no inconsistent outcome ever comes.", NOTE)
    s.tries([
        ("Try a = 7, b = 7.", "14 = 1110: the carry out (qubit 7) is 1 and b holds 6."),
        ("Look at a in the outcome of Part A.", "It is unchanged: the adder is reversible, so running it backwards "
         "would recover b."),
        ("In Part B, set Shots to 1.", "One shot gives one random a with its sum: the superposition computed all 8 "
         "sums, but a measurement reveals only one.")])
    s.heading("What to notice")
    s.bullets([
        "Only CNOT and Toffoli gates: the adder is a classical reversible circuit, and works the same on a "
        "superposition. 2 x 3 + 1 Toffolis for 3 bits; n-bit adders grow linearly.",
        "Quantum parallelism is not free output: algorithms need interference (as in Shor's or Grover's) to turn "
        "the many results into one useful measurement."])
    s.page()
    return s


# ==================================================================== differential equations
DE_J, DE_T = 1.0, [0.25 * k for k in range(13)]


def chain_occupation(j, t, n=4, J=DE_J):
    re = im = 0.0
    for k in range(1, n + 1):
        phi0 = math.sqrt(2 / (n + 1)) * math.sin(math.pi * k * 1 / (n + 1))
        phij = math.sqrt(2 / (n + 1)) * math.sin(math.pi * k * (j + 1) / (n + 1))
        e = 2 * J * math.cos(math.pi * k / (n + 1))
        re += phi0 * phij * math.cos(e * t)
        im -= phi0 * phij * math.sin(e * t)
    return re * re + im * im


def differential(book):
    s = Sheet(book, "Differential equations", "Differential equations by Hamiltonian simulation",
              "Solves a linear differential equation dc/dt = -i H c, here a wave spreading along 4 points, by "
              "letting qubits evolve under H. General linear ODEs build on the same step.")
    s.heading("What it is for")
    s.para("Differential equations describe heat, waves, fluids, circuits. Quantum algorithms for linear ODEs "
           "(Berry; Childs-Liu; the 'linear combination of Hamiltonian simulation' of An, Liu, Lin) reduce them to "
           "Hamiltonian simulation and linear systems, with a cost that can grow with log of the number of grid "
           "points. The simplest case is when the equation is itself a Schroedinger equation: then the qubits' own "
           "evolution is the solution.")
    s.heading("The idea in plain words")
    s.bullets([
        "The equation: i dc_j/dt = -J (c_{j-1} + c_{j+1}) for 4 points j = 0..3: a discretized wave (Schroedinger) "
        "equation on a line, with c_0 = 1 at the start.",
        "Encoded in 4 qubits with one excitation: qubit j is 1 when the wave is at point j. The hopping is the "
        "Hamiltonian H = (J/2) sum (X_j X_{j+1} + Y_j Y_{j+1}), which moves the excitation along.",
        "QEVOLVE gives <Z_j(t)> at 13 times; the occupation of point j is |c_j|^2 = (1 - <Z_j>)/2.",
        "The exact solution, from the normal modes sin(pi k (j+1)/5), is computed by formulas for comparison."])
    s.heading("Inputs")
    J = s.field("Hopping J", DE_J, "", "0.00")
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    top = 4
    s.put(f"J{top - 1}", "The Hamiltonian: hopping between neighbours", BOLD)
    ham_rows = []
    for j in range(3):
        for P in ("X", "Y"):
            st = ["I"] * 4
            st[3 - j] = st[3 - (j + 1)] = P
            ham_rows.append(("".join(st), F(f"{A(J)}/2", DE_J / 2)))
    for k, (ps, c) in enumerate(ham_rows):
        s.put(f"K{top + k}", ps, MONO)
        s.put(f"L{top + k}", c, fmt="0.00")
    ham = f"$K${top}:$L${top + len(ham_rows) - 1}"
    s.put(f"J{top + 7}", "Start: the wave at point 0 (qubit 0 = 1)", NOTE)
    s.put(f"K{top + 7}", "0001", MONO)
    obs_rows = []
    for j in range(4):
        st = ["I"] * 4
        st[3 - j] = "Z"
        s.put(f"J{top + 9 + j}", f"Observable for point {j}", NOTE)
        s.put(f"K{top + 9 + j}", "".join(st), MONO)
    s.heading("The occupations |c_j|^2 over time")
    r0 = s.row
    heads = ["t"] + [f"Point {j}" for j in range(4)] + ["Sum", "Exact point 3"]
    for k, h in enumerate(heads):
        s.put(f"{get_column_letter(1 + k)}{r0}", h, BOLD)
    s.put(f"P{r0 - 1}", "<Z_j(t)> from QEVOLVE", BOLD)
    for i, t in enumerate(DE_T):
        rr = r0 + 1 + i
        s.put(f"A{rr}", t, fmt="0.00")
        for j in range(4):
            s.put(f"{get_column_letter(2 + j)}{rr}", F(f"(1-{get_column_letter(16 + j)}{rr})/2", chain_occupation(j, t)),
                  fmt="0.000")
        s.put(f"F{rr}", F(f"SUM(B{rr}:E{rr})", 1.0), fmt="0.000")
        # exact for point 3
        terms_re, terms_im = [], []
        for k in range(1, 5):
            a_k = (2 / 5) * math.sin(math.pi * k / 5) * math.sin(math.pi * k * 4 / 5)
            terms_re.append(f"{a_k:.12f}*COS(2*{A(J)}*COS(PI()*{k}/5)*A{rr})")
            terms_im.append(f"{a_k:.12f}*SIN(2*{A(J)}*COS(PI()*{k}/5)*A{rr})")
        s.put(f"G{rr}", F(f"({'+'.join(terms_re)})^2+({'+'.join(terms_im)})^2", chain_occupation(3, t)), fmt="0.000")
    times = f"$A${r0 + 1}:$A${r0 + len(DE_T)}"
    for j in range(4):
        col = get_column_letter(16 + j)
        exp = [1 - 2 * chain_occupation(j, t) for t in DE_T]

        def check(res, exp=exp, j=j):
            got = [r_[0] for r_ in res]
            assert all(abs(g - e) < 3e-3 for g, e in zip(got, exp)), (j, got, exp)
            return f"Differential equations: <Z_{j}(t)> within 0.003 of the exact solution at 13 times" if j == 3 else None
        s.put(f"{col}{r0}", f"Z{j}", BOLD)
        s.call(f"{col}{r0 + 1}:{col}{r0 + len(DE_T)}", "QEVOLVE", [R(ham), R(f"$K${top + 9 + j}"), R(times),
                                                                    R(f"$K${top + 7}"), None, R(A(b))], check, fmt="0.000")
    s.row = r0 + len(DE_T) + 1
    ch = line_chart(s, (1, r0 + 1, r0 + len(DE_T)), (2, r0 + 1, r0 + len(DE_T)), "The wave moving from point 0 to 3",
                    "t", "|c_j|^2")
    from openpyxl.chart import Reference
    for j in range(1, 4):
        ch.add_data(Reference(s.ws, min_col=2 + j, min_row=r0 + 1, max_row=r0 + len(DE_T)), titles_from_data=False)
    s.ws.add_chart(ch, f"J{top + 15}")
    s.tries([
        ("Watch point 3.", "The wave arrives at the far end around t = 2.75 (97% there) and starts back at t = 3: "
         "the exact column agrees."),
        ("Set J to 2.", "Everything happens twice as fast: time and hopping enter only as J t."),
        ("Look at the Sum column.", "Always 1: the evolution is unitary, so the total is conserved, as for the "
         "Schroedinger equation.")])
    s.heading("What to notice")
    s.bullets([
        "Four points need four qubits here (one excitation); a binary encoding needs only log2(points) qubits, which "
        "is where the exponential saving of quantum ODE solvers comes from.",
        "Equations with damping (heat, friction) are not unitary; methods embed them in larger unitary dynamics or "
        "solve them as linear systems (see HHL and QLSA).",
        "Reading the whole solution still costs measurements: as with linear systems, the payoff is in global "
        "quantities."])
    s.page()
    return s


# ==================================================================== the workbook
INTRO = (
    "Quantum algorithms for numerical mathematics: linear systems (HHL and its successors), the polynomial toolkit "
    "behind them (quantum signal processing and the singular value transformation), Monte Carlo and mean estimation "
    "with a quadratic saving, counting, reversible arithmetic, and differential equations by Hamiltonian simulation.",
    "Every circuit is small enough to run here (1 to 11 qubits). The sheets compare each quantum answer with the "
    "classical one computed by formulas.")
LESSONS = (
    ("HHL", "A 2 x 2 linear system solved gate by gate", "4", "Phase estimation (Fundamental)"),
    ("QLSA", "The family of quantum linear solvers; VQLS on your own system", "1", "HHL"),
    ("QSP", "Quantum signal processing: polynomials from one qubit", "1", "-"),
    ("QSVT", "The same polynomial applied to two eigenvalues at once", "2", "QSP"),
    ("Quantum Monte Carlo", "An expectation by maximum-likelihood amplitude estimation", "3",
     "Amplitude estimation (Fundamental)"),
    ("Mean estimation", "The error against the cost, quantum and classical", "3", "Quantum Monte Carlo"),
    ("Quantum counting", "How many items are marked, by phase estimation of Grover", "11", "Grover (Fundamental)"),
    ("Arithmetic", "A reversible ripple-carry adder, on numbers and on a superposition", "8", "-"),
    ("Differential equations", "A wave on 4 points by Hamiltonian simulation (QEVOLVE)", "4", "-"))
PATH = (
    "Linear algebra: HHL, then QLSA; then QSP and QSVT, the modern view of the same task.",
    "Statistics: Quantum Monte Carlo, then Mean estimation.",
    "Discrete: Quantum counting and Arithmetic.",
    "Dynamics: Differential equations.")


def build(book):
    for f in (hhl, qlsa, qsp, qsvt, quantum_monte_carlo, mean_estimation, counting, arithmetic, differential):
        f(book)
    start_sheet(book, INTRO, LESSONS, PATH)
    glossary_sheet(book, (
        ("Condition number", "kappa = largest / smallest singular value of a matrix: how sensitive A x = b is. "
                             "Quantum linear solvers' cost grows with it."),
        ("Block encoding", "A unitary circuit whose top-left block is a given matrix (scaled to norm <= 1)."),
        ("Post-selection", "Keeping only the runs where a helper qubit gave a certain outcome."),
        ("Chebyshev polynomial", "T_d(cos theta) = cos(d theta); the polynomials QSP makes with zero phases."),
        ("MLAE", "Maximum-likelihood amplitude estimation: runs at several depths k, and the theta that explains "
                 "all counts best."),
        ("Reversible circuit", "A circuit that loses no information: every output determines its input. Quantum "
                               "arithmetic is built from them.")))
