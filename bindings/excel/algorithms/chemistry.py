# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Quantum simulation and chemistry: VQE for H2's dissociation curve, Trotter-Suzuki product formulas,
qubitization, quantum imaginary time evolution, thermal states (quantum Metropolis), ADAPT-VQE, the quantum
equation of motion for excited states, and a quantum Krylov method. H2's Hamiltonians come from molecules.json,
which make_molecules.py writes with PySCF."""
import json
import math
import os

from openpyxl.utils import column_index_from_string, get_column_letter

from .common import (A, BOLD, F, MONO, NOTE, R, Sheet, TEXT, energy, finish, glossary_sheet,
                     simulate, start_sheet)
from .fundamental import inverse_qft_rows
from .numerics import wide

TITLE = "Quantum simulation and chemistry"
FILE = "QNative-simulation-and-chemistry.xlsx"

MOL = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "molecules.json")))["data"]
EQ = [m for m in MOL if m["length"] == 0.735][0]


def ham(m):
    return [("IIII", m["const"])] + [tuple(t) for t in m["terms"]]


def ansatz(m, ops=None):
    ops = range(len(m["excitations"])) if ops is None else ops
    rows = [("x 0; x 2",)]
    for k, e in enumerate(ops):
        rows += [("rot", p, f"p{k}", sc) for p, sc in m["excitations"][e]]
    return rows


def put_rows(s, col, top, rows, fmts=None):
    """rows of cells from column col at row top: gives the range"""
    c0 = column_index_from_string(col)
    w = max(len(r) for r in rows)
    for i, row in enumerate(rows):
        for k, v in enumerate(row):
            if v is None:
                continue
            s.put(f"{get_column_letter(c0 + k)}{top + i}", v, MONO if k == 0 else TEXT,
                  fmt=(fmts[k] if fmts else None))
    return f"${col}${top}:${get_column_letter(c0 + w - 1)}${top + len(rows) - 1}"


def curve(s, anchor, xcol, r0, r1, series, title, x, y, fmt="0.00", width=17, height=7.5):
    """A line chart of columns (col, name) against the categories in xcol, rows r0..r1, with a legend"""
    from openpyxl.chart import LineChart, Reference, Series
    from openpyxl.chart.legend import Legend
    from openpyxl.chart.series import SeriesLabel
    ch = LineChart()
    for col, name in series:
        ser = Series(Reference(s.ws, min_col=col, min_row=r0, max_row=r1), title=None)
        ser.tx = SeriesLabel(v=name)
        ser.smooth = False
        ch.series.append(ser)
    ch.set_categories(Reference(s.ws, min_col=xcol, min_row=r0, max_row=r1))
    finish(ch, title, x, y, width, height)
    ch.x_axis.tickLblPos = "low"
    ch.y_axis.number_format = fmt
    if len(series) > 1:
        ch.legend = Legend()
        ch.legend.position = "b"
        ch.legend.overlay = False
    else:
        ch.legend = None
    s.ws.add_chart(ch, anchor)
    return ch


def array(s, ref, text, value, fmt=None, font=TEXT):
    """An ordinary array formula (Ctrl+Shift+Enter) over ref; value: a function of the add-in's results that
    gives its rows (or a number for one cell), for the test"""
    from openpyxl.worksheet.formula import ArrayFormula
    from openpyxl.utils import range_boundaries
    c0, r0, c1, r1 = range_boundaries(ref if ":" in ref else f"{ref}:{ref}")
    s.ws[f"{get_column_letter(c0)}{r0}"] = ArrayFormula(ref if ":" in ref else f"{ref}:{ref}", text)
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            cell = f"{get_column_letter(c)}{r}"
            if (s.name, cell) in s.book.values:
                raise ValueError(f"{s.name}!{cell} is written twice")
            s.book.formulas[s.name, cell] = text

            def v(res, i=r - r0, j=c - c0):
                got = value(res) if callable(value) else value
                return got[i][j] if isinstance(got, (list, tuple)) else got
            s.book.values[s.name, cell] = v
            s.ws[cell].font = font
            if fmt:
                s.ws[cell].number_format = fmt


def to_pauli(Mx, n):
    """the Pauli expansion of the Hermitian part of a 2^n matrix: [(string, real coefficient)]"""
    import itertools
    import numpy as np
    P1 = {"I": np.eye(2), "X": np.array([[0, 1], [1, 0]]), "Y": np.array([[0, -1j], [1j, 0]]),
          "Z": np.diag([1.0, -1.0])}
    Hm = (Mx + Mx.conj().T) / 2
    out = []
    for t in itertools.product("IXYZ", repeat=n):
        m = np.array([[1.0]])
        for ch in t:
            m = np.kron(m, P1[ch])
        c = np.trace(m @ Hm).real / (1 << n)
        if abs(c) > 1e-12:
            out.append(("".join(t), round(float(c), 12)))    # rounded: the same file on every platform
    return out


def pauli_matrix(rows, n):
    import numpy as np
    P1 = {"I": np.eye(2), "X": np.array([[0, 1], [1, 0]]), "Y": np.array([[0, -1j], [1j, 0]]),
          "Z": np.diag([1.0, -1.0])}
    out = np.zeros((1 << n, 1 << n), complex)
    for p, c in rows:
        m = np.array([[1.0]])
        for ch in p:
            m = np.kron(m, P1[ch])
        out += c * m
    return out


# ---------------------------------------------------------------- Pauli algebra
_MUL = {("I", "I"): (1, "I"), ("I", "X"): (1, "X"), ("I", "Y"): (1, "Y"), ("I", "Z"): (1, "Z"),
        ("X", "I"): (1, "X"), ("X", "X"): (1, "I"), ("X", "Y"): (1j, "Z"), ("X", "Z"): (-1j, "Y"),
        ("Y", "I"): (1, "Y"), ("Y", "X"): (-1j, "Z"), ("Y", "Y"): (1, "I"), ("Y", "Z"): (1j, "X"),
        ("Z", "I"): (1, "Z"), ("Z", "X"): (1j, "Y"), ("Z", "Y"): (-1j, "X"), ("Z", "Z"): (1, "I")}



def expval(op, psi):
    from .common import pauli_apply
    e = 0
    for p, c in op.items():
        pp = pauli_apply(psi, p)
        e += c * sum(a.conjugate() * b for a, b in zip(psi, pp))
    return e


# ==================================================================== VQE: H2's dissociation curve
def vqe_h2(book):
    s = Sheet(book, "VQE", "VQE: the energy of the hydrogen molecule",
              "Finds the ground-state energy of H2 at several bond lengths with the variational quantum eigensolver "
              "and a chemistry-inspired circuit (UCCSD), and draws the molecule's energy curve.")
    wide(s, [get_column_letter(c) for c in range(16, 40)], 8)
    s.heading("What it is for")
    s.para("The energy of a molecule as a function of its geometry decides its shape, its reactions and its spectra. "
           "For electrons the exact computation grows exponentially with the molecule's size, which is why chemistry "
           "is a leading candidate for quantum computers. VQE prepares a trial state of the electrons with a circuit "
           "and minimises its energy; here for H2 in the minimal basis (4 spin orbitals = 4 qubits).")
    s.heading("The idea in plain words")
    s.bullets([
        "The Hamiltonian of the electrons, for fixed nuclei, is written as 15 Pauli terms (Jordan-Wigner mapping). "
        "Its coefficients come from the molecular integrals, which PySCF computed when the workbook was written; "
        "each bond length has its own set, at the right.",
        "The circuit starts from the Hartree-Fock state |0101> (X on qubits 0 and 2: one electron of each spin in "
        "the lower orbital) and applies UCCSD: single and double excitations, each a product of Pauli rotations "
        "with one angle.",
        "QVQE finds the angles of the lowest energy for each bond length: 8 calls, one per row of the table.",
        "Compare with Hartree-Fock (no correlation) and with the exact energy (full diagonalization)."])
    s.heading("Results: the dissociation curve")
    t0 = s.row
    for k, h in enumerate(("Bond (Angstrom)", "VQE (Ha)", "t single a", "t single b", "t double", "Exact (Ha)",
                           "Hartree-Fock", "VQE - exact (mHa)")):
        s.put(f"{'ABCDEFGH'[k]}{t0}", h, BOLD)
    b = "B" + str(t0 + len(MOL) + 3)
    an_rng = put_rows(s, "K", 5, ansatz(EQ))
    s.put("J4", "The UCCSD ansatz (the same for all bond lengths): p0, p1 singles, p2 the double", NOTE)
    s.put("J3", "The circuit", BOLD)
    for i, m in enumerate(MOL):
        rr = t0 + 1 + i
        col = 16 + 3 * i
        c1 = get_column_letter(col)
        s.put(f"{c1}3", f"H at {m['length']} A", BOLD)
        hr = put_rows(s, c1, 4, ham(m), (None, "0.000000"))
        s.put(f"A{rr}", m["length"], fmt="0.000")

        def check(res, m=m):
            e = res[0][0]
            assert abs(e - m["e_ref"]) < 1e-6, (m["length"], e, m["e_ref"])
            return f"VQE: H2 at {m['length']} A: {e:.6f} Ha (exact {m['e_ref']:.6f})" if m["length"] in (0.735, 2.3) else None
        s.call(f"B{rr}:E{rr}", "QVQE", [R(hr), R(an_rng), None, R("$B$" + b[1:])], check, fmt="0.000000")
        s.put(f"F{rr}", m["e_ref"], fmt="0.000000")
        s.put(f"G{rr}", m["e_hf"], fmt="0.000000")
        s.put(f"H{rr}", F(f"(B{rr}-F{rr})*1000", lambda res, rr=rr, m=m: (book.result("VQE", f"B{rr}")[0][0] - m["e_ref"]) * 1000),
              fmt="0.000")
    s.row = t0 + len(MOL) + 1
    s.para("Exact and Hartree-Fock energies were computed with PySCF (the 'Exact' column is the full configuration "
           "interaction energy in this basis). The angles t are in radians.", NOTE)
    s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    emin = min(range(len(MOL)), key=lambda i: MOL[i]["e_ref"])
    s.field("Bond length of lowest energy", F(f"INDEX(A{t0 + 1}:A{t0 + len(MOL)},MATCH(MIN(B{t0 + 1}:B{t0 + len(MOL)}),"
                                               f"B{t0 + 1}:B{t0 + len(MOL)},0))", lambda res: MOL[emin]["length"]),
            "the equilibrium (experiment: 0.741 A)", "0.000", inputs=False)
    curve(s, f"A{s.row + 1}", 1, t0 + 1, t0 + len(MOL), [(2, "VQE"), (6, "Exact"), (7, "Hartree-Fock")],
          "H2: energy against bond length", "Bond length (A)", "Energy (Ha)")
    s.row += 16
    s.tries([
        ("Compare VQE with Hartree-Fock at 2.3 A.", "Hartree-Fock is 0.21 Ha too high when the atoms separate: it "
         "cannot describe two electrons on two atoms. VQE's double excitation fixes that: the 'correlation energy'."),
        ("Look at the angles.", "The singles stay 0 (H2's symmetry forbids them); the double grows from about -0.07 "
         "to -0.65 as the bond stretches."),
        ("Set Backend to simulator.", "Energies from shots: the curve gets noisy, and the error leaves 'chemical "
         "accuracy' (1.6 mHa). Precision is the hard part on real devices.")])
    s.heading("What to notice")
    s.bullets([
        "VQE matches the exact energy here: UCCSD is exact for two electrons. For larger molecules it is an "
        "approximation, and the circuits grow quickly.",
        "The Hamiltonian's coefficients are classical input. The quantum part is the electrons' state, whose "
        "classical description grows exponentially with the molecule."])
    s.page()
    return s


# ==================================================================== Trotter-Suzuki
TR_J, TR_H, TR_T, TR_N = 1.0, 0.8, 1.0, 8
TFIM = [("IZZ", 1.0), ("ZZI", 1.0), ("IIX", 0.8), ("IXI", 0.8), ("XII", 0.8)]


def trotter(book):
    s = Sheet(book, "Trotter-Suzuki", "Trotter-Suzuki: Hamiltonian simulation by small steps",
              "Approximates exp(-i H t) for H = A + B by alternating exp(-i A dt) and exp(-i B dt); the error falls "
              "with the number of steps: like 1/n for first order, 1/n^2 for second order.")
    wide(s, [get_column_letter(c) for c in range(16, 44)], 6)
    s.heading("What it is for")
    s.para("Simulating how a quantum system evolves is the task Feynman proposed quantum computers for. A circuit "
           "cannot apply exp(-i H t) for a sum of non-commuting terms directly, but it can apply each term's "
           "exponential. Product formulas (Trotter, Suzuki) alternate them in small steps. Here: three spins in a "
           "chain, H = J (Z0Z1 + Z1Z2) + h (X0 + X1 + X2), the transverse-field Ising model.")
    s.heading("The idea in plain words")
    s.bullets([
        "First order: n steps of exp(-i h dt X's) then exp(-i J dt ZZ's), dt = t / n. Error about t^2 / n.",
        "Second order (Strang/Suzuki): half a step of X, a full step of ZZ, half a step of X. Error about t^3 / n^2.",
        "One ansatz with 8 steps of three rotations each (X, ZZ, X); each row of parameters sets the angles: the "
        "steps beyond n get angle 0, which is the identity. So one QENERGY call computes every n and both orders.",
        "Start from |000> and measure Y0, the spin of qubit 0 along y, at time t. QEVOLVE gives its exact "
        "value to compare with."])
    s.heading("Inputs")
    J = s.field("J (coupling)", TR_J, "", "0.00")
    h = s.field("h (field)", TR_H, "", "0.00")
    T = s.field("Time t", TR_T, "", "0.00")
    b = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    top = 4
    s.put(f"J{top - 1}", "H, the observable Y0, and the product-formula ansatz", BOLD)
    hrows = [("IZZ", F(A(J), TR_J)), ("ZZI", F(A(J), TR_J)), ("IIX", F(A(h), TR_H)), ("IXI", F(A(h), TR_H)),
             ("XII", F(A(h), TR_H))]
    hr = put_rows(s, "K", top, hrows, (None, "0.00"))
    s.put(f"K{top + 6}", "IIY", MONO)
    s.put(f"J{top + 6}", "observable Y0", NOTE)
    an = []
    for k in range(TR_N):
        a_, b_, c_ = f"p{3 * k}", f"p{3 * k + 1}", f"p{3 * k + 2}"
        an += [("rot", "IIX", a_), ("rot", "IXI", a_), ("rot", "XII", a_), ("rot", "IZZ", b_), ("rot", "ZZI", b_),
               ("rot", "IIX", c_), ("rot", "IXI", c_), ("rot", "XII", c_)]
    s.put(f"J{top + 8}", f"Ansatz: {TR_N} steps of X (p 3k), ZZ (p 3k+1), X (p 3k+2)", NOTE)
    ar = put_rows(s, "K", top + 9, an)
    # exact by QEVOLVE
    s.heading("The exact value")
    ex_ref = s.row
    s.put(f"A{ex_ref}", "<Y0(t)> exact (QEVOLVE)", BOLD)
    Hm = [("IZZ", TR_J), ("ZZI", TR_J), ("IIX", TR_H), ("IXI", TR_H), ("XII", TR_H)]
    exact = exact_evolve(Hm, "IIY", TR_T, 3)

    def check_e(res):
        v = res if not isinstance(res, list) else res[0][0]
        assert abs(v - exact) < 1e-3, (v, exact)
        return f"Trotter: exact <Y0({TR_T})> = {v:.4f}"
    s.call(f"B{ex_ref}", "QEVOLVE", [R(hr), R(f"$K${top + 6}"), R(A(T)), None, 0.00001, R(A(b))], check_e, fmt="0.0000")
    s.row = ex_ref + 1
    # parameter rows: first order n = 1..8, second order n = 1..8
    s.heading("Error against the number of steps")
    t0 = s.row
    for k, hd in enumerate(("Steps n", "1st order", "error", "2nd order", "error")):
        s.put(f"{'ABCDE'[k]}{t0}", hd, BOLD)
    p0 = 5
    s.put(f"P{p0 - 2}", "Parameter rows: 8 x first order, then 8 x second order (3 angles per step)", BOLD)
    vals = []
    for order in (1, 2):
        for n in range(1, TR_N + 1):
            rr = p0 + (order - 1) * TR_N + (n - 1)
            dt = TR_T / n
            for k in range(TR_N):
                if k < n:
                    if order == 1:
                        trip = (F(f"{A(h)}*{A(T)}/{n}", TR_H * dt), F(f"{A(J)}*{A(T)}/{n}", TR_J * dt), 0)
                    else:
                        trip = (F(f"{A(h)}*{A(T)}/{n}/2", TR_H * dt / 2), F(f"{A(J)}*{A(T)}/{n}", TR_J * dt),
                                F(f"{A(h)}*{A(T)}/{n}/2", TR_H * dt / 2))
                else:
                    trip = (0, 0, 0)
                for j, v in enumerate(trip):
                    s.put(f"{get_column_letter(16 + 3 * k + j)}{rr}", v, NOTE, fmt="0.000")
            params = []
            for k in range(TR_N):
                if k < n:
                    params += [TR_H * dt, TR_J * dt, 0] if order == 1 else [TR_H * dt / 2, TR_J * dt, TR_H * dt / 2]
                else:
                    params += [0, 0, 0]
            vals.append(energy([("IIY", 1.0)], an, params, 3))
    last_c = get_column_letter(16 + 3 * TR_N - 1)
    outc = get_column_letter(16 + 3 * TR_N)
    s.put(f"{outc}{p0 - 1}", "<Y0>", BOLD)

    def check(res):
        got = [r_[0] for r_ in res]
        assert all(abs(g - v) < 1e-9 for g, v in zip(got, vals))
        e1, e2 = abs(got[TR_N - 1] - exact), abs(got[2 * TR_N - 1] - exact)
        assert e2 < e1, (e1, e2)
        return f"Trotter: with 8 steps the error is {e1:.4f} (1st order) and {e2:.5f} (2nd order)"
    s.call(f"{outc}{p0}:{outc}{p0 + 2 * TR_N - 1}", "QENERGY", [R(f"$K${top + 6}"), R(ar), R(f"$P${p0}:${last_c}${p0 + 2 * TR_N - 1}"),
                                                               None, R(A(b))], check, fmt="0.0000")
    for n in range(1, TR_N + 1):
        rr = t0 + n
        s.put(f"A{rr}", n, fmt="0")
        s.put(f"B{rr}", F(f"{outc}{p0 + n - 1}", vals[n - 1]), fmt="0.0000")
        s.put(f"C{rr}", F(f"ABS(B{rr}-$B${ex_ref})", abs(vals[n - 1] - exact)), fmt="0.00000")
        s.put(f"D{rr}", F(f"{outc}{p0 + TR_N + n - 1}", vals[TR_N + n - 1]), fmt="0.0000")
        s.put(f"E{rr}", F(f"ABS(D{rr}-$B${ex_ref})", abs(vals[TR_N + n - 1] - exact)), fmt="0.00000")
    s.row = t0 + TR_N + 1
    curve(s, f"A{s.row + 1}", 1, t0 + 1, t0 + TR_N, [(3, "1st order"), (5, "2nd order")],
          "Error against the number of steps", "Steps n", "Error", "0.000")
    s.row += 16
    s.tries([
        ("Compare the error columns at n = 4 and n = 8.", "First order roughly halves; second order roughly divides "
         "by four."),
        ("Set h to 0.", "All terms commute (only Z's): one step is already exact, for both orders."),
        ("Set J to 0.", "Now only the field is left; its three terms commute, and every n is exact again."),
        ("Look at n = 1.", "One big step is far off for both orders: product formulas need dt small compared with "
         "1 / (size of the terms).")])
    s.heading("What to notice")
    s.bullets([
        "A step costs one rotation per Pauli term: the circuit depth grows with the number of terms times n. "
        "Higher-order formulas, qDRIFT and qubitization (next sheet) trade these costs differently.",
        "QEVOLVE itself chooses among exact evolution, product formulas and qDRIFT to meet its accuracy."])
    s.page()
    return s


def exact_evolve(Hm, obs, t, n):
    """<obs(t)> from |0..0> by diagonalizing H (numpy)"""
    import numpy as np
    from .common import pauli_apply
    dim = 1 << n
    M = np.zeros((dim, dim), complex)
    for i in range(dim):
        e = [0j] * dim
        e[i] = 1
        for p, c in Hm:
            col = pauli_apply(e, p)
            for j in range(dim):
                M[j, i] += c * col[j]
    w, V = np.linalg.eigh(M)
    psi0 = np.zeros(dim, complex)
    psi0[0] = 1
    psi = V @ (np.exp(-1j * w * t) * (V.conj().T @ psi0))
    return float(np.real(expval({obs: 1}, list(psi))))


# ==================================================================== qubitization
QB_A, QB_B, QB_M, QB_SHOTS = 0.6, 0.8, 4, 2000


def qb_alpha(a=QB_A, b=QB_B):
    return 2 * math.asin(math.sqrt(b / (a + b)))



def qubitization(book):
    s = Sheet(book, "Qubitization", "Qubitization: energies from a quantum walk",
              "Writes H = a Z + b X as a combination of unitaries, builds the walk operator W from it, and reads "
              "H's energies from W's phases with phase estimation: E = lambda cos(2 pi phase).")
    s.heading("What it is for")
    s.para("Qubitization is the most efficient known way to simulate a Hamiltonian that is a sum of Pauli terms, "
           "H = sum of alpha_j P_j. Instead of small time steps (Trotter) it builds a 'walk' operator W whose "
           "eigenphases are arccos(E / lambda), lambda = sum of |alpha_j|: phase estimation of W gives the energies "
           "E with a cost that grows only like lambda / precision. It is the basis of today's resource estimates "
           "for chemistry on fault-tolerant quantum computers.")
    s.heading("The idea in plain words")
    s.bullets([
        "PREPARE: an ancilla qubit gets the state sqrt(a/lambda) |0> + sqrt(b/lambda) |1>, one amplitude per term.",
        "SELECT: apply the term the ancilla names: Z to the system when the ancilla is 0, X when it is 1.",
        "Together they 'block-encode' H / lambda: PREPARE^-1 SELECT PREPARE has H / lambda in its corner.",
        "W = (reflection about the prepared ancilla state) times SELECT. Each energy E gives W two eigenphases, "
        "+-arccos(E / lambda) / (2 pi), in turns.",
        "Phase estimation with 4 counting qubits applies W 1, 2, 4 and 8 times, controlled, and measures the phase "
        "y / 16. Each y gives an energy lambda cos(2 pi y / 16)."])
    s.heading("Inputs")
    a = s.field("a (coefficient of Z)", QB_A, "a and b at least 0 (a sign can go into the Pauli)", "0.00")
    b = s.field("b (coefficient of X)", QB_B, "", "0.00")
    shots = s.field("Shots", QB_SHOTS, "", "0")
    bk = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    lam = s.field("lambda = a + b", F(f"{A(a)}+{A(b)}", QB_A + QB_B), "", "0.000", inputs=False)
    al = s.field("PREPARE angle", F(f"2*ASIN(SQRT({A(b)}/{A(lam)}))", qb_alpha()), "ry angle of the ancilla", "0.0000",
                 inputs=False)
    r_ex = math.hypot(QB_A, QB_B)
    ex = s.field("Exact energies", F(f"SQRT({A(a)}^2+{A(b)}^2)", r_ex), "+ and -: H's two eigenvalues", "0.0000",
                 inputs=False)
    alpha, nalpha = F(A(al), qb_alpha()), F(f"-{A(al)}", -qb_alpha())
    m, anc, sy = QB_M, QB_M, QB_M + 1
    blocks = [("PREPARE the ancilla", [("ry", anc, alpha)]),
              ("Counting qubits in superposition", [("h 0; h 1; h 2; h 3",)])]
    rows = [("ry", anc, qb_alpha()), ("h 0; h 1; h 2; h 3",)]
    for k in range(m):
        for rep in range(2 ** k):
            g = [(f"x {anc}; h {sy}; ccx {k} {anc} {sy}; h {sy}; x {anc}; ccx {k} {anc} {sy}",),
                 ("ry", anc, nalpha), ("cz", k, anc), ("ry", anc, alpha)]
            rows += [(f"x {anc}; h {sy}; ccx {k} {anc} {sy}; h {sy}; x {anc}; ccx {k} {anc} {sy}",),
                     ("ry", anc, -qb_alpha()), ("cz", k, anc), ("ry", anc, qb_alpha())]
            what = (f"W^{2 ** k} controlled by qubit {k}: SELECT, then reflect the ancilla" if rep == 0 else "")
            blocks.append((what, g))
    blocks.append(("Inverse QFT on the counting qubits", [(r[0],) for r in inverse_qft_rows(m)]))
    rows += [(r[0],) for r in inverse_qft_rows(m)]
    rng, last = s.circuit(blocks)
    n = m + 2
    probs = simulate(rows, n)
    agg = [sum(probs[i] for i in range(1 << n) if i & 15 == y) for y in range(16)]
    out = f"P5:Q{4 + (1 << n)}"
    s.put("P3", "QCOUNTS: outcomes (qubit 5 first) and counts", BOLD)
    s.put("P4", "Outcome", BOLD)
    s.put("Q4", "Count", BOLD)

    def check(res):
        cnt = {o: c for o, c in res}
        tot = sum(cnt.values())
        p = [sum(c for o, c in cnt.items() if int(o[-4:], 2) == y) / tot for y in range(16)]
        top = sorted(range(16), key=lambda y: -p[y])[:4]
        assert set(top) == {2, 6, 10, 14}, top
        return (f"Qubitization: phases y = 2, 14 (E = {QB_A + QB_B:.1f} cos(pi/4) = 0.99) and 6, 10 (E = -0.99); "
                f"exact +-{r_ex:.4f}")
    s.call(out, "QCOUNTS", [R(rng), R(shots), R(bk)], check, fmt="0")
    for r in range(5, 5 + (1 << n)):
        s.ws[f"P{r}"].number_format = "@"

    def prob(y):
        def f(res):
            got = book.result("Qubitization", "P5")
            tot = sum(c for _, c in got)
            return sum(c for o, c in got if int(o[-4:], 2) == y) / tot
        return f
    s.heading("Results: the phases and their energies")
    t0 = s.row
    for k, h in enumerate(("y", "Bits", "Phase y/16", "Probability", "Theory", "Energy lambda cos(2 pi y/16)")):
        s.put(f"{'ABCDEF'[k]}{t0}", h, BOLD)
    for y in range(16):
        rr = t0 + 1 + y
        s.put(f"A{rr}", y, fmt="0")
        s.put(f"B{rr}", F(f"DEC2BIN(A{rr},4)", format(y, "04b")), MONO)
        s.put(f"C{rr}", F(f"A{rr}/16", y / 16), fmt="0.0000")
        s.put(f"D{rr}", F(f'SUMIF($P$5:$P${4 + (1 << n)},"??"&B{rr},$Q$5:$Q${4 + (1 << n)})/{A(shots)}', prob(y)),
              fmt="0.000")
        s.put(f"E{rr}", round(agg[y], 6), NOTE, fmt="0.000")      # rounded: the same file on every platform
        s.put(f"F{rr}", F(f"{A(lam)}*COS(2*PI()*C{rr})", (QB_A + QB_B) * math.cos(2 * math.pi * y / 16)), fmt="0.0000")
    s.row = t0 + 17
    s.para("Theory: the probabilities for the sample inputs, computed when the workbook was written.", NOTE)

    def lowest(res):
        return min((QB_A + QB_B) * math.cos(2 * math.pi * y / 16) for y in range(16) if prob(y)(res) > 0.05)
    s.field("Lowest energy seen", F(f'_xlfn.MINIFS(F{t0 + 1}:F{t0 + 16},D{t0 + 1}:D{t0 + 16},">0.05")', lowest),
            "the lowest energy among the phases with more than 5% of the shots", "0.0000", inputs=False)
    s.field("Exact lowest energy", F(f"-{A(ex)}", -r_ex), "", "0.0000", inputs=False)
    s.bars(f"A{s.row + 1}", (1, t0 + 1, t0 + 16), (4, t0 + 1, t0 + 16), "Phase estimation of the walk W", "y",
           "Probability")
    s.row += 16
    s.tries([
        ("Set b to 0.", "H = a Z, and |0> is already its eigenstate: one peak at y = 0, the energy a, exactly."),
        ("Set a and b to 1.", "lambda = 2 and E = +-1.414: arccos(E / lambda) is pi/4 and 3 pi/4, exactly on the "
         "grid: four sharp peaks and exact energies."),
        ("Set a = 0.3 and b = 0.9.", "The energies +-0.949 fall between grid points: each peak spreads over "
         "neighbours. More counting qubits sharpen it.")])
    s.heading("What to notice")
    s.bullets([
        "No time step and no Trotter error: W is exact, and the only error is the phase grid (4 counting qubits).",
        "The cost is set by lambda, the sum of the coefficients: chemistry's resource estimates come down to "
        "lambda and to how cheap PREPARE and SELECT are.",
        "Each energy appears twice (phase and minus phase): cos does not see the sign."])
    s.page()
    return s


# ==================================================================== quantum imaginary time evolution
QI_HZ, QI_HX, QI_DT, QI_T0, QI_N = 1.0, 0.5, 0.2, 0.0, 13


def qite_chain(hz=QI_HZ, hx=QI_HX, dt=QI_DT, t0=QI_T0, n=QI_N):
    th, out = t0, []
    for k in range(n):
        e = energy([("Z", hz), ("X", hx)], [("ry", 0, "p0")], [th], 1)
        a = energy([("X", hz), ("Z", -hx)], [("ry", 0, "p0")], [th], 1)
        out.append((th, e, a))
        th += 2 * dt * a
    return out


def qite_exact(tau, hz=QI_HZ, hx=QI_HX, t0=QI_T0):
    r = math.hypot(hz, hx)
    wp = (1 + (hx * math.sin(t0) + hz * math.cos(t0)) / r) / 2
    wm = 1 - wp
    up, um = wp * math.exp(-2 * r * tau), wm * math.exp(2 * r * tau)
    return r * (up - um) / (up + um)


def qite(book):
    s = Sheet(book, "QITE", "Quantum imaginary time evolution (QITE): cooling to the ground state",
              "Replaces each small step of imaginary time, e^(-dtau H), which is not a gate, by a rotation computed "
              "from measured expectation values; the energy falls to the ground state.")
    s.heading("What it is for")
    s.para("Evolving in imaginary time, |psi> -> e^(-tau H) |psi> (normalized), damps every excited state faster "
           "than the ground state: for large tau any start state that overlaps the ground state becomes it. "
           "e^(-tau H) is not unitary, so a circuit cannot apply it. QITE (Motta et al., 2019) finds, step by step, "
           "the rotation that has the same effect on the current state, from expectation values measured on it. "
           "No optimizer and no ansatz search, unlike VQE.")
    s.heading("The idea in plain words")
    s.bullets([
        "One qubit, H = hz Z + hx X, state ry(theta) |0>. A step of imaginary time dtau changes |psi> by "
        "-dtau (H - E) |psi>.",
        "Find the rotation e^(-i dtau a Y) that changes |psi> in the same way. For one qubit and real states, "
        "least squares gives a = <hz X - hx Z>: the expectation of one more Pauli operator, measured with QENERGY.",
        "So each step: measure E and a on the current state, then theta := theta + 2 dtau a (RY's angle is "
        "doubled). Each row of the table is one step and takes the angle of the row before.",
        "With more qubits the same recipe solves a small linear system S a = b, whose entries are measured "
        "expectation values of Pauli strings."])
    s.heading("Inputs")
    hz = s.field("hz (coefficient of Z)", QI_HZ, "", "0.00")
    hx = s.field("hx (coefficient of X)", QI_HX, "", "0.00")
    dt = s.field("Step dtau", QI_DT, "", "0.00")
    t0 = s.field("Start angle theta", QI_T0, "radians: 0 is |0>", "0.00")
    bk = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    r_ex = math.hypot(QI_HZ, QI_HX)
    gs = s.field("Exact ground energy", F(f"-SQRT({A(hz)}^2+{A(hx)}^2)", -r_ex), "", "0.000000", inputs=False)
    s.put("J3", "H, the step operator, and the circuit", BOLD)
    hr = put_rows(s, "K", 4, [("Z", F(A(hz), QI_HZ)), ("X", F(A(hx), QI_HX))], (None, "0.00"))
    s.put("J4", "H", NOTE)
    ar = put_rows(s, "K", 7, [("X", F(A(hz), QI_HZ)), ("Z", F(f"-{A(hx)}", -QI_HX))], (None, "0.00"))
    s.put("J7", "Step operator hz X - hx Z", NOTE)
    s.put("K10", "ry", MONO)
    s.put("L10", 0)
    s.put("M10", "p0")
    s.put("J10", "Ansatz: ry(theta) |0>", NOTE)
    an = "$K$10:$M$10"
    s.heading("The steps")
    t_ = s.row
    for k, h in enumerate(("Step", "tau", "theta", "Energy E", "a = <hz X - hx Z>", "Exact e^(-tau H)", "E - ground")):
        s.put(f"{'ABCDEFG'[k]}{t_}", h, BOLD)
    def theta(k):
        def f(res):
            th = QI_T0
            for j in range(k):
                th += 2 * QI_DT * book.result("QITE", f"E{t_ + 1 + j}")
            return th
        return f
    for k in range(QI_N):
        rr = t_ + 1 + k
        s.put(f"A{rr}", k, fmt="0")
        s.put(f"B{rr}", F(f"A{rr}*{A(dt)}", k * QI_DT), fmt="0.00")
        if k == 0:
            s.put(f"C{rr}", F(A(t0), QI_T0), fmt="0.0000")
        else:
            s.put(f"C{rr}", F(f"C{rr - 1}+2*{A(dt)}*E{rr - 1}", theta(k)), fmt="0.0000")

        def ce(res, k=k):
            assert abs(res - qite_chain()[k][1]) < 1e-9, (k, res)
            return (f"QITE: step {k}: E = {res:.6f} (exact ground {-r_ex:.6f})" if k in (0, QI_N - 1) else None)

        def ca(res, k=k):
            assert abs(res - qite_chain()[k][2]) < 1e-9, (k, res)
        s.call(f"D{rr}", "QENERGY", [R(hr), R(an), R(f"$C${rr}"), None, R(A(bk))], ce, fmt="0.000000")
        s.call(f"E{rr}", "QENERGY", [R(ar), R(an), R(f"$C${rr}"), None, R(A(bk))], ca, fmt="0.00000")
        s.put(f"F{rr}", F(f"SQRT({A(hz)}^2+{A(hx)}^2)*(((1+({A(hx)}*SIN({A(t0)})+{A(hz)}*COS({A(t0)}))/SQRT({A(hz)}^2+"
                          f"{A(hx)}^2))/2*EXP(-2*SQRT({A(hz)}^2+{A(hx)}^2)*B{rr})-(1-(1+({A(hx)}*SIN({A(t0)})+{A(hz)}*"
                          f"COS({A(t0)}))/SQRT({A(hz)}^2+{A(hx)}^2))/2)*EXP(2*SQRT({A(hz)}^2+{A(hx)}^2)*B{rr}))/(((1+"
                          f"({A(hx)}*SIN({A(t0)})+{A(hz)}*COS({A(t0)}))/SQRT({A(hz)}^2+{A(hx)}^2))/2)*EXP(-2*SQRT("
                          f"{A(hz)}^2+{A(hx)}^2)*B{rr})+(1-(1+({A(hx)}*SIN({A(t0)})+{A(hz)}*COS({A(t0)}))/SQRT("
                          f"{A(hz)}^2+{A(hx)}^2))/2)*EXP(2*SQRT({A(hz)}^2+{A(hx)}^2)*B{rr})))",
                          qite_exact(k * QI_DT)), fmt="0.000000")
        s.put(f"G{rr}", F(f"D{rr}-{A(gs)}", lambda res, rr=rr: book.result("QITE", f"D{rr}") + r_ex), fmt="0.000000")
    s.row = t_ + QI_N + 1
    s.para("Exact e^(-tau H): the energy of the exactly evolved state, for comparison (a formula for one qubit).",
           NOTE)
    curve(s, f"A{s.row + 1}", 2, t_ + 1, t_ + QI_N, [(4, "QITE"), (6, "Exact imaginary time")],
          "Energy against imaginary time", "tau", "Energy", "0.0")
    s.row += 16
    s.tries([
        ("Set dtau to 0.05.", "QITE follows the exact curve more closely, but 12 steps reach only tau = 0.6: not "
         "yet the ground state."),
        ("Set hx to 0.", "H = Z: |0> is an eigenstate (the upper one) and a = 0: QITE stays there. Imaginary time "
         "cannot leave an eigenstate. Then set the start angle to 0.1: it heads for the ground state |1> (E = -0.91 "
         "after 12 steps)."),
        ("Set dtau to 0.6, then 1.5.", "0.6 gets there in fewer steps; at 1.5 the first-order step overshoots and "
         "the energy jumps back and forth without settling. The step must stay small compared with 1 / |H|.")])
    s.heading("What to notice")
    s.bullets([
        "Every quantity comes from measured expectation values; the classical work is a small linear system "
        "(here one number).",
        "QITE's linear system grows with how far correlations spread, which limits it to modest numbers of "
        "qubits on today's machines; variational and Krylov methods (other sheets) trade this differently."])
    s.page()
    return s


# ==================================================================== quantum Metropolis sampling: a thermal state
QM_J = (1.0, 0.3, 0.6)                                   # XX, YY, ZZ
QM_T, QM_SHOTS, QM_START, QM_STEPS = 1.0, 2000, 0, 30
QM_NAMES = ("Phi+", "Phi-", "Psi+", "Psi-")
QM_KICKS = ("rx", "ry", "rz")


def qm_prep(j):
    return "; ".join([f"x {q}" for q in range(2) if j >> q & 1] + ["h 0", "cx 0 1"])


def qm_model(counts, energies, T=QM_T, shots=QM_SHOTS, start=QM_START, steps=QM_STEPS):
    """counts[i][g]: {outcome: count}; gives proposal P[j][i], transition T[j][i], the chain's distributions"""
    P = [[sum(counts[i][g].get(format(j, "02b"), 0) for g in range(3)) / (3 * shots) for i in range(4)]
         for j in range(4)]
    Ps = [[(P[j][i] + P[i][j]) / 2 for i in range(4)] for j in range(4)]
    Tm = [[0.0] * 4 for _ in range(4)]
    for i in range(4):
        for j in range(4):
            if j != i:
                Tm[j][i] = Ps[j][i] * min(1.0, math.exp(-(energies[j] - energies[i]) / T))
        Tm[i][i] = 1 - sum(Tm[j][i] for j in range(4) if j != i)
    p = [1.0 if j == start else 0.0 for j in range(4)]
    chain = [p]
    for _ in range(steps):
        p = [sum(p[i] * Tm[j][i] for i in range(4)) for j in range(4)]
        chain.append(p)
    return P, Ps, Tm, chain


