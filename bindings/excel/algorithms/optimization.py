# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Optimization algorithms: QAOA, VQE, the variational loop (VQA), quantum annealing, the adiabatic algorithm,
quantum minimum finding, a quantum interior point method, a quantum SDP solver, and the applications."""
import itertools
import math

from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.utils import get_column_letter

from .common import (A, BOLD, F, Formula, NOTE, R, Sheet, TEXT, bits, energy, glossary_sheet, simulate,
                     start_sheet)
from .fundamental import DIFFUSION, MCZ, grover_oracle

TITLE = "Quantum optimization algorithms"
FILE = "QNative-optimization-algorithms.xlsx"

# a weighted graph of 5 vertices for Max-Cut
EDGES = ((0, 1, 1), (1, 2, 1), (2, 3, 1), (3, 4, 1), (4, 0, 1), (0, 2, 2), (1, 3, 1))
NV, EDGE_ROWS = 5, 9                               # rows of the edge table: two are free


def cut_value(x, edges=EDGES):
    return sum(w for i, j, w in edges if (x >> i & 1) != (x >> j & 1))


MAXCUT = max(cut_value(x) for x in range(1 << NV))
TOTAL_W = sum(w for _, _, w in EDGES)


def edge_table(s, top):
    """The editable edge table at A{top}, with the same numbers in D:F for formulas (an empty cell is 0 there).
    Gives the absolute ranges of i, j, w as numbers, and the first row."""
    s.table("A", top, ("Vertex i", "Vertex j", "Weight w"), [])
    s.put(f"D{top}", "i, j, w as numbers", NOTE)
    for k in range(EDGE_ROWS):
        e = EDGES[k] if k < len(EDGES) else (None, None, None)
        rr = top + 1 + k
        for c, v in zip("ABC", e):
            s.inp(f"{c}{rr}", v, "0")
        for c, src, v in zip("DEF", "ABC", e):
            s.put(f"{c}{rr}", F(f"N({src}{rr})", v or 0), NOTE, fmt="0")
    r0, r1 = top + 1, top + EDGE_ROWS
    s.row = r1 + 1
    s.para("Empty rows are for more edges. Vertices are 0-4.", NOTE)
    return f"$D${r0}:$D${r1}", f"$E${r0}:$E${r1}", f"$F${r0}:$F${r1}", r0


def zz_string(i, j, n=NV):
    lo, hi = min(i, j), max(i, j)
    return "I" * (n - 1 - hi) + "Z" + "I" * (hi - lo - 1) + "Z" + "I" * lo


def zz_formula(ic, jc, wc, n=NV):
    return (f'IF({wc}="","",REPT("I",{n - 1}-MAX({ic},{jc}))&"Z"&REPT("I",MAX({ic},{jc})-MIN({ic},{jc})-1)&"Z"&'
            f'REPT("I",MIN({ic},{jc})))')


def x_string(q, n=NV):
    return "I" * (n - 1 - q) + "X" + "I" * q


def maxcut_hamiltonian(s, top, ecol, col="F"):
    """Rows of the Max-Cut Hamiltonian H = sum w/2 Z_i Z_j at {col}{top}: its absolute range"""
    s.put(f"{col}{top}", "Pauli string", BOLD)
    c2 = chr(ord(col) + 1)
    s.put(f"{c2}{top}", "Coefficient", BOLD)
    i0 = ecol[3]
    for k in range(EDGE_ROWS):
        rr, er = top + 1 + k, i0 + k
        e = EDGES[k] if k < len(EDGES) else None
        s.put(f"{col}{rr}", F(zz_formula(f"$A${er}", f"$B${er}", f"$C${er}"), zz_string(e[0], e[1]) if e else ""), MONO_)
        s.put(f"{c2}{rr}", F(f'IF($C${er}="","",$C${er}/2)', e[2] / 2 if e else ""))
    return f"${col}${top + 1}:${c2}${top + EDGE_ROWS}"


from .common import MONO as MONO_  # noqa: E402


def ham_list():
    return [(zz_string(i, j), w / 2) for i, j, w in EDGES]


def brute_cuts(s, top, ecol, title="Every cut, by ordinary formulas"):
    """All 32 cuts with their weight: gives the cell of the best"""
    s.heading(title)
    s.table("A", s.row, ("Sides (vertex 0 last)", "Cut weight"), [])
    t = s.row + 1
    ia, ja, wa = ecol[:3]
    for x in range(1 << NV):
        rr = t + x
        s.put(f"A{rr}", bits(x, NV), MONO_)
        s.put(f"B{rr}", F(f"SUMPRODUCT({wa}*(MID(A{rr},{NV}-{ia},1)<>MID(A{rr},{NV}-{ja},1)))", cut_value(x)), fmt="0")
    s.row = t + (1 << NV)
    best = s.field("Largest cut", F(f"MAX(B{t}:B{t + 31})", MAXCUT), "", "0", inputs=False)
    return best, t


# ==================================================================== QAOA
QAOA_LAYERS = 3
GRID = 7


def qaoa(book):
    s = Sheet(book, "QAOA", "QAOA: the quantum approximate optimization algorithm",
              "Finds good solutions of a problem written as a cost of bits, by alternating the cost and a mixer "
              "in a circuit with a few angles, tuned classically.")
    s.heading("What it is for")
    s.para("Many planning problems ask for the best choice of yes/no decisions: which side of a cut each vertex "
           "goes, which assets to hold, which trucks take which loads. Written as a cost of bits (a QUBO), QAOA "
           "attacks them with shallow circuits that today's quantum computers can run. Here: Max-Cut, splitting "
           "the vertices of a graph in two so that the edges between the halves weigh as much as possible.")
    s.heading("The idea in plain words")
    s.bullets([
        "Start in the superposition of all 32 ways to split the 5 vertices (H on each qubit).",
        "Cost layer: exp(-i gamma C) gives each split a phase proportional to its cost. Mixer layer: exp(-i beta "
        "X) on each qubit mixes the splits.",
        "p layers with 2p angles. A classical optimizer picks the angles that make the expected cost lowest; "
        "measuring then gives good splits most often.",
        "QAOA(cost) does it all in one formula: it trains the angles on this computer, measures, and gives the "
        "best split it saw. Part B below shows the energy landscape of one layer that the training explores."])
    s.heading("Inputs: the graph")
    ecol = edge_table(s, s.row)
    layers = s.field("Layers p", QAOA_LAYERS, "1-8: more layers, better answers, longer training", "0",
                     choices=range(1, 9))
    b, sh = s.settings()

    # cost rows for QAOA: maximise the cut = minimise -cut
    blocks = []
    i0 = ecol[3]
    rows = []
    for k in range(EDGE_ROWS):
        er = i0 + k
        e = EDGES[k] if k < len(EDGES) else None
        rows += [(F(f'IF($C${er}="","",$A${er})', e[0] if e else ""), F(f'IF($C${er}="","",$A${er})', e[0] if e else ""),
                  F(f'IF($C${er}="","",-$C${er})', -e[2] if e else "")),
                 (F(f'IF($C${er}="","",$B${er})', e[1] if e else ""), F(f'IF($C${er}="","",$B${er})', e[1] if e else ""),
                  F(f'IF($C${er}="","",-$C${er})', -e[2] if e else "")),
                 (F(f'IF($C${er}="","",$A${er})', e[0] if e else ""), F(f'IF($C${er}="","",$B${er})', e[1] if e else ""),
                  F(f'IF($C${er}="","",2*$C${er})', 2 * e[2] if e else ""))]
    top = 4
    s.put(f"J{top - 1}", "Part A. The cost for QAOA: minus the cut weight", BOLD)
    for k, h in enumerate(("Bit i", "Bit j", "Cost w")):
        s.put(f"{'JKL'[k]}{top}", h, BOLD)
    s.put(f"M{top}", "Each edge (i, j, w) gives -w x_i - w x_j + 2w x_i x_j: -w when cut, 0 when not.", NOTE)
    for r_, row in enumerate(rows, top + 1):
        for c, v in zip("JKL", row):
            s.put(f"{c}{r_}", v, fmt="0")
    cost = f"$J${top + 1}:$L${top + len(rows)}"
    last = top + len(rows)

    s.heading("Part A. Result of QAOA")
    r0 = s.row
    for k, h in enumerate(("Best split", "Cost", "Share of shots", "Mean cost")):
        s.put(f"{'ABCD'[k]}{r0}", h, BOLD)

    def check(res):
        bits_, c, share, mean = res[0]
        assert -c == MAXCUT and cut_value(int(bits_, 2)) == MAXCUT, (res, MAXCUT)
        return f"QAOA: a cut of weight {int(-c)}, the largest ({bits_}); {share:.0%} of the shots"
    s.call(f"A{r0 + 1}:D{r0 + 1}", "QAOA", [R(cost), R(A(layers)), R(A(sh)), R(A(b))], check)
    s.ws[f"B{r0 + 1}"].number_format = s.ws[f"D{r0 + 1}"].number_format = "0.00"
    s.ws[f"C{r0 + 1}"].number_format = "0%"
    s.row = r0 + 2
    cutw = s.field("Cut weight", F(f"-B{r0 + 1}", lambda res: -book.result("QAOA", f"A{r0 + 1}")[0][1]), "", "0",
                   inputs=False)
    sides = s.field("Sides", F(f'SUBSTITUTE(SUBSTITUTE(A{r0 + 1},"0","A"),"1","B")',
                               lambda res: book.result("QAOA", f"A{r0 + 1}")[0][0].replace("0", "A").replace("1", "B")),
                    "vertex 0 last", inputs=False)
    best, bt = brute_cuts(s, r0 + 1, ecol)
    s.field("QAOA found the largest cut", F(f'IF({A(cutw)}={A(best)},"yes","no")', "yes"), inputs=False)

    # part B: the landscape of one layer
    s.heading("Part B. One layer, by hand: the energy landscape")
    s.para("With one layer the circuit has two angles, gamma and beta. QENERGY computes the expected cost for a grid "
           "of 7 x 7 angle pairs; the table shows the expected cut weight W/2 - E. Green is good. QAOA's training "
           "looks for the top of this landscape (for p layers it has 2p dimensions).")
    hb = last + 3
    hrng = maxcut_hamiltonian(s, hb, ecol, col="J")
    s.put(f"J{hb - 1}", "The Hamiltonian H = sum of w/2 Z_i Z_j (the energy E = W/2 - cut)", BOLD)
    ab = hb + EDGE_ROWS + 2
    s.put(f"J{ab - 1}", "The ansatz: one QAOA layer (p0 = gamma, p1 = beta)", BOLD)
    an_rows = [("; ".join(f"h {q}" for q in range(NV)), None, None, None)]
    for k in range(EDGE_ROWS):
        er = i0 + k
        e = EDGES[k] if k < len(EDGES) else None
        an_rows.append((F(f'IF($C${er}="","","rot")', "rot" if e else ""), F(zz_formula(f"$A${er}", f"$B${er}", f"$C${er}"),
                        zz_string(e[0], e[1]) if e else ""), F(f'IF($C${er}="","","p0")', "p0" if e else ""),
                        F(f'IF($C${er}="","",$C${er})', e[2] if e else "")))
    for q in range(NV):
        an_rows.append(("rot", x_string(q), "p1", None))
    for r_, row in enumerate(an_rows, ab):
        for c, v in zip("JKLM", row):
            if v is not None:
                s.put(f"{c}{r_}", v, MONO_ if c in "JK" else TEXT)
    ans = f"$J${ab}:$M${ab + len(an_rows) - 1}"
    s.put(f"J{ab + len(an_rows)}", "rot P p w is exp(-i p w P): the cost phase for an edge, and the mixer on a qubit.",
          NOTE)
    # parameters
    pb = 5
    s.put(f"P{pb - 2}", "The 49 angle pairs of Part B, and their energies", BOLD)
    for k, h in enumerate(("gamma", "beta", "Energy E")):
        s.put(f"{'PQR'[k]}{pb - 1}", h, BOLD)
    gam = [math.pi / 2 * g / (GRID - 1) for g in range(GRID)]
    params = []
    for g in range(GRID):
        for be in range(GRID):
            rr = pb + g * GRID + be
            s.put(f"P{rr}", F(f"PI()/2*{g}/{GRID - 1}", gam[g]), fmt="0.000")
            s.put(f"Q{rr}", F(f"PI()/2*{be}/{GRID - 1}", gam[be]), fmt="0.000")
            params.append((gam[g], gam[be]))
    pr = f"$P${pb}:$Q${pb + GRID * GRID - 1}"
    H = ham_list()
    an_model = [("; ".join(f"h {q}" for q in range(NV)),)] + [("rot", zz_string(i, j), "p0", w) for i, j, w in EDGES] + \
        [("rot", x_string(q), "p1") for q in range(NV)]
    energies = [energy(H, an_model, list(p_), NV) for p_ in params]

    def check_b(res):
        got = [r_[0] for r_ in res]
        bad = [(k, g, e) for k, (g, e) in enumerate(zip(got, energies)) if abs(g - e) > 1e-9]
        assert not bad and len(got) == len(energies), (len(got), bad[:5])
        bestc = TOTAL_W / 2 - min(got)
        return f"QAOA landscape: {len(got)} energies equal to the model's; the best layer gives an expected cut of {bestc:.2f}"
    s.call(f"R{pb}:R{pb + GRID * GRID - 1}", "QENERGY", [R(hrng), R(ans), R(pr), None, R(A(b))], check_b, fmt="0.000")
    # the grid of expected cuts
    s.row += 1
    g0 = s.row
    s.put(f"A{g0}", "gamma \\ beta", BOLD)
    for be in range(GRID):
        s.put(f"{get_column_letter(2 + be)}{g0}", F(f"PI()/2*{be}/{GRID - 1}", gam[be]), BOLD, fmt="0.00")
    for g in range(GRID):
        rr = g0 + 1 + g
        s.put(f"A{rr}", F(f"PI()/2*{g}/{GRID - 1}", gam[g]), BOLD, fmt="0.00")
        for be in range(GRID):
            idx = g * GRID + be
            s.put(f"{get_column_letter(2 + be)}{rr}",
                  F(f"SUM({ecol[2]})/2-INDEX($R${pb}:$R${pb + GRID * GRID - 1},{idx + 1})",
                    TOTAL_W / 2 - energies[idx]), fmt="0.00")
    rng = f"B{g0 + 1}:{get_column_letter(1 + GRID)}{g0 + GRID}"
    s.ws.conditional_formatting.add(rng, ColorScaleRule(start_type="min", start_color="F8696B", mid_type="percentile",
                                                        mid_value=50, mid_color="FFEB84", end_type="max",
                                                        end_color="63BE7B"))
    s.row = g0 + GRID + 1
    s.field("Best expected cut with one layer", F(f"MAX({rng})", TOTAL_W / 2 - min(energies)), "", "0.00",
            inputs=False)
    s.tries([
        ("Change the weight of edge 0-2 from 2 to 1, or add an edge 2-4.", "The cost table, the best split and the "
         "landscape follow. Check the answer against the table of every cut."),
        ("Set Layers to 1, then 5.", "With 1 layer the best split is still found, but in about 14% of the shots; "
         "with 3 about 40%, with 5 about 50% (the mirror split, sides swapped, takes about as many)."),
        ("Find the best cell of the landscape.", "Its expected cut is below the largest cut: one layer cannot "
         "put all the shots on the best split. That gap is why QAOA uses more layers.")])
    s.heading("What to notice")
    s.bullets([
        "QAOA is a heuristic: no guarantee to find the best answer, but good answers come often. For problems of "
        "this size a laptop finds the best answer instantly; the interest is in what happens at large sizes.",
        "The circuit is shallow: per layer one phase per edge and one rotation per qubit, which suits today's "
        "noisy machines.",
        "The use-case workbook (QNative-usecases.xlsx) applies QAOA to portfolios, routes, loads, depots, "
        "timetables and power units."])
    s.page()
    return s


# ==================================================================== VQE as an optimizer
def vqe_ansatz():
    rows = [("ry", q, f"p{q}") for q in range(NV)]
    rows += [("cx", q, q + 1) for q in range(NV - 1)]
    rows += [("ry", q, f"p{NV + q}") for q in range(NV)]
    return rows


def vqe(book):
    s = Sheet(book, "VQE", "VQE: the variational quantum eigensolver as an optimizer",
              "Finds the lowest energy of a Hamiltonian with a circuit whose angles a classical optimizer tunes. A "
              "problem whose cost is a Hamiltonian is solved by its lowest-energy state.")
    s.heading("What it is for")
    s.para("VQE was made for chemistry (see the Simulation and chemistry workbook), but any cost of bits can be "
           "written as a Hamiltonian of Z's, and its lowest-energy state is the best choice. Here the Max-Cut graph "
           "of the QAOA sheet: H = sum of w/2 Z_i Z_j is lowest for the largest cut.")
    s.heading("The idea in plain words")
    s.bullets([
        "An ansatz: a circuit with 10 angles (an RY on each qubit, a chain of CNOTs, another RY on each). It can "
        "prepare any split, and superpositions of them.",
        "QENERGY gives the energy of the state for some angles; QVQE lets an optimizer (L-BFGS on exact) change "
        "the angles until the energy stops going down.",
        "At the minimum the state is (close to) the best split. A circuit with the angles found, measured, shows "
        "which split it is.",
        "Unlike QAOA's ansatz, this one does not know the problem: it is 'hardware-efficient'. It may stop in a "
        "local minimum: try other starting angles."])
    s.heading("Inputs: the graph")
    ecol = edge_table(s, s.row)
    b, sh = s.settings()
    st = s.field("Start angle", 0.3, "every angle starts here", "0.00")
    top = 4
    hrng = maxcut_hamiltonian(s, top, ecol, col="J")
    s.put(f"J{top - 1}", "The Hamiltonian: sum of w/2 Z_i Z_j", BOLD)
    ab = top + EDGE_ROWS + 3
    s.put(f"J{ab - 1}", "The ansatz: 10 angles p0-p9", BOLD)
    an = vqe_ansatz()
    for r_, row in enumerate(an, ab):
        for c, v in zip("JKL", row):
            s.put(f"{c}{r_}", v, MONO_ if c == "J" else TEXT)
    ans = f"$J${ab}:$L${ab + len(an) - 1}"
    sb = ab + len(an) + 2
    s.put(f"J{sb - 1}", "Start", BOLD)
    for k in range(2 * NV):
        s.put(f"{get_column_letter(10 + k)}{sb}", F(f"{A(st)}", 0.3), fmt="0.00")
    start = f"$J${sb}:${get_column_letter(9 + 2 * NV)}${sb}"
    s.heading("Result")
    q0 = 4                                        # QVQE's row of results, at the right: P to Z
    s.put(f"P{q0 - 1}", "QVQE: the lowest energy, then the angles p0-p9", BOLD)
    s.put(f"P{q0}", "Energy", BOLD)
    for k in range(2 * NV):
        s.put(f"{get_column_letter(17 + k)}{q0}", f"p{k}", BOLD)

    def check(res):
        e = res[0][0]
        assert abs(e - (TOTAL_W / 2 - MAXCUT)) < 1e-6, (e, TOTAL_W / 2 - MAXCUT)
        return f"VQE: lowest energy {e:.6f} = W/2 - {MAXCUT}: the largest cut"
    s.call(f"P{q0 + 1}:{get_column_letter(16 + 2 * NV)}{q0 + 1}", "QVQE", [R(hrng), R(ans), R(start), R(A(b))], check,
           fmt="0.000")
    vq = lambda: book.result("VQE", f"P{q0 + 1}")[0]
    s.field("Lowest energy E", F(f"P{q0 + 1}", lambda res: vq()[0]), "from QVQE (P5)", "0.000", inputs=False)
    s.field("Expected cut weight W/2 - E", F(f"SUM({ecol[2]})/2-P{q0 + 1}", lambda res: TOTAL_W / 2 - vq()[0]), "",
            "0.000", inputs=False)
    # the circuit with the angles found, measured
    s.heading("The state found, measured")
    cb = sb + 3
    s.put(f"J{cb - 1}", "The ansatz with the angles found, as a circuit for QCOUNTS", BOLD)
    crow = []
    for r_, row in enumerate(an, cb):
        if row[0] == "ry":
            k = int(row[2][1:])
            crow.append(("ry", row[1], F(f"{get_column_letter(17 + k)}{q0 + 1}", (lambda k: lambda res: vq()[1 + k])(k))))
        else:
            crow.append(row)
    for r_, row in enumerate(crow, cb):
        for c, v in zip("JKL", row):
            s.put(f"{c}{r_}", v, MONO_ if c == "J" else TEXT, fmt="0.000" if c == "L" else None)
    circ = f"$J${cb}:$L${cb + len(crow) - 1}"
    m0 = s.row
    s.table("A", m0, ("Outcome", "Count", "Cut weight"), [])
    first, lastr = m0 + 1, m0 + 8
    ia, ja, wa = ecol[:3]
    for rr in range(first, lastr + 1):
        s.put(f"C{rr}", F(f'IF(ISNUMBER(B{rr}),SUMPRODUCT({wa}*(MID(A{rr},{NV}-{ia},1)<>MID(A{rr},{NV}-{ja},1))),"")',
                          None), fmt="0")

    def check_c(res):
        rows = [r_ for r_ in res if r_ and r_[0] not in (None, "")]
        good = sum(r_[1] for r_ in rows if cut_value(int(r_[0], 2)) == MAXCUT)
        assert good > 950, rows
        return f"VQE state measured: a largest cut (weight {MAXCUT}) in {int(good)} of 1000 shots"
    s.call(f"A{first}:B{lastr}", "QCOUNTS", [R(circ), R(A(sh)), R(A(b))], check_c, fmt="0")
    s.ws[f"A{first}"].number_format = "@"
    s.row = lastr + 1
    s.para("Unused rows show #N/A.", NOTE)
    s.tries([
        ("Change the start angle to 0.1, 1, 2.", "The optimizer may land in another minimum: a worse cut, or the "
         "same cut with the sides swapped (a cut and its mirror have the same weight)."),
        ("Set Backend to simulator.", "Energies are now measured with shot noise and the optimizer is SPSA: the "
         "answer is near the minimum, not at it."),
        ("Compare with the QAOA sheet.", "Both find the largest cut here. QAOA's circuit is built from the problem; "
         "this one is generic, with more angles to tune.")])
    s.heading("What to notice")
    s.bullets([
        "VQE needs only shallow circuits and a classical optimizer: suited to today's machines. The price is many "
        "circuit runs, and optimizers that can get stuck.",
        "The energy W/2 - E is the expected cut weight of the state: when it equals the largest cut, the state is "
        "the best split (or a mixture of the best splits)."])
    s.page()
    return s


# ==================================================================== VQA: the loop by hand
VQA_H = (("ZZ", 1.0), ("XI", 0.5), ("IX", 0.5))
VQA_ANSATZ = (("ry", 0, "p0"), ("ry", 1, "p1"), ("cx", 0, 1))
VQA_START, VQA_RATE, VQA_STEPS = (0.4, 0.4), 0.8, 12


def vqa(book):
    s = Sheet(book, "VQA", "Variational quantum algorithms (VQA): the loop by hand",
              "A family of algorithms: a quantum circuit with adjustable angles, a cost measured on it, and a "
              "classical optimizer that adjusts the angles. QAOA, VQE, quantum neural networks are all VQAs.")
    s.heading("What it is for")
    s.para("Today's quantum computers are noisy and small, so useful circuits must be short. Variational "
           "algorithms keep the circuit short and move the hard work into a classical loop. This sheet runs the "
           "loop in plain sight: each row is one step of gradient descent, with the gradient measured on the "
           "quantum computer by the parameter-shift rule.")
    s.heading("The idea in plain words")
    s.bullets([
        "The problem: the lowest energy of H = ZZ + 0.5 XI + 0.5 IX on 2 qubits (exactly -sqrt(2) = -1.41421).",
        "The ansatz: RY(p0) on qubit 0, RY(p1) on qubit 1, a CNOT. The energy E(p0, p1) comes from QENERGY.",
        "The gradient: for an RY angle, dE/dp = (E(p + pi/2) - E(p - pi/2)) / 2. It is exact, and it is measured "
        "with the same circuit: the parameter-shift rule. The energies of each step are at the right (columns P "
        "to AD).",
        "A step: p <- p - rate x gradient. Repeat: the energy goes down to the minimum."])
    s.heading("Inputs")
    p0 = s.field("Start p0", VQA_START[0], "radians", "0.00")
    p1 = s.field("Start p1", VQA_START[1], "radians", "0.00")
    rate = s.field("Learning rate", VQA_RATE, "the size of a step", "0.00")
    b = s.field("Backend", "exact", "exact here; simulator adds shot noise to every energy",
                choices=("exact", "simulator", "ibm", "qdmi"))
    top = 4
    s.put(f"J{top - 1}", "The Hamiltonian and the ansatz", BOLD)
    for r_, (ps, c) in enumerate(VQA_H, top):
        s.put(f"J{r_}", ps, MONO_)
        s.put(f"K{r_}", c)
    ham = f"$J${top}:$K${top + 2}"
    for r_, row in enumerate(VQA_ANSATZ, top + 4):
        for c, v in zip("JKL", row):
            s.put(f"{c}{r_}", v, MONO_ if c == "J" else TEXT)
    ans = f"$J${top + 4}:$L${top + 6}"
    s.heading("The loop: one step in each row")
    t0 = s.row
    heads = ("Step", "p0", "p1", "Energy", "grad p0", "grad p1")
    for k, h in enumerate(heads):
        s.put(f"{get_column_letter(1 + k)}{t0}", h, BOLD)
    # the shifted parameter sets and their energies live at the right, columns P-AD
    s.put(f"P{t0 - 1}", "For each step: the parameter pairs QENERGY takes (p, p0 +- pi/2, p1 +- pi/2) and their energies",
          NOTE)
    names = ("p", "p0+", "p0-", "p1+", "p1-")
    for n_, nm in enumerate(names):
        s.put(f"{get_column_letter(16 + 3 * n_)}{t0}", f"{nm}: p0", BOLD)
        s.put(f"{get_column_letter(17 + 3 * n_)}{t0}", "p1", BOLD)
        s.put(f"{get_column_letter(18 + 3 * n_)}{t0}", "E", BOLD)
    th = list(VQA_START)
    H = list(VQA_H)
    for k in range(VQA_STEPS):
        rr = t0 + 1 + k
        s.put(f"A{rr}", k, fmt="0")
        if k == 0:
            s.put(f"B{rr}", F(A(p0), th[0]), fmt="0.0000")
            s.put(f"C{rr}", F(A(p1), th[1]), fmt="0.0000")
        else:
            s.put(f"B{rr}", F(f"B{rr - 1}-{A(rate)}*E{rr - 1}", th[0]), fmt="0.0000")
            s.put(f"C{rr}", F(f"C{rr - 1}-{A(rate)}*F{rr - 1}", th[1]), fmt="0.0000")
        sets = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]
        es, ecell = [], []
        for n_, (d0, d1) in enumerate(sets):
            c0 = get_column_letter(16 + 3 * n_)
            c1 = get_column_letter(17 + 3 * n_)
            ce = get_column_letter(18 + 3 * n_)
            s.put(f"{c0}{rr}", F(f"B{rr}" + (f"+{d0}*PI()/2" if d0 else ""), th[0] + d0 * math.pi / 2), NOTE,
                  fmt="0.000")
            s.put(f"{c1}{rr}", F(f"C{rr}" + (f"+{d1}*PI()/2" if d1 else ""), th[1] + d1 * math.pi / 2), NOTE,
                  fmt="0.000")
            e = energy(H, list(VQA_ANSATZ), [th[0] + d0 * math.pi / 2, th[1] + d1 * math.pi / 2], 2)
            es.append(e)
            ecell.append(f"{ce}{rr}")

            def chk(res, e=e, k=k, n_=n_):
                assert abs(res - e) < 1e-9, (res, e)
                return f"step {k}, energy {res:.6f}" if n_ == 0 and k in (0, VQA_STEPS - 1) else None
            s.call(f"{ce}{rr}", "QENERGY", [R(ham), R(ans), R(f"${c0}${rr}:${c1}${rr}"), None, R(A(b))], chk,
                   fmt="0.00000")
        g0 = (es[1] - es[2]) / 2
        g1 = (es[3] - es[4]) / 2
        s.put(f"D{rr}", F(f"{ecell[0]}", es[0]), fmt="0.00000")
        s.put(f"E{rr}", F(f"({ecell[1]}-{ecell[2]})/2", g0), fmt="0.0000")
        s.put(f"F{rr}", F(f"({ecell[3]}-{ecell[4]})/2", g1), fmt="0.0000")
        th = [th[0] - VQA_RATE * g0, th[1] - VQA_RATE * g1]
        if k == VQA_STEPS - 1:
            final = es[0]
    assert final < -1.41, final
    s.row = t0 + VQA_STEPS + 1
    s.field("Exact lowest energy", F("-SQRT(2)", -math.sqrt(2)), "", "0.00000", inputs=False)
    s.field("Gap after the last step", F(f"D{t0 + VQA_STEPS}+SQRT(2)", final + math.sqrt(2)), "", "0.00000",
            inputs=False)
    s.ws.add_chart(line_chart(s, (1, t0 + 1, t0 + VQA_STEPS), (4, t0 + 1, t0 + VQA_STEPS), "Energy at each step",
                              "Step", "Energy"), f"J{top + 9}")
    s.tries([
        ("Set the learning rate to 0.1, then 1.5.", "Small steps: slow but steady. Large steps overshoot and the "
         "energy jumps around."),
        ("Start at p0 = 0, p1 = 0.", "The gradient of p0 is 0 there (a saddle): p0 never moves. Optimizers must "
         "avoid such points; QVQE starts a little away from zeros."),
        ("Set Backend to simulator.", "Every energy now has shot noise (1024 shots each), and so has the gradient: "
         "the path wobbles. This is what a real device gives.")])
    s.heading("What to notice")
    s.bullets([
        "Each step costs 5 energy evaluations here (the energy and 2 per angle). With hundreds of angles the "
        "gradients dominate the cost of a VQA.",
        "The parameter-shift rule is exact, not a finite difference: it works with the large shift pi/2, which "
        "keeps it robust to noise.",
        "QVQE (VQE sheet) is this loop done by L-BFGS or SPSA inside the add-in; QAOA trains its angles the same "
        "way."])
    s.page()
    return s


def line_chart(s, xs, ys, title, x, y):
    from openpyxl.chart import LineChart, Reference
    from .common import finish
    ch = LineChart()
    ch.add_data(Reference(s.ws, min_col=ys[0], min_row=ys[1], max_row=ys[2]), titles_from_data=False)
    ch.set_categories(Reference(s.ws, min_col=xs[0], min_row=xs[1], max_row=xs[2]))
    finish(ch, title, x, y, 14, 7)
    ch.legend = None
    return ch


# ==================================================================== quantum annealing, digitized
ANN_J = ((0, 1, 1.0), (1, 2, 1.0), (2, 3, 1.0), (3, 0, 1.0))
ANN_H = (0.5, 0.0, 0.0, 0.0)
ANN_T, ANN_M = 6.0, 10


def ising_energy(x, J=ANN_J, h=ANN_H):
    sp = [1 - 2 * (x >> q & 1) for q in range(4)]
    return sum(w * sp[i] * sp[j] for i, j, w in J) + sum(h[q] * sp[q] for q in range(4))


def anneal_model(T, M=ANN_M, J=ANN_J, h=ANN_H):
    dt = T / M
    rows = [("h 0; h 1; h 2; h 3",)]
    for k in range(M):
        sk = (k + 0.5) / M
        for i, j, w in J:
            rows += [("cx", i, j), ("rz", j, 2 * w * sk * dt), ("cx", i, j)]
        rows += [("rz", q, 2 * h[q] * sk * dt) for q in range(4)]
        rows += [("rx", q, -2 * (1 - sk) * dt) for q in range(4)]
    return rows


def annealing(book):
    s = Sheet(book, "Annealing", "Quantum annealing: cooling into the best answer",
              "Solves an optimization problem by slowly turning a simple Hamiltonian, whose lowest state is easy to "
              "make, into the problem's Hamiltonian, whose lowest state is the answer.")
    s.heading("What it is for")
    s.para("Quantum annealers (D-Wave's, with thousands of qubits) solve problems written as an Ising model: spins "
           "s_i = +1 or -1 with couplings J_ij and fields h_i, and an energy E = sum J s_i s_j + sum h s_i to make "
           "as low as possible. Any QUBO can be written this way. On a gate-based computer annealing is run in "
           "small time steps: digitized annealing, which this sheet does.")
    s.heading("The idea in plain words")
    s.bullets([
        "Start: all qubits in |+>, the lowest state of the mixer -sum X (H on each qubit).",
        "Over a time T, H(s) = (1 - s)(-sum X) + s H_problem, with s going from 0 to 1 in 10 steps. In each step "
        "the circuit applies exp(-i H_problem s dt) (CNOT-RZ-CNOT for a coupling, RZ for a field) and exp(-i "
        "(1 - s)(-X) dt) (an RX on each qubit).",
        "If the change is slow enough the state stays the lowest state all the way, and ends in the problem's "
        "best answer. Too fast, and it gets excited into worse answers.",
        "Here: 4 spins on a ring, each pair wanting to differ (J = +1), and a field on spin 0. The best answer is "
        "0101 (spin 0 down)."])
    s.heading("Inputs")
    s.table("A", s.row, ("Spin i", "Spin j", "Coupling J"), [])
    jt = s.row + 1
    for k, (i, j, w) in enumerate(ANN_J):
        s.put(f"A{jt + k}", i, fmt="0")
        s.put(f"B{jt + k}", j, fmt="0")
        s.inp(f"C{jt + k}", w, "0.0")
    s.row = jt + 4
    s.table("A", s.row, ("Spin", "Field h"), [])
    ht = s.row + 1
    for q in range(4):
        s.put(f"A{ht + q}", q, fmt="0")
        s.inp(f"B{ht + q}", ANN_H[q], "0.0")
    s.row = ht + 4
    T = s.field("Total time T", ANN_T, "longer is slower, so closer to adiabatic", "0.0")
    b, sh = s.settings()
    dt = s.field("Step dt = T / 10", F(f"{A(T)}/{ANN_M}", ANN_T / ANN_M), "", "0.000", inputs=False)
    blocks = [("Start: all qubits in |+>", [("h 0; h 1; h 2; h 3",)])]
    for k in range(ANN_M):
        sk = (k + 0.5) / ANN_M
        rows = []
        for e, (i, j, w) in enumerate(ANN_J):
            rows += [("cx", i, j), ("rz", j, F(f"2*$C${jt + e}*{sk}*{A(dt)}", 2 * w * sk * ANN_T / ANN_M)), ("cx", i, j)]
        rows += [("rz", q, F(f"2*$B${ht + q}*{sk}*{A(dt)}", 2 * ANN_H[q] * sk * ANN_T / ANN_M)) for q in range(4)]
        rows += [("rx", q, F(f"-2*(1-{sk})*{A(dt)}", -2 * (1 - sk) * ANN_T / ANN_M)) for q in range(4)]
        blocks.append((f"Step {k + 1}, s = {sk:.2f}: couplings, fields (x s), mixer (x (1 - s))", rows))
    gates, last = s.circuit(blocks)
    probs = simulate(anneal_model(ANN_T), 4)
    ground = min(range(16), key=ising_energy)
    s.heading("Result")
    top = s.row
    s.table("A", top, ("State", "Outcome", "Energy", "Count", "Share"), [])
    first, lastr = top + 1, top + 16
    for x in range(16):
        rr = first + x
        s.put(f"A{rr}", x, fmt="0")
        s.put(f"B{rr}", bits(x, 4), NOTE)
        spins = [f"(1-2*MOD(INT(A{rr}/{2 ** q}),2))" for q in range(4)]
        e = "+".join(f"$C${jt + k}*{spins[i]}*{spins[j]}" for k, (i, j, _) in enumerate(ANN_J)) + "+" + \
            "+".join(f"$B${ht + q}*{spins[q]}" for q in range(4))
        s.put(f"C{rr}", F(e, ising_energy(x)), fmt="0.0")
        s.put(f"E{rr}", F(f"IF({A(sh)}=0,0,D{rr}/{A(sh)})", None), fmt="0.0%")

    def check(res):
        got = [r_[0] / 1000 for r_ in res]
        assert abs(got[ground] - probs[ground]) < 0.05 and probs[ground] > 0.5, (got[ground], probs[ground])
        return f"Annealing: the best state {bits(ground, 4)} in {got[ground]:.0%} of the shots (model {probs[ground]:.0%}); a guess gives 6%"
    s.call(f"D{first}:D{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$B${first}:$B${lastr}")], check, fmt="0")
    s.row = lastr + 1
    lo = s.field("Lowest energy", F(f"MIN(C{first}:C{lastr})", ising_energy(ground)), "", "0.0", inputs=False)
    s.field("Share of shots at the lowest energy", F(f"SUMIF(C{first}:C{lastr},{A(lo)},E{first}:E{lastr})", None),
            "1/16 = 6% for a random guess", "0%", inputs=False)
    s.field("Mean energy of the shots", F(f"SUMPRODUCT(C{first}:C{lastr},E{first}:E{lastr})", None), "", "0.00",
            inputs=False)
    s.bars(f"P4", (2, first, lastr), (5, first, lastr), "Measured states", "State (spin 3 first)", "Share", width=14,
           height=7)
    s.tries([
        ("Set T to 0.5, 2, 6, 9.", "The best answer comes in about 9%, 34%, 58%, 64% of the shots: slower is "
         "better."),
        ("Set T to 20.", "It falls to about 12%: with only 10 steps, each step is now too long to follow the "
         "changing Hamiltonian (Trotter error). A longer anneal needs more steps."),
        ("Set the field on spin 0 to 0.", "Two best answers now, 0101 and 1010, with equal shares: the field was "
         "what chose between them."),
        ("Make one coupling -1.", "The ring becomes frustrated: no state satisfies every pair; look at which "
         "states have the lowest energy now.")])
    s.heading("What to notice")
    s.bullets([
        "The adiabatic theorem says how slow is slow enough: T must be large compared to 1 / gap^2, where the gap "
        "is the smallest energy difference between the lowest state and the next. The Adiabatic sheet shows it.",
        "Annealers do this in hardware, continuously, at milli-kelvin temperatures. QAOA (first sheet) is the "
        "same circuit with few steps and trained angles instead of a fixed schedule."])
    s.page()
    return s


# ==================================================================== the adiabatic algorithm
AD_G, AD_N = 0.4, 20
AD_TS = (0.5, 1, 2, 4, 8, 16)


def adiabatic_rows(T, g=AD_G, n=AD_N):
    dt = T / n
    rows = [("h", 0)]
    for k in range(n):
        sk = (k + 0.5) / n
        rows += [("rx", 0, -2 * (1 - sk) * g * dt), ("rz", 0, -2 * sk * dt)]
    return rows


def adiabatic(book):
    s = Sheet(book, "Adiabatic", "The quantum adiabatic algorithm: slow enough to stay in the ground state",
              "Prepares the lowest state of a problem by changing a Hamiltonian slowly; the adiabatic theorem says "
              "how slowly: the time needed grows like 1 / gap^2.")
    s.heading("What it is for")
    s.para("Adiabatic quantum computing is a model of computation equivalent to circuits: an answer is encoded in "
           "the lowest state of a final Hamiltonian, reached by slowly deforming an easy one. Its speed is set by "
           "the minimum gap along the way. Hard problems have tiny gaps; this sheet makes the gap adjustable, on one "
           "qubit, so the effect is easy to see.")
    s.heading("The idea in plain words")
    s.bullets([
        "H(s) = -(1 - s) g X - s Z, for s from 0 to 1. At s = 0 the lowest state is |+> (made with H); at s = 1 it "
        "is |0>, the 'answer'.",
        "The gap between the two energy levels is 2 sqrt((1 - s)^2 g^2 + s^2). Its minimum, 2g / sqrt(1 + g^2), "
        "is small when g is small.",
        "The circuit runs H(s) for a total time T in 20 steps (an RX and an RZ each). For each T in the table "
        "QCOUNTS measures how often the qubit ends in |0>, the lowest state.",
        "Large T: the state follows the lowest level (success near 100%). Small T: it is left behind."])
    s.heading("Inputs")
    g = s.field("g, the strength of the start Hamiltonian", AD_G, "smaller g, smaller gap, longer time needed",
                "0.00")
    sh = s.field("Shots", 1000, "", "0")
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    s.field("Minimum gap", F(f"2*{A(g)}/SQRT(1+{A(g)}^2)", 2 * AD_G / math.sqrt(1 + AD_G ** 2)), "", "0.000",
            inputs=False)
    s.heading("Success against the total time T")
    t0 = s.row
    s.table("A", t0, ("Total time T", "Count of |0>", "Success"), [])
    rows_t = []
    for k, T in enumerate(AD_TS):
        rows_t.append(t0 + 1 + k)
        s.inp(f"A{t0 + 1 + k}", T, "0.0")
        s.put(f"C{t0 + 1 + k}", F(f"IF({A(sh)}=0,0,B{t0 + 1 + k}/{A(sh)})", None), fmt="0%")
    s.row = t0 + len(AD_TS) + 1
    # one circuit for each T, stacked at the right
    top = 4
    s.put(f"J{top - 1}", "A circuit for each total time T (the first is shown in full; all have the same form)", BOLD)
    r = top
    for k, T in enumerate(AD_TS):
        tc = f"$A${t0 + 1 + k}"
        rows = [("h", 0)]
        for st in range(AD_N):
            sk = (st + 0.5) / AD_N
            rows += [("rx", 0, F(f"-2*(1-{sk})*{A(g)}*{tc}/{AD_N}", -2 * (1 - sk) * AD_G * T / AD_N)),
                     ("rz", 0, F(f"-2*{sk}*{tc}/{AD_N}", -2 * sk * T / AD_N))]
        s.put(f"J{r}", f"T = row {t0 + 1 + k}: H, then 20 steps of RX(-2(1 - s) g dt) and RZ(-2 s dt)", NOTE)
        for i, row in enumerate(rows, r):
            for c, v in zip("KLN", row):
                s.put(f"{c}{i}", v, MONO_ if c == "K" else TEXT, fmt="0.0000" if c == "N" else None)
        rng = f"$K${r}:$N${r + len(rows) - 1}"
        p0 = simulate(adiabatic_rows(T), 1)[0]

        def check(res, T=T, p0=p0):
            got = res / 1000 if not isinstance(res, list) else res[0][0] / 1000
            assert abs(got - p0) < 0.05, (T, got, p0)
            return f"Adiabatic: T = {T}: success {got:.0%} (model {p0:.0%})"
        s.call(f"B{t0 + 1 + k}", "QCOUNTS", [R(rng), R(A(sh)), R(A(b)), "0"], check, fmt="0")
        r += len(rows) + 1
    assert simulate(adiabatic_rows(16), 1)[0] > 0.9 and simulate(adiabatic_rows(0.5), 1)[0] < 0.7
    s.ws.add_chart(line_chart(s, (1, t0 + 1, t0 + len(AD_TS)), (3, t0 + 1, t0 + len(AD_TS)), "Success against T", "T",
                              "Success"), f"A{s.row + 1}")
    s.row += 16
    s.tries([
        ("Set g to 1.", "A large gap: T = 4 is already 98%."),
        ("Set g to 0.15.", "A small gap: T = 16 gives only about 77%; type 32 in the last row of the table (87%). "
         "The time needed grows roughly like 1 / gap^2."),
        ("Type other times in the T column.", "Each T has its own circuit at the right; the success follows.")])
    s.heading("What to notice")
    s.bullets([
        "For hard optimization problems the minimum gap can shrink exponentially with the problem size, and then "
        "the adiabatic algorithm needs exponential time too: it is no magic solver of NP-hard problems.",
        "Annealing is the same idea run in noisy hardware, often faster than the adiabatic limit, as a heuristic.",
        "Success is not monotone at small T: the state can oscillate between the levels (Landau-Zener transitions)."])
    s.page()
    return s


# ==================================================================== quantum minimum finding
MIN_VALUES = (42, 17, 63, 29, 8, 51, 36, 22, 57, 13, 45, 31, 60, 26, 39, 48)
MIN_START, MIN_STEPS, MIN_ROUNDS = 0, 6, 3


def min_rounds(m, n=16):
    if m == 0:
        return 0
    return max(0, round_half_up(math.pi / (4 * math.asin(math.sqrt(m / n))) - 0.5))


def round_half_up(v):
    return int(math.floor(v + 0.5))


def minimum_finding(book):
    s = Sheet(book, "Minimum finding", "Quantum minimum finding (Durr-Hoyer): the smallest of N values",
              "Finds the smallest of N values with about sqrt(N) looks, by repeating Grover's search for 'a value "
              "below the best one so far'.")
    s.heading("What it is for")
    s.para("A list of N values with no order: classically the minimum needs all N looks. Durr and Hoyer's algorithm "
           "uses Grover's search as a subroutine and needs about 22.5 sqrt(N) looks in the worst case, fewer on "
           "average: a quadratic speed-up for minimum finding, and so for brute-force optimization.")
    s.heading("The idea in plain words")
    s.bullets([
        "Keep a threshold: the best value so far. Start from a random item (here item 0).",
        "Grover's search with an oracle that marks every item below the threshold. With M marked items of 16, "
        "about (pi/4) sqrt(16/M) rounds; the Rounds column computes it.",
        "Measure once (1 shot). If the item found is below the threshold, it becomes the new threshold.",
        "Repeat until nothing is below: the threshold is the minimum. Each row of the table is one step; the "
        "oracle of each step is built from the threshold of the row before."])
    s.heading("Inputs: 16 values")
    vt = s.row
    s.table("A", vt, ("Item", "Value"), [])
    for i, v in enumerate(MIN_VALUES):
        s.put(f"A{vt + 1 + i}", i, fmt="0")
        s.inp(f"B{vt + 1 + i}", v, "0")
    vals = f"$B${vt + 1}:$B${vt + 16}"
    s.row = vt + 17
    st = s.field("Start item", MIN_START, "", "0", choices=range(16))
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    s.field("True minimum (classical)", F(f"MIN({vals})", min(MIN_VALUES)), "for checking", "0", inputs=False)
    s.heading("The steps")
    t0 = s.row
    for k, h in enumerate(("Step", "Threshold", "Below it (M)", "Rounds", "Outcome", "Count", "Item", "Its value")):
        s.put(f"{'ABCDEFGH'[k]}{t0}", h, BOLD)
    # circuits at the right, one per step
    top = 4
    s.put(f"J{top - 1}", "A circuit for each step: H, then the rounds (oracle for 'below the threshold', diffusion)", BOLD)
    r = top
    state = {"thr": MIN_VALUES[MIN_START]}
    for k in range(MIN_STEPS):
        rr = t0 + 1 + k
        s.put(f"A{rr}", k + 1, fmt="0")
        prev_thr = (lambda res, k=k: min_chain(book, k)["thr"])
        if k == 0:
            s.put(f"B{rr}", F(f"INDEX({vals},{A(st)}+1)", MIN_VALUES[MIN_START]), fmt="0")
        else:
            s.put(f"B{rr}", F(f"IF(ISNUMBER(H{rr - 1}),MIN(B{rr - 1},H{rr - 1}),B{rr - 1})", prev_thr), fmt="0")
        s.put(f"C{rr}", F(f"COUNTIF({vals},\"<\"&B{rr})", lambda res, k=k: min_chain(book, k)["m"]), fmt="0")
        s.put(f"D{rr}", F(f"IF(C{rr}=0,0,MAX(0,ROUND(PI()/(4*ASIN(SQRT(C{rr}/16)))-0.5,0)))",
                          lambda res, k=k: min_rounds(min_chain(book, k)["m"])), fmt="0")
        s.put(f"G{rr}", F(f'IFERROR(BIN2DEC(RIGHT(E{rr},4)),"")', lambda res, k=k: min_chain(book, k + 1).get("item", "")),
              fmt="0")
        s.put(f"H{rr}", F(f'IF(G{rr}="","",INDEX({vals},G{rr}+1))', lambda res, k=k: min_chain(book, k + 1).get("value", "")),
              fmt="0")
        # the circuit of this step
        oracle = "&".join(f'IF($B${vt + 1 + i}<$B${rr},"{grover_oracle(i)}","")' for i in range(16))
        rows = [("h 0; h 1; h 2; h 3",)]
        for j in range(1, MIN_ROUNDS + 1):
            rows.append((F(f'IF($D${rr}>={j},{oracle},"")', lambda res, k=k, j=j: min_oracle(book, k, j)),))
            rows.append((F(f'IF($D${rr}>={j},"{DIFFUSION}","")', lambda res, k=k, j=j: DIFFUSION
                           if min_rounds(min_chain(book, k)["m"]) >= j else ""),))
        s.put(f"J{r}", f"Step {k + 1}", NOTE)
        for i, row in enumerate(rows, r):
            s.put(f"K{i}", row[0], MONO_)
        rng = f"$K${r}:$K${r + len(rows) - 1}"

        def check(res, k=k):
            ch = min_chain(book, k + 1)
            return (f"Minimum finding: step {k + 1}, threshold {min_chain(book, k)['thr']}, measured item {ch['item']} "
                    f"(value {ch['value']})")
        s.call(f"E{rr}:F{rr}", "QCOUNTS", [R(rng), 1, R(A(b))], check, fmt="0")
        s.ws[f"E{rr}"].number_format = "@"
        r += len(rows) + 1
    s.row = t0 + MIN_STEPS + 1
    fin = s.field("Minimum found", F(f"IF(ISNUMBER(H{t0 + MIN_STEPS}),MIN(B{t0 + MIN_STEPS},H{t0 + MIN_STEPS}),"
                                     f"B{t0 + MIN_STEPS})", lambda res: min_chain(book, MIN_STEPS)["thr"]), "", "0",
                  inputs=False)
    s.field("Right?", F(f'IF({A(fin)}=MIN({vals}),"yes","not yet: more steps")',
                        lambda res: "yes" if min_chain(book, MIN_STEPS)["thr"] == min(MIN_VALUES) else
                        "not yet: more steps"), inputs=False)
    s.tries([
        ("Press F9 (recalculate) a few times.", "Each shot is random, so the path changes; the minimum is reached in "
         "a few steps almost every time."),
        ("Change the start item to the item of the largest value.", "More items are below at first; the first "
         "steps then use 0 or 1 rounds, because a plain measurement already finds a smaller value often."),
        ("Make two values equal to the minimum.", "Either can be found; the threshold stops at the minimum value.")])
    s.heading("What to notice")
    s.bullets([
        "The number of rounds adapts to M, the number of values below the threshold: few rounds when many are "
        "below, more as the threshold falls.",
        "A real implementation does not know M: Durr and Hoyer pick the rounds at random in a growing range, "
        "which keeps the total near sqrt(N).",
        "The oracle here compares stored values; in an optimization the oracle computes a cost from the bits, which "
        "makes minimum finding a quadratic speed-up for any brute-force search."])
    s.page()
    return s


def min_chain(book, k):
    """the state before step k+1 (k = 0: the start): threshold, M, and the item measured in step k"""
    thr = MIN_VALUES[MIN_START]
    out = {"thr": thr, "m": sum(v < thr for v in MIN_VALUES)}
    for step in range(k):
        res = book.result("Minimum finding", f"E{min_rows(book)[step]}")
        if res is None:
            return out
        item = int(res[0][0][-4:], 2)
        val = MIN_VALUES[item]
        out = {"thr": min(out["thr"], val), "item": item, "value": val}
        out["m"] = sum(v < out["thr"] for v in MIN_VALUES)
    return out


def min_rows(book):
    """the rows of the steps"""
    calls = [c for c in book.calls if c["sheet"] == "Minimum finding"]
    return [int("".join(ch for ch in c["ref"].split(":")[0] if ch.isdigit())) for c in calls]


def min_oracle(book, k, j):
    st = min_chain(book, k)
    if min_rounds(st["m"]) < j:
        return ""
    return "".join(grover_oracle(i) for i, v in enumerate(MIN_VALUES) if v < st["thr"])



# ==================================================================== a quantum interior point method
QP_Q = ((2.0, 0.5), (0.5, 1.0))
QP_C = (-2.0, 1.0)
QP_X0, QP_MU0, QP_ITER = (1.0, 1.0), 1.0, 7


def qp_path():
    """the barrier method's iterations: (mu, x, d, alpha, M, r) for each"""
    x, mu, out = list(QP_X0), QP_MU0, []
    Q, c = QP_Q, QP_C
    for k in range(QP_ITER):
        M = [[Q[0][0] + mu / x[0] ** 2, Q[0][1]], [Q[1][0], Q[1][1] + mu / x[1] ** 2]]
        g = [Q[0][0] * x[0] + Q[0][1] * x[1] + c[0] - mu / x[0], Q[1][0] * x[0] + Q[1][1] * x[1] + c[1] - mu / x[1]]
        r = [-g[0], -g[1]]
        det = M[0][0] * M[1][1] - M[0][1] * M[1][0]
        d = [(M[1][1] * r[0] - M[0][1] * r[1]) / det, (M[0][0] * r[1] - M[1][0] * r[0]) / det]
        lim = [(-0.9 * x[i] / d[i]) if d[i] < 0 else 10.0 for i in range(2)]
        alpha = min(1.0, lim[0], lim[1])
        out.append(dict(mu=mu, x=list(x), d=d, alpha=alpha, M=M, r=r))
        x = [x[0] + alpha * d[0], x[1] + alpha * d[1]]
        mu /= 4
    out.append(dict(mu=mu, x=x))
    return out