def metropolis(book):
    s = Sheet(book, "Quantum Metropolis", "Quantum Metropolis sampling: the thermal state of two spins",
              "Builds a Markov chain over the eigenstates of a Hamiltonian whose moves are quantum kicks and "
              "measurements, accepted with Metropolis' rule; its stationary distribution is the thermal "
              "(Boltzmann) distribution.")
    s.heading("What it is for")
    s.para("Many questions in physics and chemistry are about a system at a temperature T, described by the "
           "thermal state: each eigenstate with probability e^(-E/T) / Z. For a quantum system the eigenstates "
           "are entangled and unknown, so classical Monte Carlo has nothing to sample (and suffers from the sign "
           "problem). Quantum Metropolis sampling (Temme et al., 2011) walks between eigenstates on the quantum "
           "computer: kick the state, measure its new energy, accept or reject like classical Metropolis.")
    s.heading("The idea in plain words")
    s.bullets([
        "H = Jx XX + Jy YY + Jz ZZ on two qubits. Its eigenstates are the four Bell states, all entangled; "
        "QENERGY measures their energies.",
        "A move: start in eigenstate i, apply a small random kick (rx, ry or rz by pi/2 on qubit 0), and measure "
        "which eigenstate j it lands in. The 12 circuits at the right measure where each kick takes each state.",
        "Accept the move with probability min(1, e^(-(Ej - Ei)/T)), else stay. This gives the transition matrix.",
        "Iterate the chain from one start state: the distribution settles on e^(-E/T) / Z, whatever the start.",
        "Simplification: the real algorithm measures the energy with phase estimation and, on rejection, "
        "rewinds the state with repeated measurements. Here the eigenbasis is known (Bell states), so a Bell "
        "measurement plays the role of phase estimation."])
    s.heading("Inputs")
    jx = s.field("Jx (XX)", QM_J[0], "", "0.00")
    jy = s.field("Jy (YY)", QM_J[1], "", "0.00")
    jz = s.field("Jz (ZZ)", QM_J[2], "", "0.00")
    T = s.field("Temperature T", QM_T, "in the units of J", "0.00")
    st = s.field("Start state", QM_START, "0 to 3: the chain starts there", "0", choices=range(4))
    bk, shots = s.settings(QM_SHOTS)
    # the right side: H, ansatz, parameters, proposal circuits
    s.put("J3", "H, the eigenstates' circuit, and the kick circuits", BOLD)
    hr = put_rows(s, "K", 4, [("XX", F(A(jx), QM_J[0])), ("YY", F(A(jy), QM_J[1])), ("ZZ", F(A(jz), QM_J[2]))],
                  (None, "0.00"))
    s.put("J4", "H", NOTE)
    an = put_rows(s, "K", 8, [("ry", 0, "p0"), ("ry", 1, "p1"), ("h 0; cx 0 1",)])
    s.put("J8", "Eigenstate j: flip the qubits of j (ry by pi), then a Bell pair", NOTE)
    s.put("J12", "Parameters: one row per eigenstate", NOTE)
    for j in range(4):
        for q in range(2):
            s.put(f"{'KL'[q]}{12 + j}", F("PI()", math.pi) if j >> q & 1 else 0, fmt="0.0000")
    pr = "$K$12:$L$15"
    s.put("J17", "Kicks: prepare i, kick, Bell measurement (gives j)", NOTE)
    circ = {}
    for i in range(4):
        for g, kick in enumerate(QM_KICKS):
            r = 18 + 3 * i + g
            s.put(f"J{r}", f"From {QM_NAMES[i]}, {kick}", NOTE)
            s.put(f"K{r}", f"{qm_prep(i)}; {kick} 0 pi/2; cx 0 1; h 0", MONO)
            circ[i, g] = r
    energies = []
    for j in range(4):
        e = energy([("XX", QM_J[0]), ("YY", QM_J[1]), ("ZZ", QM_J[2])], [("ry", 0, "p0"), ("ry", 1, "p1"),
                   ("h 0; cx 0 1",)], [math.pi * (j & 1), math.pi * (j >> 1 & 1)], 2)
        energies.append(e)
    s.heading("The eigenstates and their thermal weights")
    t0 = s.row
    for k, h in enumerate(("j", "Bits", "State", "Energy", "e^(-E/T)", "Boltzmann p")):
        s.put(f"{'ABCDEF'[k]}{t0}", h, BOLD)

    def ce(res):
        got = [r_[0] for r_ in res]
        assert all(abs(g - e) < 1e-9 for g, e in zip(got, energies)), got
        return "Metropolis: energies of the Bell states " + ", ".join(f"{e:.2f}" for e in got)
    s.call(f"D{t0 + 1}:D{t0 + 4}", "QENERGY", [R(hr), R(an), R(pr), None, R(A(bk))], ce, fmt="0.0000")
    Z = sum(math.exp(-e / QM_T) for e in energies)
    for j in range(4):
        rr = t0 + 1 + j
        s.put(f"A{rr}", j, fmt="0")
        s.put(f"B{rr}", format(j, "02b"), MONO)
        s.put(f"C{rr}", QM_NAMES[j])
        s.put(f"E{rr}", F(f"EXP(-D{rr}/{A(T)})", math.exp(-energies[j] / QM_T)), fmt="0.0000")
        s.put(f"F{rr}", F(f"E{rr}/SUM($E${t0 + 1}:$E${t0 + 4})", math.exp(-energies[j] / QM_T) / Z), fmt="0.0000")
    s.row = t0 + 5
    # proposals
    blk = {}
    s.put("P3", "QCOUNTS of each kick circuit (4 rows each)", BOLD)
    s.put("P4", "Outcome", BOLD)
    s.put("Q4", "Count", BOLD)

    def counts_of(res=None):
        out = [[None] * 3 for _ in range(4)]
        for (i, g), (r0, _) in blk.items():
            got = book.result("Quantum Metropolis", f"P{r0}")
            out[i][g] = {o: c for o, c in got}
        return out

    def model(res=None):
        return qm_model(counts_of(), [book.result("Quantum Metropolis", f"D{t0 + 1}")[j][0] for j in range(4)])
    for c, (i, g) in enumerate(sorted(circ)):
        r0 = 5 + 4 * c
        blk[i, g] = (r0, r0 + 3)

        def chk(res, i=i, g=g):
            p = simulate([(f"{qm_prep(i)}; {QM_KICKS[g]} 0 pi/2; cx 0 1; h 0",)], 2)
            want = {format(j, "02b") for j in range(4) if p[j] > 0.25}
            assert {o for o, _ in res} == want, (i, g, res, want)
            if (i, g) == (3, 2):
                E = [book.result("Quantum Metropolis", f"D{t0 + 1}")[j][0] for j in range(4)]
                last = model()[3][-1]
                Z_ = sum(math.exp(-e / QM_T) for e in E)
                gap = max(abs(last[j] - math.exp(-E[j] / QM_T) / Z_) for j in range(4))
                assert gap < 0.002, gap
                return (f"Metropolis: kicks measured; after {QM_STEPS} steps the chain is within {gap:.1e} of the "
                        "Boltzmann distribution")
        s.call(f"P{r0}:Q{r0 + 3}", "QCOUNTS", [R(f"$K${circ[i, g]}"), R(A(shots)), R(A(bk))], chk, fmt="0")
        for r in range(r0, r0 + 4):
            s.ws[f"P{r}"].number_format = "@"
    s.heading("Measured proposal: from state i (columns) to j (rows)")
    p0 = s.row
    s.put(f"A{p0}", "to \\ from", BOLD)
    for i in range(4):
        s.put(f"{'BCDE'[i]}{p0}", QM_NAMES[i], BOLD)
    for j in range(4):
        rr = p0 + 1 + j
        s.put(f"A{rr}", QM_NAMES[j], BOLD)
        for i in range(4):
            terms = "+".join(f'SUMIF($P${blk[i, g][0]}:$P${blk[i, g][1]},"{format(j, "02b")}",$Q${blk[i, g][0]}:'
                             f'$Q${blk[i, g][1]})' for g in range(3))
            s.put(f"{'BCDE'[i]}{rr}", F(f"({terms})/(3*{A(shots)})", lambda res, j=j, i=i: model()[0][j][i]),
                  fmt="0.000")
    s.row = p0 + 5
    s.para("Each kick undoes itself on average, so the proposal is symmetric; averaging P(i->j) and P(j->i) "
           "removes the shots' noise from that symmetry (detailed balance then holds exactly).", NOTE)
    s.heading("Transition matrix: proposal times acceptance min(1, e^(-(Ej - Ei)/T))")
    q0 = s.row
    s.put(f"A{q0}", "to \\ from", BOLD)
    for i in range(4):
        s.put(f"{'BCDE'[i]}{q0}", QM_NAMES[i], BOLD)
    for j in range(4):
        rr = q0 + 1 + j
        s.put(f"A{rr}", QM_NAMES[j], BOLD)
        for i in range(4):
            col = "BCDE"[i]
            if i == j:
                others = "-".join(f"{col}{q0 + 1 + k}" for k in range(4) if k != i)
                txt = f"1-{others}"
            else:
                txt = (f"({col}{p0 + 1 + j}+{'BCDE'[j]}{p0 + 1 + i})/2*MIN(1,EXP(-($D${t0 + 1 + j}-$D${t0 + 1 + i})"
                       f"/{A(T)}))")
            s.put(f"{col}{rr}", F(txt, lambda res, j=j, i=i: model()[2][j][i]), fmt="0.000")
    s.row = q0 + 5
    # the chain
    s.heading("The chain: the distribution after each step")
    c0 = s.row
    for k, h in enumerate(("Step",) + QM_NAMES + ("Energy <H>",)):
        s.put(f"{'ABCDEF'[k]}{c0}", h, BOLD)
    erow = c0 + QM_STEPS + 3
    for i in range(4):
        s.put(f"{'BCDE'[i]}{erow}", F(f"$D${t0 + 1 + i}", lambda res, i=i: book.result("Quantum Metropolis",
                                                                                      f"D{t0 + 1}")[i][0]),
              NOTE, fmt="0.0000")
    s.put(f"A{erow}", "Energies (for <H>)", NOTE)
    for k in range(QM_STEPS + 1):
        rr = c0 + 1 + k
        s.put(f"A{rr}", k, fmt="0")
        for j in range(4):
            col = "BCDE"[j]
            if k == 0:
                txt = f"IF({A(st)}={j},1,0)"
            else:
                txt = f"SUMPRODUCT($B{rr - 1}:$E{rr - 1},$B${q0 + 1 + j}:$E${q0 + 1 + j})"
            s.put(f"{col}{rr}", F(txt, lambda res, k=k, j=j: model()[3][k][j]), fmt="0.0000")
        s.put(f"F{rr}", F(f"SUMPRODUCT(B{rr}:E{rr},$B${erow}:$E${erow})",
                          lambda res, k=k: sum(p * e for p, e in zip(model()[3][k], [book.result(
                              "Quantum Metropolis", f"D{t0 + 1}")[i][0] for i in range(4)]))), fmt="0.0000")
    s.row = erow + 1
    last = c0 + 1 + QM_STEPS
    thermal = sum(math.exp(-e / QM_T) * e for e in energies) / Z
    s.field("Thermal energy (exact)", F(f"SUMPRODUCT(D{t0 + 1}:D{t0 + 4},F{t0 + 1}:F{t0 + 4})", thermal),
            "sum of E times its Boltzmann probability", "0.0000", inputs=False)
    s.field("Chain's energy after the last step", F(f"F{last}", lambda res: sum(
        p * e for p, e in zip(model()[3][-1], [book.result("Quantum Metropolis", f"D{t0 + 1}")[i][0]
                                               for i in range(4)]))), "", "0.0000", inputs=False)
    s.field("Largest gap to Boltzmann", F(f"MAX(ABS(B{last}-F{t0 + 1}),ABS(C{last}-F{t0 + 2}),ABS(D{last}-F{t0 + 3}),"
                                          f"ABS(E{last}-F{t0 + 4}))",
                                          lambda res: max(abs(model()[3][-1][j] - math.exp(-book.result(
                                              "Quantum Metropolis", f"D{t0 + 1}")[j][0] / QM_T) / sum(math.exp(
                                                  -book.result("Quantum Metropolis", f"D{t0 + 1}")[i][0] / QM_T)
                                                  for i in range(4))) for j in range(4))),
            "between the chain's last distribution and e^(-E/T) / Z", "0.000000", inputs=False)
    curve(s, f"A{s.row + 1}", 1, c0 + 1, last, [(2 + j, QM_NAMES[j]) for j in range(4)],
          "The chain's distribution against steps", "Step", "Probability", "0.0")
    s.row += 16
    s.tries([
        ("Set T to 0.2.", "Cold: nearly all the weight goes to Psi-, the ground state (an entangled singlet)."),
        ("Set T to 20.", "Hot: the four states become almost equally likely; the energy tends to the average, 0."),
        ("Change the start state.", "The path changes, the end does not: the stationary distribution does not "
         "depend on where the chain starts.")])
    s.heading("What to notice")
    s.bullets([
        "Only energies are compared: the Metropolis rule never needs the eigenstates written down, which is what "
        "makes the quantum version possible.",
        "Detailed balance, p_i T(i->j) = p_j T(j->i), holds by construction; that is why e^(-E/T) / Z is "
        "stationary."])
    s.page()
    return s


# ==================================================================== ADAPT-VQE
POOL = [p for ex in EQ["excitations"] for p, _ in ex]
SHIFT = math.pi / 4


def adapt_grads(prefix, pparams):
    """gradients of the pool's rotations appended to the prefix ansatz, by the parameter-shift rule"""
    an = [("x 0; x 2",)] + [("rot", P, f"p{k}") for k, P in enumerate(prefix)] + \
         [("rot", P, f"p{len(prefix) + k}") for k, P in enumerate(POOL)]
    g = []
    for k in range(len(POOL)):
        up = list(pparams) + [0] * len(POOL)
        dn = list(pparams) + [0] * len(POOL)
        up[len(prefix) + k] = SHIFT
        dn[len(prefix) + k] = -SHIFT
        g.append(energy(ham(EQ), an, up, 4) - energy(ham(EQ), an, dn, 4))
    return g


def adapt(book):
    s = Sheet(book, "ADAPT-VQE", "ADAPT-VQE: growing the circuit one operator at a time",
              "Builds the ansatz from a pool of Pauli rotations, adding at each step the one whose gradient is "
              "largest, then re-optimizing; stops when every gradient is zero.")
    wide(s, [get_column_letter(c) for c in range(16, 31)], 7)
    s.heading("What it is for")
    s.para("A fixed ansatz such as UCCSD (VQE sheet) is often deeper than needed, and for larger molecules far too "
           "deep for today's machines. ADAPT-VQE (Grimsley et al., 2019) lets the molecule choose its circuit: "
           "start from Hartree-Fock, measure how much each candidate operator would lower the energy (its "
           "gradient), add the best one, optimize, repeat. The circuit grows only where the energy needs it.")
    s.heading("The idea in plain words")
    s.bullets([
        "The pool: the 12 Pauli strings of H2's UCCSD excitations, each a rotation exp(-i theta P) "
        "(qubit-ADAPT).",
        "Gradient of each: dE/dtheta at theta = 0. For one Pauli rotation the parameter-shift rule gives it "
        "exactly from two energies: E(+pi/4) - E(-pi/4). One QENERGY call computes all 24.",
        "Add the operator with the largest |gradient| and run VQE on the grown circuit (QVQE).",
        "Measure the gradients again on the new state: if all are (near) zero, stop."])
    s.heading("Inputs")
    bk = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    thr = s.field("Stop when every |gradient| is below", 0.001, "", "0.0000")
    # Hamiltonian at column K
    s.put("J3", "H2 at 0.735 A (from the VQE sheet), the pool, and the parameter rows", BOLD)
    hr = put_rows(s, "K", 4, ham(EQ), (None, "0.000000"))
    s.put("J4", "H", NOTE)
    a1_top = 21
    s.put(f"J{a1_top}", "Step 1 circuit: Hartree-Fock, then every pool rotation (p0..p11)", NOTE)
    an1 = put_rows(s, "K", a1_top, [("x 0; x 2",)] + [("rot", P, f"p{k}") for k, P in enumerate(POOL)])
    g1 = adapt_grads([], [])
    pick = max(range(len(POOL)), key=lambda k: abs(g1[k]))
    # parameter rows for step 1 at P..AA
    s.put("P3", "Step 1 parameters: row 2k shifts p(k) by +pi/4, row 2k+1 by -pi/4", BOLD)
    for k in range(len(POOL)):
        for sign in (0, 1):
            rr = 4 + 2 * k + sign
            for c in range(len(POOL)):
                v = (F("PI()/4", SHIFT) if sign == 0 else F("-PI()/4", -SHIFT)) if c == k else 0
                s.put(f"{get_column_letter(16 + c)}{rr}", v, NOTE, fmt="0.00")
    p1 = f"$P$4:${get_column_letter(15 + len(POOL))}${3 + 2 * len(POOL)}"
    out1 = get_column_letter(16 + len(POOL))
    s.put(f"{out1}3", "Energy", BOLD)

    def c1(res):
        got = [r_[0] for r_ in res]
        g = [got[2 * k] - got[2 * k + 1] for k in range(len(POOL))]
        assert all(abs(a - b) < 1e-9 for a, b in zip(g, g1)), g
        return (f"ADAPT: step 1 gradients: {sum(abs(x) > 1e-6 for x in g)} of 12 nonzero (|g| = {max(map(abs, g)):.5f}),"
                " the four single-excitation strings 0")
    s.call(f"{out1}4:{out1}{3 + 2 * len(POOL)}", "QENERGY", [R(hr), R(an1), R(p1), None, R(A(bk))], c1, fmt="0.000000")

    def g_of(step, k):
        col, top = (out1, 4) if step == 1 else (out2, 32)

        def f(res):
            got = book.result("ADAPT-VQE", f"{col}{top}")
            return got[2 * k][0] - got[2 * k + 1][0]
        return f

    def chosen(res):
        g = [g_of(1, k)(res) for k in range(len(POOL))]
        m = max(abs(x) for x in g)
        return POOL[[abs(x) for x in g].index(m)]
    s.heading("Step 1: the gradients at Hartree-Fock")
    t1 = s.row
    for k, h in enumerate(("k", "Pauli string", "E(+pi/4)", "E(-pi/4)", "Gradient", "|Gradient|")):
        s.put(f"{'ABCDEF'[k]}{t1}", h, BOLD)
    for k, P in enumerate(POOL):
        rr = t1 + 1 + k
        s.put(f"A{rr}", k, fmt="0")
        s.put(f"B{rr}", P, MONO)
        s.put(f"C{rr}", F(f"{out1}{4 + 2 * k}", lambda res, k=k: book.result("ADAPT-VQE", f"{out1}4")[2 * k][0]),
              fmt="0.000000")
        s.put(f"D{rr}", F(f"{out1}{5 + 2 * k}", lambda res, k=k: book.result("ADAPT-VQE", f"{out1}4")[2 * k + 1][0]),
              fmt="0.000000")
        s.put(f"E{rr}", F(f"C{rr}-D{rr}", g_of(1, k)), fmt="0.000000")
        s.put(f"F{rr}", F(f"ABS(E{rr})", lambda res, k=k: abs(g_of(1, k)(res))), fmt="0.000000")
    s.row = t1 + len(POOL) + 1
    ch = s.field("Operator added", F(f"INDEX(B{t1 + 1}:B{t1 + len(POOL)},MATCH(MAX(F{t1 + 1}:F{t1 + len(POOL)}),"
                                    f"F{t1 + 1}:F{t1 + len(POOL)},0))", chosen), "the largest |gradient|",
                 inputs=False)
    s.ws[ch].font = MONO
    # step 2: VQE with the chosen operator
    s.heading("Step 2: VQE on Hartree-Fock + the added rotation")
    s.put("J36", "Step 2 circuit", NOTE)
    an2 = put_rows(s, "K", 36, [("x 0; x 2",), ("rot", F(A(ch), chosen), "p0")])
    r2 = s.row
    s.put(f"A{r2}", "Energy, theta", BOLD)

    def c2(res):
        e = res[0][0]
        assert abs(e - EQ["e_ref"]) < 1e-6, e
        return f"ADAPT: step 2: one rotation ({POOL[pick]}) gives {e:.6f} Ha (exact {EQ['e_ref']:.6f})"
    s.call(f"B{r2}:C{r2}", "QVQE", [R(hr), R(an2), None, R(A(bk))], c2, fmt="0.000000")
    s.row = r2 + 1
    s.field("Exact energy", EQ["e_ref"], "", "0.000000", inputs=False)
    s.field("Hartree-Fock energy", EQ["e_hf"], "", "0.000000", inputs=False)
    # step 3: gradients again
    a3_top = 39
    s.put(f"J{a3_top}", "Step 3 circuit: Hartree-Fock, the added rotation (p0 from step 2), then the pool (p1..p12)",
          NOTE)
    an3 = put_rows(s, "K", a3_top, [("x 0; x 2",), ("rot", F(A(ch), chosen), "p0")] +
                   [("rot", P, f"p{k + 1}") for k, P in enumerate(POOL)])
    s.put("P31", "Step 3 parameters: p0 = theta of step 2, then the same shifts", BOLD)
    out2 = get_column_letter(17 + len(POOL))
    for k in range(len(POOL)):
        for sign in (0, 1):
            rr = 32 + 2 * k + sign
            s.put(f"P{rr}", F(f"$C${r2}", lambda res: book.result("ADAPT-VQE", f"B{r2}")[0][1]), NOTE, fmt="0.00")
            for c in range(len(POOL)):
                v = (F("PI()/4", SHIFT) if sign == 0 else F("-PI()/4", -SHIFT)) if c == k else 0
                s.put(f"{get_column_letter(17 + c)}{rr}", v, NOTE, fmt="0.00")
    p3 = f"$P$32:${get_column_letter(16 + len(POOL))}${31 + 2 * len(POOL)}"
    s.put(f"{out2}31", "Energy", BOLD)

    def c3(res):
        got = [r_[0] for r_ in res]
        g = [got[2 * k] - got[2 * k + 1] for k in range(len(POOL))]
        assert max(map(abs, g)) < 1e-4, g
        return f"ADAPT: step 3: largest |gradient| {max(map(abs, g)):.1e}: converged with one operator"
    s.call(f"{out2}32:{out2}{31 + 2 * len(POOL)}", "QENERGY", [R(hr), R(an3), R(p3), None, R(A(bk))], c3,
           fmt="0.000000")
    s.heading("Step 3: the gradients again")
    t3 = s.row
    for k, h in enumerate(("k", "Pauli string", "Gradient")):
        s.put(f"{'ABC'[k]}{t3}", h, BOLD)
    for k, P in enumerate(POOL):
        rr = t3 + 1 + k
        s.put(f"A{rr}", k, fmt="0")
        s.put(f"B{rr}", P, MONO)
        s.put(f"C{rr}", F(f"{out2}{32 + 2 * k}-{out2}{33 + 2 * k}", g_of(3, k)), fmt="0.000000")
    s.row = t3 + len(POOL) + 1
    s.field("Largest |gradient|", F(f"MAX(MAX(C{t3 + 1}:C{t3 + len(POOL)}),-MIN(C{t3 + 1}:C{t3 + len(POOL)}))",
                                    lambda res: max(abs(g_of(3, k)(res)) for k in range(len(POOL)))), "", "0.0E+00",
            inputs=False)
    s.field("Converged?", F(f'IF(B{s.row - 1}<{A(thr)},"yes: stop with one operator","no: add the next one")',
                            lambda res: "yes: stop with one operator" if max(abs(g_of(3, k)(res))
                                                                            for k in range(len(POOL))) < 0.001
                            else "no: add the next one"), inputs=False)
    s.tries([
        ("Compare the circuits.", "UCCSD on the VQE sheet uses 12 rotations with 3 angles; ADAPT reaches the same "
         "energy with 1 rotation and 1 angle."),
        ("Type IIXY over the operator added (the cell holds a formula; type the text).", "A single excitation "
         "with zero gradient: VQE stays at the Hartree-Fock energy. The gradient predicts which operators help."),
        ("Set Backend to simulator.", "The gradients come from shots and are noisy; near convergence noise "
         "decides which operator looks best: the stopping threshold must sit above the noise.")])
    s.heading("What to notice")
    s.bullets([
        "Eight of the twelve strings have the same |gradient|: they are parts of the same double excitation. "
        "Any one of them is enough here.",
        "The price of a shorter circuit is many more measurements: a gradient for every pool operator at every "
        "step."])
    s.page()
    return s