def vqls_hamiltonian(M, r):
    """H = M (I - |b><b|) M for b = r/|r|, as coefficients of I, X, Z"""
    n = math.hypot(*r)
    b = (r[0] / n, r[1] / n)
    P = [[1 - b[0] * b[0], -b[0] * b[1]], [-b[0] * b[1], 1 - b[1] * b[1]]]
    MP = [[sum(M[i][k] * P[k][j] for k in range(2)) for j in range(2)] for i in range(2)]
    H = [[sum(MP[i][k] * M[k][j] for k in range(2)) for j in range(2)] for i in range(2)]
    return (H[0][0] + H[1][1]) / 2, H[0][1], (H[0][0] - H[1][1]) / 2


def interior_point(book):
    s = Sheet(book, "Interior point", "A quantum interior point method: Newton steps by a quantum linear solver",
              "Interior point methods solve linear, quadratic and conic programs by a sequence of Newton steps; "
              "each step solves a linear system. Quantum interior point methods (QIPM) hand those systems to a "
              "quantum linear-system algorithm.")
    s.heading("What it is for")
    s.para("Interior point methods are the workhorse of mathematical optimization (linear programming, portfolio "
           "models with constraints, semidefinite programs). Their cost is dominated by solving one linear system per "
           "iteration. Quantum linear solvers (HHL, variational solvers; see the Numerical workbook) can produce the "
           "solution as a quantum state; the proposed QIPMs read out what the next step needs. The advantage depends "
           "on the condition numbers and the precision; it is an active research question.")
    s.heading("The idea in plain words")
    s.bullets([
        "The problem: minimise 1/2 x'Qx + c'x with x1 >= 0 and x2 >= 0. The barrier method adds -mu (ln x1 + ln "
        "x2), which keeps x inside, and makes mu smaller step by step; the path of minima leads to the answer.",
        "Each iteration: a Newton step d solves M d = r, with M = Q + mu diag(1/x^2) and r = -(Qx + c - mu/x). "
        "The table below does all iterations classically.",
        "For the first iteration, the system is also solved on the quantum computer by a variational quantum linear "
        "solver (VQLS): the state |x> that makes H = M (I - |b><b|) M zero is proportional to the solution, where "
        "|b> is r normalised. QVQE finds it; the length and sign come back classically."])
    s.heading("Inputs")
    s.table("A", s.row, ("Q", "", "c"), [])
    q0 = s.row + 1
    for i in range(2):
        for j in range(2):
            s.inp(f"{'AB'[j]}{q0 + i}", QP_Q[i][j], "0.00")
        s.inp(f"C{q0 + i}", QP_C[i], "0.00")
    s.row = q0 + 2
    s.para("Q must be symmetric (the two 0.5's equal) and positive definite.", NOTE)
    mu0 = s.field("Start mu", QP_MU0, "the barrier weight; divided by 4 each iteration", "0.00")
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    path = qp_path()
    s.heading("The iterations (classical)")
    t0 = s.row
    for k, h in enumerate(("Iteration", "mu", "x1", "x2", "d1", "d2", "Step a", "Objective")):
        s.put(f"{'ABCDEFGH'[k]}{t0}", h, BOLD)
    for k, h in enumerate(("M11", "M12", "M22", "r1", "r2", "det")):
        s.put(f"{get_column_letter(16 + k)}{t0}", h, BOLD)
    Qa, Qb, Qd = f"$A${q0}", f"$B${q0}", f"$B${q0 + 1}"
    ca, cb = f"$C${q0}", f"$C${q0 + 1}"
    for k in range(QP_ITER + 1):
        rr = t0 + 1 + k
        it = path[k]
        s.put(f"A{rr}", k, fmt="0")
        if k == 0:
            s.put(f"B{rr}", F(A(mu0), it["mu"]), fmt="0.0000")
            s.put(f"C{rr}", F(str(QP_X0[0]), QP_X0[0]), fmt="0.0000")
            s.put(f"D{rr}", F(str(QP_X0[1]), QP_X0[1]), fmt="0.0000")
        else:
            s.put(f"B{rr}", F(f"B{rr - 1}/4", it["mu"]), fmt="0.0000")
            s.put(f"C{rr}", F(f"C{rr - 1}+G{rr - 1}*E{rr - 1}", it["x"][0]), fmt="0.0000")
            s.put(f"D{rr}", F(f"D{rr - 1}+G{rr - 1}*F{rr - 1}", it["x"][1]), fmt="0.0000")
        x1, x2 = it["x"]
        s.put(f"H{rr}", F(f"0.5*({Qa}*C{rr}^2+2*{Qb}*C{rr}*D{rr}+{Qd}*D{rr}^2)+{ca}*C{rr}+{cb}*D{rr}",
                          0.5 * (QP_Q[0][0] * x1 ** 2 + 2 * QP_Q[0][1] * x1 * x2 + QP_Q[1][1] * x2 ** 2) +
                          QP_C[0] * x1 + QP_C[1] * x2), fmt="0.0000")
        if k == QP_ITER:
            break
        M, r = it["M"], it["r"]
        s.put(f"P{rr}", F(f"{Qa}+B{rr}/C{rr}^2", M[0][0]), NOTE, fmt="0.000")
        s.put(f"Q{rr}", F(f"{Qb}", M[0][1]), NOTE, fmt="0.000")
        s.put(f"R{rr}", F(f"{Qd}+B{rr}/D{rr}^2", M[1][1]), NOTE, fmt="0.000")
        s.put(f"S{rr}", F(f"-({Qa}*C{rr}+{Qb}*D{rr}+{ca}-B{rr}/C{rr})", r[0]), NOTE, fmt="0.000")
        s.put(f"T{rr}", F(f"-({Qb}*C{rr}+{Qd}*D{rr}+{cb}-B{rr}/D{rr})", r[1]), NOTE, fmt="0.000")
        s.put(f"U{rr}", F(f"P{rr}*R{rr}-Q{rr}^2", M[0][0] * M[1][1] - M[0][1] ** 2), NOTE, fmt="0.000")
        s.put(f"E{rr}", F(f"(R{rr}*S{rr}-Q{rr}*T{rr})/U{rr}", it["d"][0]), fmt="0.0000")
        s.put(f"F{rr}", F(f"(P{rr}*T{rr}-Q{rr}*S{rr})/U{rr}", it["d"][1]), fmt="0.0000")
        s.put(f"G{rr}", F(f"MIN(1,IF(E{rr}<0,-0.9*C{rr}/E{rr},10),IF(F{rr}<0,-0.9*D{rr}/F{rr},10))", it["alpha"]),
              fmt="0.000")
    s.row = t0 + QP_ITER + 2
    s.para("Columns P-U at the right hold M and r of each iteration. Step a keeps x inside (at most 90% of the way "
           "to the boundary).", NOTE)
    # the quantum Newton step, iteration 0
    s.heading("Iteration 0's Newton step on the quantum computer (VQLS)")
    M, r = path[0]["M"], path[0]["r"]
    hI, hX, hZ = vqls_hamiltonian(M, r)
    nr = math.hypot(*r)
    top = 4
    s.put(f"J{top - 1}", "VQLS for iteration 0: H = M (I - |b><b|) M, b = r / |r|", BOLD)
    rr = t0 + 1
    s.put(f"J{top}", "|r|", NOTE)
    s.put(f"K{top}", F(f"SQRT(S{rr}^2+T{rr}^2)", nr), fmt="0.0000")
    s.put(f"J{top + 1}", "b1, b2", NOTE)
    s.put(f"K{top + 1}", F(f"S{rr}/K{top}", r[0] / nr), fmt="0.0000")
    s.put(f"L{top + 1}", F(f"T{rr}/K{top}", r[1] / nr), fmt="0.0000")
    b1, b2 = f"$K${top + 1}", f"$L${top + 1}"
    # H entries: H = M P M with P = I - b b'
    P11, P12, P22 = f"(1-{b1}^2)", f"(-{b1}*{b2})", f"(1-{b2}^2)"
    m11, m12, m22 = f"P{rr}", f"Q{rr}", f"R{rr}"
    MP11, MP12 = f"({m11}*{P11}+{m12}*{P12})", f"({m11}*{P12}+{m12}*{P22})"
    MP21, MP22 = f"({m12}*{P11}+{m22}*{P12})", f"({m12}*{P12}+{m22}*{P22})"
    H11 = f"({MP11}*{m11}+{MP12}*{m12})"
    H12 = f"({MP11}*{m12}+{MP12}*{m22})"
    H22 = f"({MP21}*{m12}+{MP22}*{m22})"
    s.put(f"J{top + 3}", "The Hamiltonian", BOLD)
    for i, (ps, fx, v) in enumerate((("I", f"({H11}+{H22})/2", hI), ("X", H12, hX), ("Z", f"({H11}-{H22})/2", hZ))):
        s.put(f"J{top + 4 + i}", ps, MONO_)
        s.put(f"K{top + 4 + i}", F(fx, v), fmt="0.000000")
    ham = f"$J${top + 4}:$K${top + 6}"
    s.put(f"J{top + 8}", "The ansatz: a real state of one qubit", BOLD)
    s.put(f"J{top + 9}", "ry 0 p0", MONO_)
    s.put(f"L{top + 10}", 1, fmt="0")
    s.put(f"J{top + 10}", "start p0 =", NOTE)
    s.put(f"J{top + 12}", "QVQE: energy (0 at the solution), p0", BOLD)
    # exact angle of the solution direction
    det = M[0][0] * M[1][1] - M[0][1] ** 2
    d0 = path[0]["d"]

    def check(res):
        e, p = res[0]
        psi = (math.cos(p / 2), math.sin(p / 2))
        cross = psi[0] * d0[1] - psi[1] * d0[0]
        assert abs(e) < 1e-8 and abs(cross) < 1e-6 * math.hypot(*d0), (res, d0)
        return f"Interior point: VQLS energy {e:.1e}; its state points along the Newton step ({d0[0]:.4f}, {d0[1]:.4f})"
    s.call(f"J{top + 13}:K{top + 13}", "QVQE", [R(ham), R(f"$J${top + 9}"), R(f"$L${top + 10}"), R(A(b))], check,
           fmt="0.000000")
    vq = lambda: book.result("Interior point", f"J{top + 13}")[0]
    q = s.row
    s.field("psi = (cos(p0/2), sin(p0/2))", F(f"COS($K${top + 13}/2)", lambda res: math.cos(vq()[1] / 2)), "",
            "0.0000", inputs=False)
    s.put(f"C{q}", F(f"SIN($K${top + 13}/2)", lambda res: math.sin(vq()[1] / 2)), fmt="0.0000")
    psi1, psi2 = f"$B${q}", f"$C${q}"
    sc = s.field("Scale |r| / (b' M psi)", F(f"$K${top}/({b1}*({m11}*{psi1}+{m12}*{psi2})+{b2}*({m12}*{psi1}+{m22}*{psi2}))",
                                            lambda res: nr / ((r[0] / nr) * (M[0][0] * math.cos(vq()[1] / 2) +
                                                                             M[0][1] * math.sin(vq()[1] / 2)) +
                                                              (r[1] / nr) * (M[0][1] * math.cos(vq()[1] / 2) +
                                                                             M[1][1] * math.sin(vq()[1] / 2)))),
                 "", "0.0000", inputs=False)
    d1 = s.field("Newton step from the quantum solver: d1", F(f"{A(sc)}*{psi1}", lambda res: d0[0]), "", "0.0000",
                 inputs=False)
    d2 = s.field("d2", F(f"{A(sc)}*{psi2}", lambda res: d0[1]), "", "0.0000", inputs=False)
    s.field("Classical d1, d2 (iteration 0 above)", F(f"E{rr}", d0[0]), "", "0.0000", inputs=False)
    s.put(f"C{s.row - 1}", F(f"F{rr}", d0[1]), fmt="0.0000")
    s.tries([
        ("Change c2 from 1 to -1.", "The answer moves inside (both x > 0); the barrier path then ends at the plain "
         "minimum of the quadratic."),
        ("Change the start mu to 10.", "The first iterations stay far from the boundary; it takes more of them to "
         "reach the answer."),
        ("Compare the two Newton steps.", "The quantum solver's state gives the direction; the length and the sign "
         "come from one classical number (the scale). That read-out cost is where QIPM proposals differ.")])
    s.heading("What to notice")
    s.bullets([
        "The answer of this problem is x = (1, 0): x2 is pushed to its bound. The barrier keeps x2 > 0 and lets it "
        "shrink as mu does.",
        "A quantum linear solver gives |x> = x / |x| as a state. Getting the numbers out needs many measurements "
        "(tomography), which costs precision: the main obstacle for practical QIPMs.",
        "With one qubit the system is 2 x 2; n qubits hold 2^n x 2^n systems, which is where a quantum speed-up "
        "could appear."])
    s.page()
    return s


# ==================================================================== a quantum SDP solver
SDP_C = ((1.0, 0.8), (0.8, -0.5))
SDP_A = ((1.0, 0.0), (0.0, 0.0))
SDP_B = 0.3
SDP_L = [0.15 * k for k in range(21)]


def lmax(m):
    a, b, d = m[0][0], m[0][1], m[1][1]
    return (a + d) / 2 + math.sqrt(((a - d) / 2) ** 2 + b * b)


def sdp(book):
    s = Sheet(book, "SDP", "A quantum SDP solver: semidefinite programs through eigenvectors",
              "Solves a semidefinite program, an optimization over matrices, with a quantum computer finding the "
              "top eigenvectors (or Gibbs states) that the classical solver needs at each step.")
    s.heading("What it is for")
    s.para("Semidefinite programs (SDPs) optimise over positive semidefinite matrices: relaxations of Max-Cut, "
           "control, quantum information, portfolio risk. Quantum SDP solvers (Brandao-Svore and successors) speed "
           "up the matrix multiplicative weights method: its costly step is preparing Gibbs states exp(-beta H) / "
           "Z of matrices H, which a quantum computer can do. In the limit of large beta the Gibbs state is the top "
           "eigenvector, which this sheet computes with VQE.")
    s.heading("The idea in plain words")
    s.bullets([
        "The problem (2 x 2): maximise Tr(C rho) over density matrices rho (rho >= 0, Tr rho = 1) with the "
        "constraint Tr(A rho) <= a. Here A = |0><0|: at most a of the weight on |0>.",
        "Its dual: minimise g(lambda) = lambda a + (the largest eigenvalue of C - lambda A) over lambda >= 0.",
        "For each lambda in the table QVQE finds the lowest energy of -(C - lambda A), which is minus the largest "
        "eigenvalue: that is the quantum part.",
        "The smallest g(lambda) is the SDP's value; the state found there is the optimal rho."])
    s.heading("Inputs")
    s.table("A", s.row, ("C", "", "A", ""), [])
    m0 = s.row + 1
    for i in range(2):
        for j in range(2):
            s.inp(f"{'AB'[j]}{m0 + i}", SDP_C[i][j], "0.00")
            s.inp(f"{'CD'[j]}{m0 + i}", SDP_A[i][j], "0.00")
    s.row = m0 + 2
    s.para("C and A must be symmetric.", NOTE)
    a = s.field("Bound a: Tr(A rho) <= a", SDP_B, "", "0.00")
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    s.heading("The dual function, lambda by lambda")
    t0 = s.row
    for k, h in enumerate(("lambda", "Energy (QVQE)", "p0", "lambda_max", "g(lambda)", "Exact lambda_max")):
        s.put(f"{'ABCDEF'[k]}{t0}", h, BOLD)
    top = 4
    s.put(f"J{top - 1}", "The Hamiltonian -(C - lambda A) for each lambda: rows I, X, Z", BOLD)
    s.put(f"J{top}", "ry 0 p0", MONO_)
    s.put(f"K{top}", "the ansatz", NOTE)
    s.put(f"L{top}", 1, fmt="0")
    s.put(f"M{top}", "start", NOTE)
    C11, C12, C22 = f"$A${m0}", f"$B${m0}", f"$B${m0 + 1}"
    A11, A12, A22 = f"$C${m0}", f"$D${m0}", f"$D${m0 + 1}"
    g_vals = []
    for k, lam in enumerate(SDP_L):
        rr = t0 + 1 + k
        s.inp(f"A{rr}", lam, "0.00")
        m = [[SDP_C[i][j] - lam * SDP_A[i][j] for j in range(2)] for i in range(2)]
        hr = top + 2 + 3 * k
        L = f"$A${rr}"
        for i, (ps, fx, v) in enumerate((("I", f"-(({C11}-{L}*{A11})+({C22}-{L}*{A22}))/2", -(m[0][0] + m[1][1]) / 2),
                                         ("X", f"-({C12}-{L}*{A12})", -m[0][1]),
                                         ("Z", f"-(({C11}-{L}*{A11})-({C22}-{L}*{A22}))/2", -(m[0][0] - m[1][1]) / 2))):
            s.put(f"J{hr + i}", ps, MONO_)
            s.put(f"K{hr + i}", F(fx, v), fmt="0.0000")
        lm = lmax(m)
        g_vals.append(lam * SDP_B + lm)

        def check(res, lm=lm, lam=lam):
            assert abs(res[0][0] + lm) < 1e-7, (res, lm)
            return f"SDP: lambda = {lam:.2f}: largest eigenvalue {-res[0][0]:.6f}" if lam in (0.0, 1.5) else None
        s.call(f"B{rr}:C{rr}", "QVQE", [R(f"$J${hr}:$K${hr + 2}"), R(f"$J${top}"), R(f"$L${top}"), R(A(b))], check,
               fmt="0.0000")
        s.put(f"D{rr}", F(f"-B{rr}", (lambda lm: lambda res: lm)(lm)), fmt="0.0000")
        s.put(f"E{rr}", F(f"A{rr}*{A(a)}+D{rr}", (lambda g: lambda res: g)(lam * SDP_B + lm)), fmt="0.0000")
        s.put(f"F{rr}", F(f"(({C11}-A{rr}*{A11})+({C22}-A{rr}*{A22}))/2+SQRT(((({C11}-A{rr}*{A11})-({C22}-A{rr}*{A22}))/2)^2"
                          f"+({C12}-A{rr}*{A12})^2)", lm), fmt="0.0000")
    t1 = t0 + len(SDP_L)
    s.row = t1 + 1
    best = min(range(len(SDP_L)), key=lambda k: g_vals[k])
    gv = s.field("The SDP's value (smallest g)", F(f"MIN(E{t0 + 1}:E{t1})", lambda res: g_vals[best]),
                 "an upper bound on Tr(C rho); exact at the best lambda", "0.0000", inputs=False)
    li = s.field("At lambda", F(f"INDEX(A{t0 + 1}:A{t1},MATCH({A(gv)},E{t0 + 1}:E{t1},0))", lambda res: SDP_L[best]), "",
                 "0.00", inputs=False)
    pz = s.field("Weight on |0> of that state", F(f"COS(INDEX(C{t0 + 1}:C{t1},MATCH({A(gv)},E{t0 + 1}:E{t1},0))/2)^2",
                                                   lambda res: math.cos(book.result("SDP", f"B{t0 + 1 + best}")[0][1] / 2) ** 2),
                 "close to a: the constraint is active", "0.000", inputs=False)
    s.ws.add_chart(line_chart(s, (1, t0 + 1, t1), (5, t0 + 1, t1), "g(lambda): the dual function", "lambda", "g"),
                   f"A{s.row + 1}")
    s.row += 16
    s.tries([
        ("Set a to 1.", "The constraint never binds: the best lambda is 0 and the value is the largest eigenvalue of "
         "C itself."),
        ("Set a to 0.05.", "Almost no weight allowed on |0>: a larger lambda is needed and the value drops."),
        ("Compare the Energy and Exact columns.", "QVQE's energies are minus the exact largest eigenvalues: VQE has "
         "found the top eigenvectors.")])
    s.heading("What to notice")
    s.bullets([
        "The table scans lambda; a real solver updates it by multiplicative weights or bisection, needing far fewer "
        "eigenvector computations.",
        "Quantum SDP solvers are expected to help for very large matrices with few constraints; the read-out of the "
        "solution and the precision remain the bottlenecks, as for interior point methods.",
        "At the best lambda the optimal state may be a mixture of eigenvectors when the top eigenvalue is "
        "degenerate; here it is a single state."])
    s.page()
    return s