# ==================================================================== qEOM: excited states
def jw_ops(n=4):
    def ann(j):
        s_ = ["I"] * n
        for k in range(j):
            s_[n - 1 - k] = "Z"
        s1, s2 = list(s_), list(s_)
        s1[n - 1 - j], s2[n - 1 - j] = "X", "Y"
        return (pauli_matrix([("".join(s1), 1)], n) + 1j * pauli_matrix([("".join(s2), 1)], n)) / 2
    a = [ann(j) for j in range(n)]
    return a, [x.conj().T for x in a]


def qeom_tables():
    """for the triplet, singlet and double excitation: the Pauli tables of M, Q and V"""
    a, ad = jw_ops()
    Hm = pauli_matrix(ham(EQ), 4)

    def c(X, Y):
        return X @ Y - Y @ X

    def dc(A_, B_, C_):
        return 0.5 * (c(c(A_, B_), C_) + c(A_, c(B_, C_)))
    E1, E2, D = ad[1] @ a[0], ad[3] @ a[2], ad[1] @ ad[3] @ a[2] @ a[0]
    ops = [("Triplet", "single, spins opposite: (E_a - E_b) / sqrt 2", (E1 - E2) / math.sqrt(2)),
           ("Singlet", "single, spins together: (E_a + E_b) / sqrt 2", (E1 + E2) / math.sqrt(2)),
           ("Double", "both electrons: a1+ a3+ a2 a0", D)]
    out = []
    for name, what, O in ops:
        Od = O.conj().T
        out.append((name, what, to_pauli(dc(Od, Hm, O), 4), to_pauli(-dc(Od, Hm, Od), 4), to_pauli(c(Od, O), 4)))
    return out


def qeom(book):
    s = Sheet(book, "qEOM", "qEOM: excited states from the ground state",
              "Measures a few expectation values on the VQE ground state and gets the excitation energies of H2 "
              "from the equation of motion: omega = sqrt(M^2 - Q^2) / V for each kind of excitation.")
    s.heading("What it is for")
    s.para("VQE gives the ground state; spectra, colours and photochemistry need the excited states too. The "
           "quantum equation-of-motion method (qEOM, Ollitrault et al., 2020) gets them without new optimizations: "
           "an excited state is an excitation operator O applied to the ground state, and the energy it adds, "
           "omega, follows from expectation values of commutators of H and O measured on the ground state.")
    s.heading("The idea in plain words")
    s.bullets([
        "Ground state |0>: VQE with UCCSD (QVQE), as on the VQE sheet.",
        "Excitation operators O: lift an electron (single) or both (double). For H2 the three kinds do not mix "
        "(spin and symmetry), so each gives a 2 x 2 problem.",
        "Measure M = <[O+, H, O]> (double commutator), Q = -<[O+, H, O+]> (de-excitation coupling) and "
        "V = <[O+, O]> (normalization): each is a Pauli sum, written out at the right, measured with QENERGY.",
        "The 2 x 2 problem [[M, Q], [Q, M]] x = omega [[V, 0], [0, -V]] x gives omega = sqrt(M^2 - Q^2) / V. "
        "The excited state's energy is E0 + omega."])
    s.heading("Inputs")
    bk = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    dq = s.field("Include de-excitations (Q)", "yes", "no: omega = M / V (Tamm-Dancoff)", choices=("yes", "no"))
    s.put("J3", "H2 at 0.735 A, the UCCSD circuit, and the operators' Pauli sums", BOLD)
    hr = put_rows(s, "K", 4, ham(EQ), (None, "0.000000"))
    s.put("J4", "H", NOTE)
    s.put("J21", "UCCSD (VQE sheet)", NOTE)
    an = put_rows(s, "K", 21, ansatz(EQ))
    tabs = qeom_tables()
    s.heading("The ground state (VQE)")
    g0 = s.row
    for k, h in enumerate(("", "E0", "t single a", "t single b", "t double")):
        if h:
            s.put(f"{'ABCDE'[k]}{g0}", h, BOLD)
    s.put(f"A{g0 + 1}", "QVQE", BOLD)

    def cg(res):
        assert abs(res[0][0] - EQ["e_ref"]) < 1e-6
        return f"qEOM: ground state {res[0][0]:.6f} Ha"
    s.call(f"B{g0 + 1}:E{g0 + 1}", "QVQE", [R(hr), R(an), None, R(A(bk))], cg, fmt="0.000000")
    s.put(f"A{g0 + 2}", "Angles used below", NOTE)
    for j in range(3):
        col = "CDE"[j]
        s.put(f"{col}{g0 + 2}", F(f"{col}{g0 + 1}", lambda res, j=j: book.result("qEOM", f"B{g0 + 1}")[0][1 + j]),
              NOTE, fmt="0.000000")
    s.row = g0 + 3
    params = f"$C${g0 + 2}:$E${g0 + 2}"

    def psi_now():
        import numpy as np
        from .common import ansatz_state
        p = book.result("qEOM", f"B{g0 + 1}")[0][1:]
        return np.array(ansatz_state(ansatz(EQ), p, 4))

    def ev(rows):
        psi = psi_now()
        return float((psi.conj() @ pauli_matrix(rows, 4) @ psi).real)
    s.heading("Excitation energies")
    t0 = s.row
    for k, h in enumerate(("Excitation", "M", "Q", "V", "omega (Ha)", "E0 + omega", "Exact level", "Error (mHa)")):
        s.put(f"{'ABCDEFGH'[k]}{t0}", h, BOLD)
    for i, (name, what, m, q, v) in enumerate(tabs):
        rr = t0 + 1 + i
        s.put(f"A{rr}", name, BOLD)
        top = 4 + 22 * i
        s.put(f"P{top - 1}", f"{name}: {what}", BOLD)
        refs = []
        for j, (lab, rows) in enumerate((("M", m), ("Q", q), ("V", v))):
            col = get_column_letter(16 + 3 * j)
            s.put(f"{col}{top}", lab, BOLD)
            refs.append(put_rows(s, col, top + 1, rows, (None, "0.000000")))
        for j, (lab, rows) in enumerate((("M", m), ("Q", q), ("V", v))):
            def chk(res, rows=rows, name=name, lab=lab):
                want = ev(rows)
                assert abs(res - want) < 1e-9, (name, lab, res, want)
            s.call(f"{'BCD'[j]}{rr}", "QENERGY", [R(refs[j]), R(an), R(params), None, R(A(bk))], chk, fmt="0.000000")

        def om(res, m=m, q=q, v=v):
            return math.sqrt(ev(m) ** 2 - ev(q) ** 2) / ev(v)
        s.put(f"E{rr}", F(f'IF({A(dq)}="yes",SQRT(B{rr}^2-C{rr}^2),B{rr})/D{rr}',
                          lambda res, rr=rr: (math.sqrt(book.result("qEOM", f"B{rr}") ** 2 - book.result(
                              "qEOM", f"C{rr}") ** 2)) / book.result("qEOM", f"D{rr}")), fmt="0.000000")
        s.put(f"F{rr}", F(f"$B${g0 + 1}+E{rr}", lambda res, rr=rr: book.result("qEOM", f"B{g0 + 1}")[0][0] + (
            math.sqrt(book.result("qEOM", f"B{rr}") ** 2 - book.result("qEOM", f"C{rr}") ** 2)) /
            book.result("qEOM", f"D{rr}")), fmt="0.000000")
        s.put(f"G{rr}", EQ["levels"][1 + i], fmt="0.000000")
        s.put(f"H{rr}", F(f"(F{rr}-G{rr})*1000", lambda res, rr=rr, i=i: (book.result("qEOM", f"B{g0 + 1}")[0][0] + (
            math.sqrt(book.result("qEOM", f"B{rr}") ** 2 - book.result("qEOM", f"C{rr}") ** 2)) /
            book.result("qEOM", f"D{rr}") - EQ["levels"][1 + i]) * 1000), fmt="0.000")

    def cfin(res):
        errs = [abs(book.result("qEOM", f"B{g0 + 1}")[0][0] + math.sqrt(book.result("qEOM", f"B{t0 + 1 + i}") ** 2 -
                    book.result("qEOM", f"C{t0 + 1 + i}") ** 2) / book.result("qEOM", f"D{t0 + 1 + i}") -
                    EQ["levels"][1 + i]) for i in range(3)]
        assert max(errs) < 1e-6, errs
        return "qEOM: the three excited levels " + ", ".join(f"{l:.4f}" for l in EQ["levels"][1:]) + " exactly"
    book.calls[-1]["check"] = (lambda old: (lambda res: (old(res), cfin(res))[1]))(book.calls[-1]["check"])
    s.row = t0 + 4
    s.para("Exact levels: the full diagonalization in the same 2-electron sector (PySCF). The triplet is the "
           "lowest excited state; the double excitation lies 1.6 Ha up.", NOTE)
    s.bars(f"A{s.row + 1}", (1, t0 + 1, t0 + 3), (6, t0 + 1, t0 + 3), "Excited levels: qEOM and exact",
           "Excitation", "Energy (Ha)", series=[(7, t0 + 1, t0 + 3, "Exact")], name="qEOM")
    s.row += 16
    s.tries([
        ("Set 'Include de-excitations' to no.", "Tamm-Dancoff: omega = M / V. The singlet moves up by 25 mHa and "
         "the triplet by 16 mHa: the ground state's correlation is felt through Q."),
        ("Look at V.", "V = 0.975 for all three: the weight of Hartree-Fock in the ground state minus that of "
         "the doubly excited configuration (0.9875 - 0.0125)."),
        ("Set Backend to simulator.", "Each M, Q, V is measured with shots; the excitation energies inherit their "
         "noise, and errors of several mHa appear.")])
    s.heading("What to notice")
    s.bullets([
        "No new optimization per excited state: one ground state, then expectation values only.",
        "qEOM is exact here because singles and doubles span all of H2's 2-electron states in this basis; for "
        "bigger molecules it is an approximation, like the chemistry methods (EOM-CC) it mirrors."])
    s.page()
    return s