# ==================================================================== applications: knapsack
KN_ITEMS = (("Laptop", 7, 4), ("Camera", 5, 3), ("Book", 2, 1), ("Jacket", 4, 3), ("Snacks", 3, 2))
KN_CAP, KN_SLACK = 7, 3                          # slack bits for 0-7
KN_LAYERS = 3


def knapsack_rows(P):
    a = [w for _, _, w in KN_ITEMS] + [2 ** k for k in range(KN_SLACK)]
    v = [val for _, val, _ in KN_ITEMS] + [0] * KN_SLACK
    n = len(a)
    rows = [(i, i, P * (a[i] * a[i] - 2 * KN_CAP * a[i]) - v[i]) for i in range(n)]
    rows += [(i, j, 2 * P * a[i] * a[j]) for i in range(n) for j in range(i + 1, n)]
    return rows


def knapsack_best():
    best = (0, 0)
    for x in range(1 << len(KN_ITEMS)):
        w = sum(KN_ITEMS[i][2] for i in range(len(KN_ITEMS)) if x >> i & 1)
        v = sum(KN_ITEMS[i][1] for i in range(len(KN_ITEMS)) if x >> i & 1)
        if w <= KN_CAP and v > best[0]:
            best = (v, x)
    return best


def applications(book):
    s = Sheet(book, "Applications", "Applications: writing a problem as a cost of bits (QUBO)",
              "Portfolio optimization, Max-Cut, vehicle routing, scheduling, knapsack and resource allocation all "
              "become a QUBO: a cost of yes/no bits, with penalties for broken rules. Here: a knapsack, solved by "
              "QAOA.")
    s.heading("The common recipe")
    s.bullets([
        "One bit for each yes/no decision: take this item, put this vertex on side B, visit this stop at this time.",
        "The goal as a cost: minus the value taken, the length of the route, the risk minus the return.",
        "Each rule as a penalty that is 0 when the rule holds: P (sum - target)^2 for 'exactly' or 'equal to'. An "
        "inequality 'at most C' gets extra slack bits: sum + slack = C.",
        "The penalty P must outweigh what breaking a rule could gain."])
    s.table("A", s.row, ("Application", "Bits", "Cost and penalties", "Where to try it"), [])
    a0 = s.row + 1
    apps = (("Portfolio optimization", "an asset held", "risk - return + P (assets - k)^2",
             "QNative-usecases.xlsx: Portfolio"),
            ("Max-Cut", "a vertex's side", "- the weight of the cut edges", "this workbook: QAOA, VQE"),
            ("Vehicle routing", "stop s is visit p", "route length + P (each stop once, each visit once)",
             "QNative-usecases.xlsx: Route"),
            ("Scheduling", "job j on day d", "clashes + P (each job once)", "QNative-usecases.xlsx: Timetable"),
            ("Knapsack", "an item taken", "- value + P (weight + slack - capacity)^2", "this sheet"),
            ("Resource allocation", "a unit runs / a site opens", "cost + P (capacity - demand)^2",
             "QNative-usecases.xlsx: Power, Depots, Loading"))
    for i, row in enumerate(apps):
        for c, v in zip("ABCF", row):
            s.put(f"{c}{a0 + i}", v)
    s.row = a0 + len(apps) + 1
    s.heading("The knapsack: what to pack")
    s.para("Five items with a value and a weight; the bag holds at most 7 kg. Which items give the most value? Bits "
           "0-4 are the items, bits 5-7 a slack (0 to 7 kg of room left).")
    k0 = s.row
    s.table("A", k0, ("Bit", "Item", "Value", "Weight, kg"), [])
    for i, (name, v, w) in enumerate(KN_ITEMS):
        s.put(f"A{k0 + 1 + i}", i, fmt="0")
        s.inp(f"B{k0 + 1 + i}", name)
        s.inp(f"C{k0 + 1 + i}", v, "0")
        s.inp(f"D{k0 + 1 + i}", w, "0")
    for k in range(KN_SLACK):
        rr = k0 + 1 + len(KN_ITEMS) + k
        s.put(f"A{rr}", len(KN_ITEMS) + k, fmt="0")
        s.put(f"B{rr}", f"slack {2 ** k} kg", NOTE)
        s.put(f"C{rr}", 0, NOTE, fmt="0")
        s.put(f"D{rr}", 2 ** k, NOTE, fmt="0")
    nb = len(KN_ITEMS) + KN_SLACK
    s.row = k0 + nb + 1
    cap = s.field("Capacity, kg", KN_CAP, "", "0")
    P = 1 + max(v for _, v, _ in KN_ITEMS)
    pen = s.field("Penalty P", F(f"1+MAX(C{k0 + 1}:C{k0 + len(KN_ITEMS)})", P), "a kilogram too many costs more than "
                  "any item is worth", "0.0")
    layers = s.field("QAOA layers", KN_LAYERS, "", "0", choices=range(1, 9))
    b, sh = s.settings()
    top = 4
    s.put(f"J{top - 1}", "The cost: -value + P (weight + slack - capacity)^2, as rows", BOLD)
    for k, h in enumerate(("Bit i", "Bit j", "Cost w")):
        s.put(f"{'JKL'[k]}{top}", h, BOLD)
    rows = knapsack_rows(P)
    r = top + 1
    for i, j, w in rows:
        ai, aj = f"$D${k0 + 1 + i}", f"$D${k0 + 1 + j}"
        s.put(f"J{r}", i, fmt="0")
        s.put(f"K{r}", j, fmt="0")
        if i == j:
            s.put(f"L{r}", F(f"{A(pen)}*({ai}^2-2*{A(cap)}*{ai})-$C${k0 + 1 + i}", w), fmt="0.0")
        else:
            s.put(f"L{r}", F(f"2*{A(pen)}*{ai}*{aj}", w), fmt="0.0")
        r += 1
    cost = f"$J${top + 1}:$L${r - 1}"
    s.heading("Result of QAOA")
    r0 = s.row
    for k, h in enumerate(("Bits (slack first)", "Cost", "Share", "Mean cost")):
        s.put(f"{'ABCD'[k]}{r0}", h, BOLD)
    bestv, bestx = knapsack_best()

    def check(res):
        bits_ = res[0][0]
        x = int(bits_, 2) & 31
        v = sum(KN_ITEMS[i][1] for i in range(5) if x >> i & 1)
        w = sum(KN_ITEMS[i][2] for i in range(5) if x >> i & 1)
        assert v == bestv and w <= KN_CAP, (res, bestv)
        return f"Knapsack: QAOA packs value {v} at {w} kg ({bits_}), the best possible"
    s.call(f"A{r0 + 1}:D{r0 + 1}", "QAOA", [R(cost), R(A(layers)), R(A(sh)), R(A(b))], check)
    s.ws[f"C{r0 + 1}"].number_format = "0%"
    s.row = r0 + 2
    res = lambda: book.result("Applications", f"A{r0 + 1}")[0][0]
    taken = "&".join(f'IF(MID($A${r0 + 1},{nb - i},1)="1",$B${k0 + 1 + i}&" ","")' for i in range(len(KN_ITEMS)))
    s.field("Items packed", F(taken, lambda r_: "".join(KN_ITEMS[i][0] + " " for i in range(5) if int(res(), 2) >> i & 1)),
            inputs=False)
    tv = "+".join(f'IF(MID($A${r0 + 1},{nb - i},1)="1",$C${k0 + 1 + i},0)' for i in range(len(KN_ITEMS)))
    tw = "+".join(f'IF(MID($A${r0 + 1},{nb - i},1)="1",$D${k0 + 1 + i},0)' for i in range(len(KN_ITEMS)))
    vcell = s.field("Value", F(tv, lambda r_: sum(KN_ITEMS[i][1] for i in range(5) if int(res(), 2) >> i & 1)), "", "0",
                    inputs=False)
    s.field("Weight, kg", F(tw, lambda r_: sum(KN_ITEMS[i][2] for i in range(5) if int(res(), 2) >> i & 1)), "", "0",
            inputs=False)
    # every packing
    s.heading("Every packing, by ordinary formulas")
    e0 = s.row
    s.table("A", e0, ("Items (bit 0 last)", "Value", "Weight", "Fits?"), [])
    for x in range(32):
        rr = e0 + 1 + x
        s.put(f"A{rr}", bits(x, 5), MONO_)
        s.put(f"B{rr}", F("+".join(f'IF(MID(A{rr},{5 - i},1)="1",$C${k0 + 1 + i},0)' for i in range(5)),
                          sum(KN_ITEMS[i][1] for i in range(5) if x >> i & 1)), fmt="0")
        wt = sum(KN_ITEMS[i][2] for i in range(5) if x >> i & 1)
        s.put(f"C{rr}", F("+".join(f'IF(MID(A{rr},{5 - i},1)="1",$D${k0 + 1 + i},0)' for i in range(5)), wt), fmt="0")
        s.put(f"D{rr}", F(f'IF(C{rr}<={A(cap)},"yes","")', "yes" if wt <= KN_CAP else ""))
    s.row = e0 + 33
    bv = s.field("Best value that fits", F(f'SUMPRODUCT(MAX((D{e0 + 1}:D{e0 + 32}="yes")*B{e0 + 1}:B{e0 + 32}))', bestv),
                 "", "0", inputs=False)
    s.field("QAOA found it", F(f'IF({A(vcell)}={A(bv)},"yes","no")', lambda r_: "yes"), inputs=False)
    s.tries([
        ("Change the capacity to 5 or 10.", "The slack bits cover 0-7 kg of room; for capacities above 7 add a slack "
         "bit (a row of weight 8) or the bag can never be 'full'."),
        ("Halve the penalty (type 4 over it).", "Too small a penalty: QAOA may pack too much, because the value "
         "gained outweighs the penalty for a kilogram over."),
        ("Set the layers to 1.", "The best packing is found less often; a heuristic needs depth for harder "
         "landscapes.")])
    s.heading("What to notice")
    s.bullets([
        "Inequalities cost qubits: 3 slack bits here for 5 items. Some formulations use unbalanced penalties to avoid "
        "them.",
        "The penalty's size matters: too small and rules break, too large and the landscape is steep and hard for "
        "QAOA. Tuning it is part of the craft."])
    s.page()
    return s