# ==================================================================== quantum Krylov
KR_G, KR_KMAX, KR_IT = 1.0, 4, 36
KR_TERMS = (("IZZ", (-1.0,)), ("ZZI", (-1.0,)), ("ZIZ", (-1.0,)), ("IIX", (0.0, -1.0)), ("IXI", (0.0, -1.0)),
            ("XII", (0.0, -1.0)))


def poly_power(k):
    """H^k as {Pauli string: real polynomial coefficients in g (lowest power first)}"""
    import numpy as np
    H = {p: np.array(c, complex) for p, c in KR_TERMS}
    out = {"III": np.array([1.0 + 0j])}
    for _ in range(k):
        nxt = {}
        for pa, ca in out.items():
            for pb, cb in H.items():
                ph, s_ = 1, []
                for x, y in zip(pa, pb):
                    f, r = _MUL[x, y]
                    ph *= f
                    s_.append(r)
                key = "".join(s_)
                c = ph * np.convolve(ca, cb)
                if key in nxt:
                    m = max(len(nxt[key]), len(c))
                    nxt[key] = np.pad(nxt[key], (0, m - len(nxt[key]))) + np.pad(c, (0, m - len(c)))
                else:
                    nxt[key] = c
        out = {p: c for p, c in nxt.items() if np.abs(c).max() > 1e-12}
    res = {}
    for p, c in sorted(out.items()):
        assert np.abs(c.imag).max() < 1e-9
        res[p] = [float(round(x, 9)) for x in c.real]
    return res


def kr_moments(g=KR_G):
    lam = 3 + 3 * g
    return [1.0] + [sum(sum(c * g ** d for d, c in enumerate(cs)) for p, cs in poly_power(k).items()
                        if set(p) <= {"I", "Z"}) / lam ** k for k in range(1, 2 * KR_KMAX)], lam


def kr_bisect(m, K, it=KR_IT):
    import numpy as np
    S = np.array([[m[i + j] for j in range(K)] for i in range(K)])
    H = np.array([[m[i + j + 1] for j in range(K)] for i in range(K)])
    lo, hi, rows = -1.001, m[1], []
    for _ in range(it):
        mid = (lo + hi) / 2
        pd = all(np.linalg.det(H[:k, :k] - mid * S[:k, :k]) > 0 for k in range(1, K + 1))
        rows.append((lo, hi, mid, pd))
        lo, hi = (mid, hi) if pd else (lo, mid)
    return rows, (lo + hi) / 2


def krylov(book):
    s = Sheet(book, "Quantum Krylov", "Quantum Krylov: the ground state from a few powers of H",
              "Measures the moments <psi|H^k|psi> of a start state and finds the lowest energy in the space of "
              "|psi>, H|psi>, H^2|psi>, ...: a small generalized eigenvalue problem, solved here by bisection.")
    wide(s, [get_column_letter(c) for c in range(16, 46)], 8)
    s.heading("What it is for")
    s.para("Krylov methods (Lanczos) are how classical computers find ground states of large matrices: they look "
           "for the best state in the space spanned by |psi>, H|psi>, H^2|psi>, ... Quantum Krylov methods measure "
           "the matrix elements of that space on a quantum computer, then solve a K x K problem classically. "
           "No optimizer and no ansatz: the accuracy grows with K. Here: three spins in a ring, "
           "H = -(Z0Z1 + Z1Z2 + Z2Z0) - g (X0 + X1 + X2), starting from |000>.")
    s.heading("The idea in plain words")
    s.bullets([
        "Scale H by lambda = 3 + 3g so that its energies lie between -1 and 1 (keeps the numbers tame).",
        "The Krylov space of size K: |psi>, H|psi>, ..., H^(K-1)|psi>. Its overlap matrix S and Hamiltonian "
        "matrix H_K hold only moments: S(i,j) = <H^(i+j)>, H_K(i,j) = <H^(i+j+1)>.",
        "Each moment <H^k> is the expectation of H^k, which is again a sum of Pauli strings (the tables at the "
        "right, whose coefficients are formulas in g). One QENERGY call per moment.",
        "The lowest energy E of the space solves H_K v = E S v. Below it, H_K - E S is positive definite (all "
        "its leading minors > 0); the sheet bisects for the point where that stops.",
        "On hardware, real-time evolutions e^(-iHt) usually replace the powers H^k (better conditioned); the "
        "rest is the same."])
    s.heading("Inputs")
    g = s.field("g (field)", KR_G, "more than 0", "0.00")
    bk = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    lam = s.field("lambda = 3 + 3 g", F(f"3+3*{A(g)}", 3 + 3 * KR_G), "", "0.00", inputs=False)
    m, lam_v = kr_moments()
    # the moment tables at the right
    s.put("J3", "Start state and the tables of (H / lambda)^k", BOLD)
    s.put("K4", "ry", MONO)
    s.put("L4", 0)
    s.put("M4", "p0")
    s.put("K5", 0)
    s.put("J4", "|000>: ry by 0 (p0 = 0 below)", NOTE)
    s.put("J5", "p0", NOTE)
    an, par = "$K$4:$M$4", "$K$5"
    tables = {}
    for k in range(1, 2 * KR_KMAX):
        col = get_column_letter(16 + 3 * (k - 1))
        col2 = get_column_letter(17 + 3 * (k - 1))
        s.put(f"{col}3", f"(H / lambda)^{k}", BOLD)
        pp = poly_power(k)
        for i, (p, cs) in enumerate(pp.items()):
            rr = 4 + i
            s.put(f"{col}{rr}", p, MONO)
            poly = "+".join(f"({c!r})*{A(g)}^{d}" for d, c in enumerate(cs) if c != 0) or "0"
            s.put(f"{col2}{rr}", F(f"({poly})/{A(lam)}^{k}", sum(c * KR_G ** d for d, c in enumerate(cs)) / lam_v ** k),
                  fmt="0.000000")
        tables[k] = f"${col}$4:${col2}${3 + len(pp)}"
    s.heading("The moments <000| (H / lambda)^k |000>")
    t0 = s.row
    s.put(f"A{t0}", "k", BOLD)
    s.put(f"B{t0}", "Moment", BOLD)
    s.put(f"A{t0 + 1}", 0, fmt="0")
    s.put(f"B{t0 + 1}", 1, fmt="0.000000")
    for k in range(1, 2 * KR_KMAX):
        rr = t0 + 1 + k
        s.put(f"A{rr}", k, fmt="0")

        def chk(res, k=k):
            assert abs(res - m[k]) < 1e-9, (k, res, m[k])
            return f"Krylov: moment {k}: {res:.6f}" if k in (1, 7) else None
        s.call(f"B{rr}", "QENERGY", [R(tables[k]), R(an), R(par), None, R(A(bk))], chk, fmt="0.000000")
    mom = lambda k: (lambda res: 1.0 if k == 0 else book.result("Quantum Krylov", f"B{t0 + 1 + k}"))
    s.row = t0 + 2 * KR_KMAX + 1
    s.heading("The Krylov matrices (K = 4; smaller K use the top-left corner)")
    s0 = s.row
    s.put(f"A{s0}", "S", BOLD)
    s.put(f"E{s0}", "H_K", BOLD)
    for i in range(KR_KMAX):
        for j in range(KR_KMAX):
            s.put(f"{'ABCD'[j]}{s0 + 1 + i}", F(f"$B${t0 + 1 + i + j}", mom(i + j)), fmt="0.0000")
            s.put(f"{'EFGH'[j]}{s0 + 1 + i}", F(f"$B${t0 + 2 + i + j}", mom(i + j + 1)), fmt="0.0000")
    s.row = s0 + KR_KMAX + 1
    S = lambda k: f"$A${s0 + 1}:${'ABCD'[k - 1]}${s0 + k}"
    Hk = lambda k: f"$E${s0 + 1}:${'EFGH'[k - 1]}${s0 + k}"

    def moments_now():
        return [mom(k)(None) for k in range(2 * KR_KMAX)]
    # bisection tables at the right, below the moment tables
    b0 = 26
    ritz = {}
    for K in range(2, KR_KMAX + 1):
        c0 = 16 + 5 * (K - 2)
        cl = [get_column_letter(c0 + i) for i in range(4)]
        s.put(f"{cl[0]}{b0 - 1}", f"Bisection, K = {K}", BOLD)
        for i, h in enumerate(("low", "high", "middle", "pos. def.")):
            s.put(f"{cl[i]}{b0}", h, BOLD)
        for n in range(KR_IT):
            rr = b0 + 1 + n
            if n == 0:
                s.put(f"{cl[0]}{rr}", -1.001, fmt="0.000000")
                s.put(f"{cl[1]}{rr}", F(f"$B${t0 + 2}", mom(1)), fmt="0.000000")
            else:
                s.put(f"{cl[0]}{rr}", F(f"IF({cl[3]}{rr - 1},{cl[2]}{rr - 1},{cl[0]}{rr - 1})",
                                        lambda res, K=K, n=n: kr_bisect(moments_now(), K)[0][n][0]), fmt="0.000000")
                s.put(f"{cl[1]}{rr}", F(f"IF({cl[3]}{rr - 1},{cl[1]}{rr - 1},{cl[2]}{rr - 1})",
                                        lambda res, K=K, n=n: kr_bisect(moments_now(), K)[0][n][1]), fmt="0.000000")
            s.put(f"{cl[2]}{rr}", F(f"({cl[0]}{rr}+{cl[1]}{rr})/2",
                                    lambda res, K=K, n=n: kr_bisect(moments_now(), K)[0][n][2]), fmt="0.000000")
            minors = ",".join(f"MDETERM({Hk(k)}-{cl[2]}{rr}*{S(k)})>0" for k in range(1, K + 1))
            array(s, f"{cl[3]}{rr}", f"=AND({minors})", lambda res, K=K, n=n: kr_bisect(moments_now(), K)[0][n][3])
        last = b0 + KR_IT
        ritz[K] = f"({cl[0]}{last}+{cl[1]}{last})/2"
    s.heading("Results: the lowest energy for each K")
    r0 = s.row
    for k, h in enumerate(("K", "Lowest energy", "Change from K-1")):
        s.put(f"{'ABC'[k]}{r0}", h, BOLD)
    exact = {1: m[1] * lam_v}
    for K in range(2, KR_KMAX + 1):
        exact[K] = kr_bisect(m, K)[1] * lam_v
    for K in range(1, KR_KMAX + 1):
        rr = r0 + K
        s.put(f"A{rr}", K, fmt="0")
        if K == 1:
            s.put(f"B{rr}", F(f"$B${t0 + 2}*{A(lam)}", lambda res: mom(1)(res) * lam_v), fmt="0.000000")
        else:
            s.put(f"B{rr}", F(f"{ritz[K]}*{A(lam)}", lambda res, K=K: kr_bisect(moments_now(), K)[1] * lam_v),
                  fmt="0.000000")
            s.put(f"C{rr}", F(f"B{rr}-B{rr - 1}", None), fmt="0.000000")
    book.calls[-1]["check"] = (lambda old: (lambda res: (old(res), (
        "Krylov: lowest energy for K = 1..4: " + ", ".join(f"{kr_bisect(moments_now(), K)[1] * lam_v:.4f}"
                                                            if K > 1 else f"{mom(1)(res) * lam_v:.4f}"
                                                            for K in range(1, 5)) + " (exact -4)"))[1]))(
        book.calls[-1]["check"])
    s.row = r0 + KR_KMAX + 1
    s.para("For g = 1 the exact ground energy (diagonalizing the 8 x 8 matrix) is -4. K = 4 is exact for any g: "
           "|000> and the powers of H stay in a 4-dimensional symmetric subspace (ring symmetry).", NOTE)
    curve(s, f"A{s.row + 1}", 1, r0 + 1, r0 + KR_KMAX, [(2, "Krylov")], "Lowest energy against K", "K",
          "Energy", "0.00")
    s.row += 16
    s.tries([
        ("Set g to 0.5.", "Weak field: |000> is close to the ground state, and K = 2 is already within 0.06 of "
         "the exact -3.232."),
        ("Set g to 2.", "Strong field: |000> is far from the ground state (all spins along x). K = 1 gives -3, "
         "K = 4 the exact -6.464."),
        ("Look at the bisection columns.", "Each row halves the interval: 36 rows pin the energy to about "
         "10^-10 of lambda.")])
    s.heading("What to notice")
    s.bullets([
        "Each K adds two moments, so two more measured quantities, and lowers the energy: Krylov spaces are "
        "nested, so the estimate can only improve.",
        "The powers H^k have more and more Pauli terms and the matrix S becomes ill-conditioned as K grows; that "
        "is why practical quantum Krylov methods use time evolutions and regularize S."])
    s.page()
    return s