# ==================================================================== the workbook
INTRO = (
    "Quantum algorithms for optimization: QAOA and VQE, which run on today's machines; annealing and the adiabatic "
    "algorithm, which underlie quantum annealers; minimum finding, a provable quadratic speed-up; and the quantum "
    "versions of interior point methods and SDP solvers, where a quantum subroutine replaces one costly step.",
    "Most problems are small enough that the answer is also found by ordinary formulas on the sheet, so you can see "
    "when the quantum method succeeds and how often.")
LESSONS = (
    ("QAOA", "Max-Cut by the quantum approximate optimization algorithm; the landscape of one layer", "5", "-"),
    ("VQE", "The same problem as a Hamiltonian's lowest energy, by a generic circuit", "5", "QAOA"),
    ("VQA", "The variational loop by hand: gradient descent with the parameter-shift rule", "2", "-"),
    ("Annealing", "Digitized quantum annealing of a 4-spin Ising model", "4", "-"),
    ("Adiabatic", "How slow is slow enough: success against time, and the gap", "1", "Annealing"),
    ("Minimum finding", "The smallest of 16 values by repeated Grover searches", "6", "Grover (Fundamental)"),
    ("Interior point", "A barrier method whose Newton step is solved by a quantum linear solver", "1", "VQE"),
    ("SDP", "A semidefinite program through its dual and VQE eigenvectors", "1", "VQE"),
    ("Applications", "Writing problems as QUBOs; a knapsack solved by QAOA", "8", "QAOA"))