INTRO = (
    "Quantum computers were first proposed to simulate quantum systems, and chemistry is still their most "
    "promising application. This workbook covers the main families: variational ground states (VQE, ADAPT-VQE), "
    "time evolution (Trotter-Suzuki, qubitization), imaginary time (QITE), thermal states (quantum Metropolis), "
    "excited states (qEOM) and subspace methods (quantum Krylov).",
    "The molecule is hydrogen, H2, in the minimal basis: 4 qubits. Its Hamiltonians were computed with PySCF "
    "(Jordan-Wigner mapping) and are written into the sheets; the exact energies beside them are for comparison. "
    "The other sheets use small spin models where the physics is easier to see.")
LESSONS = (
    ("VQE", "H2's energy curve: UCCSD ansatz at 8 bond lengths", "4", "VQE (Optimization)"),
    ("Trotter-Suzuki", "Time evolution by product formulas: 1st and 2nd order", "3", "-"),
    ("Qubitization", "Energies from the phases of a quantum walk", "6", "Phase estimation (Fundamental)"),
    ("QITE", "Imaginary time evolution with measured rotations", "1", "-"),
    ("Quantum Metropolis", "A Markov chain over entangled eigenstates: the thermal state", "2", "-"),
    ("ADAPT-VQE", "The circuit grown one operator at a time", "4", "VQE"),
    ("qEOM", "Excited states of H2 from the ground state", "4", "VQE"),
    ("Quantum Krylov", "The ground state from moments <H^k>", "3", "-"))
PATH = (
    "Ground states: VQE, then ADAPT-VQE; QITE and Quantum Krylov reach them without an optimizer.",
    "Dynamics: Trotter-Suzuki, then Qubitization.",
    "Beyond the ground state: qEOM (excited states) and Quantum Metropolis (temperature).")


def build(book):
    for f in (vqe_h2, trotter, qubitization, qite, metropolis, adapt, qeom, krylov):
        f(book)
    start_sheet(book, INTRO, LESSONS, PATH)
    glossary_sheet(book, (
        ("Hamiltonian", "The energy operator. For a molecule it is fixed by the nuclei's positions; mapped to qubits "
                        "it becomes a sum of Pauli strings with real coefficients."),
        ("Jordan-Wigner", "A mapping of electrons in orbitals to qubits: qubit j is 1 when spin orbital j is "
                          "occupied; strings of Z keep track of the electrons' sign."),
        ("Hartree-Fock", "The best single configuration of the electrons, each in its own orbital; the start "
                         "state of most quantum chemistry circuits."),
        ("Correlation energy", "The energy Hartree-Fock misses: what VQE, qEOM and the other methods add."),
        ("UCCSD", "Unitary coupled cluster with singles and doubles: rotations that move one or two electrons."),
        ("Hartree (Ha)", "The atomic unit of energy, 27.2 eV. Chemical accuracy is 1.6 mHa (1 kcal/mol)."),
        ("Trotter step", "One round of the exponentials of H's parts; the error falls as the steps get smaller."),
        ("Block encoding", "A unitary circuit whose top-left block is H / lambda."),
        ("Imaginary time", "tau in e^(-tau H): it damps excited states and leaves the ground state."),
        ("Thermal state", "Each eigenstate with probability e^(-E/T) / Z, Z the sum of the weights."),
        ("Detailed balance", "p_i T(i->j) = p_j T(j->i): a Markov chain with it has p as stationary state."),
        ("Krylov space", "The span of |psi>, H|psi>, H^2|psi>, ...: where Lanczos looks for eigenstates."),
        ("Excitation energy", "An excited state's energy minus the ground state's.")))