PATH = (
    "Variational: VQA (the loop), then QAOA and VQE, then Applications.",
    "Physics-inspired: Annealing, then Adiabatic.",
    "Search-based: Minimum finding (after Grover in the Fundamental workbook).",
    "Continuous optimization: Interior point and SDP, which use VQE as a subroutine.")


def build(book):
    for f in (qaoa, vqe, vqa, annealing, adiabatic, minimum_finding, interior_point, sdp, applications):
        f(book)
    start_sheet(book, INTRO, LESSONS, PATH)
    glossary_sheet(book, (
        ("QUBO", "Quadratic unconstrained binary optimization: a cost that is a sum of w x_i and w x_i x_j over "
                 "bits. The input of QAOA and of annealers."),
        ("Ising model", "The same cost written with spins s = 1 - 2x = +1 or -1: sum J s_i s_j + sum h s_i."),
        ("Hamiltonian", "A matrix whose eigenvalues are energies, written as a sum of Pauli strings with "
                        "coefficients. A cost of bits is a Hamiltonian of Z's."),
        ("Ansatz", "A circuit with adjustable angles, used to prepare trial states in variational algorithms."),
        ("Penalty", "A term added to a cost that is zero when a rule holds and large when it is broken."),
        ("Gap", "The energy difference between the lowest state and the next. It sets the speed of adiabatic "
                "algorithms.")))
