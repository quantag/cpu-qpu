# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Quantum algorithms for finance: option pricing by iterative amplitude estimation (IQAE), Monte Carlo
integration, portfolio optimization, risk measures (VaR and CVaR) and Bayesian inference by quantum rejection
sampling."""
import math

from openpyxl.utils import get_column_letter

from .common import (A, BOLD, F, Formula, MONO, NOTE, R, Sheet, TEXT, cry, glossary_sheet, simulate,
                     start_sheet)
from .numerics import dagger as _dagger, mlae_estimate, mlae_grid, plain, val, wide

TITLE = "Quantum algorithms for finance"
FILE = "QNative-finance.xlsx"

S0_3 = "x 0; x 1; x 2; h 2; ccx 0 1 2; h 2; x 0; x 1; x 2"
S0_4 = "x 0; x 1; x 2; x 3; ccx 0 1 4; h 3; ccx 4 2 3; h 3; ccx 0 1 4; x 0; x 1; x 2; x 3"   # qubit 4: helper


# ---------------------------------------------------------------- building blocks
def dagger(rows):
    """the inverse of rows of gates; angle Formulas whose value depends on the add-in's results are negated too"""
    out = []
    for r in _dagger([tuple(F(v.text, 0.0) if isinstance(v, Formula) and callable(v.value) else v for v in r)
                      for r in rows]):
        out.append(r)
    # put the dynamic values back (negated), row by row: _dagger reverses the order
    back = list(reversed(rows))
    fixed = []
    for orig, new in zip(back, out):
        cells = []
        for o, n in zip(orig, new):
            if isinstance(o, Formula) and callable(o.value):
                n = F(n.text, (lambda res, f=o.value: -f(res)))
            cells.append(n)
        fixed.append(tuple(cells) + tuple(new[len(cells):]))
    return fixed


def ucry(thetas, controls, target):
    """A uniformly controlled RY: angle thetas[x] on target when the controls hold x (bit i of x on controls[i]).
    thetas: (cell, value) pairs; gives rows (gate, a, b) with Formula angles (Mottonen's Gray-code circuit)."""
    n = len(controls)
    N = 1 << n
    seq = []
    for j in range(N):
        g1, g2 = j ^ (j >> 1), ((j + 1) % N) ^ (((j + 1) % N) >> 1)
        seq.append((g1 ^ g2).bit_length() - 1)
    rows = []
    for j in range(N):
        mask = 0
        for i in range(j, N):
            mask ^= 1 << seq[i]
        terms, sg = [], []
        for x in range(N):
            sgn = -1 if bin(x & mask).count("1") % 2 else 1
            terms.append(("+" if sgn > 0 else "-") + thetas[x][0])
            sg.append(sgn)
        text = "(" + "".join(terms).lstrip("+") + f")/{N}"
        if any(callable(v) for _, v in thetas):
            value = (lambda res, sg=sg: sum(g * (v(res) if callable(v) else v) for g, (_, v) in zip(sg, thetas)) / N)
        else:
            value = sum(g * v for g, (_, v) in zip(sg, thetas)) / N
        rows.append(("ry", target, F(text, value)))
        rows.append(("cx", controls[seq[j]], target))
    return rows


def q_rows(arows, obj, s0):
    """Grover's operator for amplitude estimation: mark 'obj = 1', then reflect about A|0>"""
    return [(f"z {obj}",)] + dagger(arows) + [(s0,)] + arows


def put_circuit(s, rows, top, cond=None, kcell=None, kval=None, j=None):
    """rows at K..N from row top; with cond, each cell is IF(k >= j, cell, "") (a block that only runs for
    k >= j): kcell holds k, kval(res) gives it. Gives the next free row."""
    r = top
    for row in rows:
        row = tuple(row) + (None,) * (4 - len(row))
        for c, v in zip("KLMN", row[:4]):
            if v is None:
                continue
            fmt = "0.0000" if c == "M" and str(val(row[0])) in ("rx", "ry", "rz") else None
            if cond:
                if isinstance(v, Formula):
                    inner, vv = v.text[1:], v.value
                    if callable(vv):
                        raise ValueError("a conditional cell with a dynamic value")
                elif isinstance(v, str):
                    inner, vv = f'"{v}"', v
                else:
                    inner, vv = repr(v), v
                v = F(f'IF({kcell}>={j},{inner},"")', (lambda res, vv=vv: vv if kval(res) >= j else ""))
            s.put(f"{c}{r}", v, MONO if c == "K" else TEXT, fmt=fmt)
        r += 1
    return r


# ==================================================================== IQAE: pricing a European call option
OP_S0, OP_VOL, OP_R, OP_DAYS, OP_K = 2.0, 0.4, 0.05, 40, 1.9
IQ_SHOTS, IQ_ALPHA, IQ_ROUNDS, IQ_KCAP = 200, 0.05, 5, 4


def lognormal_grid(S0=OP_S0, vol=OP_VOL, r=OP_R, days=OP_DAYS, n=4):
    T = days / 365
    mu = (r - vol ** 2 / 2) * T + math.log(S0)
    sig = vol * math.sqrt(T)
    mean = math.exp(mu + sig ** 2 / 2)
    sd = math.sqrt((math.exp(sig ** 2) - 1) * math.exp(2 * mu + sig ** 2))
    lo, hi = max(0.0, mean - 3 * sd), mean + 3 * sd
    xs = [lo + (hi - lo) * i / (n - 1) for i in range(n)]
    pdf = [math.exp(-(math.log(x) - mu) ** 2 / (2 * sig ** 2)) / (x * sig * math.sqrt(2 * math.pi)) for x in xs]
    tot = sum(pdf)
    return xs, [p / tot for p in pdf], mu, sig, T


def option_model(K=OP_K):
    xs, p, mu, sig, T = lognormal_grid()
    f = [max(x - K, 0) / (xs[-1] - K) for x in xs]
    return xs, p, f, sum(a * b for a, b in zip(p, f)), T


def next_k(k, up, tl, tu, kcap=IQ_KCAP):
    """IQAE's choice of the next k: the largest K = 4k + 2 (k <= kcap) with K >= 2 (4k_prev + 2), K <= pi / width,
    that keeps K theta in one half-plane; else the old k"""
    best, bup = 0, up
    for j in range(1, kcap + 1):
        K = 4 * j + 2
        lo, hi = (K * tl) % (2 * math.pi), (K * tu) % (2 * math.pi)
        ok = K >= 2 * (4 * k + 2) and K <= math.pi / (tu - tl) and lo <= hi and (
            (lo <= math.pi and hi <= math.pi) or (lo >= math.pi and hi >= math.pi))
        if ok:
            best, bup = j, (lo <= math.pi and hi <= math.pi)
    return (best, bup) if best else (k, up)


def iqae_chain(hits, shots=IQ_SHOTS, alpha=IQ_ALPHA, T=IQ_ROUNDS):
    """rounds from the hit counts so far: (k, up, tl, tu) before each round and the interval after it"""
    tl, tu, k, up = 0.0, math.pi / 2, 0, True
    out, hc, nc = [], 0, 0
    for i, h in enumerate(hits + [None]):
        kold = k
        if i:
            k, up = next_k(k, up, tl, tu)
        rec = dict(k=k, up=up, tl0=tl, tu0=tu)
        if h is None:
            out.append(rec)
            break
        hc, nc = (hc + h, nc + shots) if i and k == kold else (h, shots)
        eps = math.sqrt(math.log(2 * T / alpha) / (2 * nc))
        K = 4 * k + 2
        ph = hc / nc
        al, au = max(0.0, ph - eps), min(1.0, ph + eps)
        if up:
            mn, mx = math.acos(1 - 2 * al), math.acos(1 - 2 * au)
        else:
            mn, mx = 2 * math.pi - math.acos(1 - 2 * au), 2 * math.pi - math.acos(1 - 2 * al)
        tl = max(tl, (2 * math.pi * math.floor(K * tl / (2 * math.pi)) + mn) / K)
        tu = min(tu, (2 * math.pi * math.floor(K * tu / (2 * math.pi)) + mx) / K)
        rec.update(tl=tl, tu=tu, ph=ph, h=h, hc=hc, nc=nc)
        out.append(rec)
    return out


def iqae(book):
    s = Sheet(book, "IQAE option pricing", "IQAE: pricing a European call option",
              "Prices an option by amplitude estimation without phase estimation: each round picks how many Grover "
              "steps to run from the interval found so far, and the interval shrinks round by round.")
    wide(s, [get_column_letter(c) for c in range(16, 30)], 8)
    s.heading("What it is for")
    s.para("An option's price is the expected payoff under the risk-neutral distribution, discounted: an average "
           "that banks compute by Monte Carlo, with error 1/sqrt(samples). Amplitude estimation reaches error "
           "1/samples (Woerner and Egger, 2019; Stamatopoulos et al., 2020). Iterative amplitude estimation "
           "(IQAE, Grinko et al., 2021) does it with plain circuits A Q^k and a confidence interval that it "
           "narrows round by round, choosing each k adaptively; it is the variant most used on real hardware.")
    s.heading("The idea in plain words")
    s.bullets([
        "The price at expiry S_T is log-normal. Four price points (2 qubits) with their probabilities, loaded by "
        "rotations: a binary tree of RY.",
        "Payoff max(S - K, 0), scaled to f = 0..1, rotated into qubit 2 (a uniformly controlled RY): "
        "P(qubit 2 = 1) = sum p(x) f(x) = a = sin^2(theta). The price is e^(-rT) (S_max - K) a.",
        "A round: run A Q^k with 200 shots; P(1) = sin^2((2k+1) theta). The hits give an interval for "
        "(4k+2) theta, which IQAE keeps within one half-turn, so it maps back to one interval for theta.",
        "The next k is the largest (up to 4 here, to keep circuits short) whose half-turn the interval still "
        "fits: the right-hand table of each round checks k = 1..4. While k stays the same, the rounds' shots "
        "are pooled, so the interval still narrows. A larger k narrows it about (2k+1) times faster."])
    s.heading("Inputs")
    s0c = s.field("Spot price S0", OP_S0, "", "0.00")
    vol = s.field("Volatility", OP_VOL, "per year", "0.00")
    rr_ = s.field("Interest rate r", OP_R, "per year", "0.00")
    days = s.field("Days to expiry", OP_DAYS, "", "0")
    K = s.field("Strike K", OP_K, "", "0.00")
    alpha = s.field("1 - confidence (alpha)", IQ_ALPHA, "for all rounds together", "0.00")
    sh = s.field("Shots per round", IQ_SHOTS, "", "0")
    bk = s.field("Backend", "exact", "", choices=("exact", "simulator", "ibm", "qdmi"))
    xs, p, f, a_true, Tyr = option_model()
    mu, sig = lognormal_grid()[2:4]
    s.heading("The price grid")
    T_ = f"{A(days)}/365"
    MU = f"(({A(rr_)}-{A(vol)}^2/2)*{T_}+LN({A(s0c)}))"
    SG = f"({A(vol)}*SQRT({T_}))"
    mean = f"EXP({MU}+{SG}^2/2)"
    sd = f"SQRT((EXP({SG}^2)-1)*EXP(2*{MU}+{SG}^2))"
    g0 = s.row
    for k, h in enumerate(("x", "Price S", "Density", "p(x)", "Payoff", "f(x)", "Angle 2 asin(sqrt f)")):
        s.put(f"{'ABCDEFG'[k]}{g0}", h, BOLD)
    lo = f"MAX(0,{mean}-3*{sd})"
    hi = f"({mean}+3*{sd})"
    for x in range(4):
        rr = g0 + 1 + x
        s.put(f"A{rr}", x, fmt="0")
        s.put(f"B{rr}", F(f"{lo}+({hi}-{lo})*A{rr}/3", xs[x]), fmt="0.000")
        dens = math.exp(-(math.log(xs[x]) - mu) ** 2 / (2 * sig ** 2)) / (xs[x] * sig * math.sqrt(2 * math.pi))
        s.put(f"C{rr}", F(f"EXP(0-(LN(B{rr})-{MU})^2/(2*{SG}^2))/(B{rr}*{SG}*SQRT(2*PI()))", dens), fmt="0.000")
        s.put(f"D{rr}", F(f"C{rr}/SUM($C${g0 + 1}:$C${g0 + 4})", p[x]), fmt="0.000")
        s.put(f"E{rr}", F(f"MAX(B{rr}-{A(K)},0)", max(xs[x] - OP_K, 0)), fmt="0.000")
        s.put(f"F{rr}", F(f"E{rr}/MAX($E${g0 + 1}:$E${g0 + 4})", f[x]), fmt="0.000")
        s.put(f"G{rr}", F(f"2*ASIN(SQRT(F{rr}))", 2 * math.asin(math.sqrt(f[x]))), fmt="0.0000")
    s.row = g0 + 5
    P = [f"$D${g0 + 1 + x}" for x in range(4)]
    t1 = F(f"2*ASIN(SQRT({P[2]}+{P[3]}))", 2 * math.asin(math.sqrt(p[2] + p[3])))
    a0v, a1v = 2 * math.asin(math.sqrt(p[1] / (p[0] + p[1]))), 2 * math.asin(math.sqrt(p[3] / (p[2] + p[3])))
    a0 = f"2*ASIN(SQRT({P[1]}/({P[0]}+{P[1]})))"
    a1 = f"2*ASIN(SQRT({P[3]}/({P[2]}+{P[3]})))"
    arows = [("ry", 1, t1), ("ry", 0, F(f"({a0}+{a1})/2", (a0v + a1v) / 2)), ("cx", 1, 0),
             ("ry", 0, F(f"({a0}-{a1})/2", (a0v - a1v) / 2)), ("cx", 1, 0)]
    arows += ucry([(f"$G${g0 + 1 + x}", 2 * math.asin(math.sqrt(f[x]))) for x in range(4)], [0, 1], 2)
    pa = simulate(plain(arows), 3)
    assert abs(sum(pa[4:]) - a_true) < 1e-9, (sum(pa[4:]), a_true)
    disc = math.exp(-OP_R * Tyr)
    scale = xs[-1] - OP_K
    ex = s.field("Exact expected payoff on the grid", F(f"SUMPRODUCT(D{g0 + 1}:D{g0 + 4},E{g0 + 1}:E{g0 + 4})",
                                                         a_true * scale), "what the circuit estimates (times "
                 "S_max - K)", "0.0000", inputs=False)
    s.field("Exact price on the grid", F(f"EXP(-{A(rr_)}*{T_})*{A(ex)}", disc * a_true * scale), "", "0.0000",
                    inputs=False)
    d1 = (math.log(OP_S0 / OP_K) + (OP_R + OP_VOL ** 2 / 2) * Tyr) / (OP_VOL * math.sqrt(Tyr))
    d2 = d1 - OP_VOL * math.sqrt(Tyr)
    nd = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))
    bs = OP_S0 * nd(d1) - OP_K * math.exp(-OP_R * Tyr) * nd(d2)
    D1 = f"((LN({A(s0c)}/{A(K)})+({A(rr_)}+{A(vol)}^2/2)*{T_})/({A(vol)}*SQRT({T_})))"
    s.field("Black-Scholes price", F(f"{A(s0c)}*NORMSDIST({D1})-{A(K)}*EXP(-{A(rr_)}*{T_})*NORMSDIST({D1}-{A(vol)}*"
                                     f"SQRT({T_}))", bs), "the continuous answer: 4 grid points are coarse", "0.0000",
            inputs=False)
    # circuits of the rounds at the right
    qrows = q_rows(arows, 2, S0_3)
    s.put("J3", f"A Q^k for each round: A, then up to {IQ_KCAP} Grover steps Q, each run only when k is large enough",
          BOLD)

    def hits_so_far(i):
        return [sum(book.result(s.name, f"P{rc[j]}")[0]) for j in range(i)]

    def chain_at(i):
        return iqae_chain(hits_so_far(i))
    s.heading("The rounds")
    t0 = s.row
    for k, h in enumerate(("Round", "k", "Half (1 = upper)", "Hits", "Hits for this k", "Shots for this k",
                           "theta low", "theta high")):
        s.put(f"{'ABCDEFGH'[k]}{t0}", h, BOLD)
    rc = {}
    top = 5
    cand_top = 4
    for i in range(IQ_ROUNDS):
        rr = t0 + 1 + i
        s.put(f"A{rr}", i + 1, fmt="0")
        # the k of this round
        if i == 0:
            s.put(f"B{rr}", 0, fmt="0")
            s.put(f"C{rr}", 1, fmt="0")
        else:
            cr = cand_top + (i - 1) * (IQ_KCAP + 3)
            cols = [get_column_letter(c) for c in range(20, 26)]   # T..Y: j, K, low, high, score, upper
            s.put(f"{cols[0]}{cr}", f"Round {i + 1}: k from round {i}'s interval", BOLD)
            for c, h in zip(cols, ("j", "K", "K tl mod 2pi", "K tu mod 2pi", "Valid j", "Upper")):
                s.put(f"{c}{cr + 1}", h, BOLD)
            for j in range(1, IQ_KCAP + 1):
                q = cr + 1 + j
                Kj = 4 * j + 2
                s.put(f"{cols[0]}{q}", j, fmt="0")
                s.put(f"{cols[1]}{q}", Kj, fmt="0")
                s.put(f"{cols[2]}{q}", F(f"MOD({cols[1]}{q}*$G${rr - 1},2*PI())",
                                         lambda res, i=i, Kj=Kj: (Kj * chain_at(i)[i]["tl0"]) % (2 * math.pi)),
                      NOTE, fmt="0.000")
                s.put(f"{cols[3]}{q}", F(f"MOD({cols[1]}{q}*$H${rr - 1},2*PI())",
                                         lambda res, i=i, Kj=Kj: (Kj * chain_at(i)[i]["tu0"]) % (2 * math.pi)),
                      NOTE, fmt="0.000")
                L, H = f"{cols[2]}{q}", f"{cols[3]}{q}"
                ok = (f"AND({cols[1]}{q}>=2*(4*$B${rr - 1}+2),{cols[1]}{q}<=PI()/($H${rr - 1}-$G${rr - 1}),{L}<={H},"
                      f"OR(AND({L}<=PI(),{H}<=PI()),AND({L}>=PI(),{H}>=PI())))")

                def okv(res, i=i, j=j):
                    c = chain_at(i)
                    tl, tu, kp = c[i]["tl0"], c[i]["tu0"], c[i - 1]["k"]
                    K_ = 4 * j + 2
                    lo_, hi_ = (K_ * tl) % (2 * math.pi), (K_ * tu) % (2 * math.pi)
                    return j if (K_ >= 2 * (4 * kp + 2) and K_ <= math.pi / (tu - tl) and lo_ <= hi_ and (
                        (lo_ <= math.pi and hi_ <= math.pi) or (lo_ >= math.pi and hi_ >= math.pi))) else 0
                s.put(f"{cols[4]}{q}", F(f"IF({ok},{cols[0]}{q},0)", okv), NOTE, fmt="0")
                s.put(f"{cols[5]}{q}", F(f"IF(AND({L}<=PI(),{H}<=PI()),1,0)",
                                         lambda res, i=i, Kj=Kj: 1 if ((Kj * chain_at(i)[i]["tl0"]) % (2 * math.pi)
                                                                        <= math.pi and (Kj * chain_at(i)[i]["tu0"]) %
                                                                        (2 * math.pi) <= math.pi) else 0),
                      NOTE, fmt="0")
            sc = f"{cols[4]}{cr + 2}:{cols[4]}{cr + 1 + IQ_KCAP}"
            up = f"{cols[5]}{cr + 2}:{cols[5]}{cr + 1 + IQ_KCAP}"
            s.put(f"B{rr}", F(f"IF(MAX({sc})>0,MAX({sc}),B{rr - 1})", lambda res, i=i: chain_at(i)[i]["k"]), fmt="0")
            s.put(f"C{rr}", F(f"IF(MAX({sc})>0,INDEX({up},MAX({sc})),C{rr - 1})",
                              lambda res, i=i: 1 if chain_at(i)[i]["up"] else 0), fmt="0")
        # the circuit of this round
        kcell = f"$B${rr}"
        s.put(f"J{top}", f"Round {i + 1}: A", NOTE)
        nxt = put_circuit(s, arows, top)
        for j in range(1, IQ_KCAP + 1):
            s.put(f"J{nxt}", f"Q number {j} (runs when k >= {j})", NOTE)
            nxt = put_circuit(s, qrows, nxt, cond=True, kcell=kcell,
                              kval=(lambda res, i=i: chain_at(i)[i]["k"]), j=j)
        rng = f"$K${top}:$N${nxt - 1}"
        top = nxt + 1
        # the run
        orow = 4 + i
        rc[i] = orow
        if i == 0:
            s.put("P2", "Hits per round: outcomes with qubit 2 = 1", BOLD)
            for c, o in zip("PQRS", ("100", "101", "110", "111")):
                s.put(f"{c}3", o, MONO)

        def chk(res, i=i):
            h = sum(res[0])
            c = iqae_chain(hits_so_far(i) + [h])
            last = c[i]
            if i == IQ_ROUNDS - 1:
                lo_, hi_ = math.sin(last["tl"]) ** 2, math.sin(last["tu"]) ** 2
                assert lo_ <= a_true <= hi_, (lo_, hi_, a_true)
                ks = [r_["k"] for r_ in c[:IQ_ROUNDS]]
                return (f"IQAE: k = {ks}; a in [{lo_:.4f}, {hi_:.4f}] (exact {a_true:.4f}); price "
                        f"{disc * scale * (lo_ + hi_) / 2:.4f} (exact {disc * scale * a_true:.4f})")
        s.call(f"P{orow}:S{orow}", "QCOUNTS", [R(rng), R(A(sh)), R(A(bk)), R("$P$3:$S$3")], chk, fmt="0")
        s.put(f"D{rr}", F(f"SUM(P{orow}:S{orow})", lambda res, orow=orow: sum(book.result(s.name, f"P{orow}")[0])),
              fmt="0")
        # the interval after the round
        if i == 0:
            s.put(f"E{rr}", F(f"D{rr}", lambda res, i=i: iqae_chain(hits_so_far(i + 1))[i]["hc"]), fmt="0")
            s.put(f"F{rr}", F(A(sh), IQ_SHOTS), fmt="0")
        else:
            s.put(f"E{rr}", F(f"IF(B{rr}=B{rr - 1},E{rr - 1}+D{rr},D{rr})",
                              lambda res, i=i: iqae_chain(hits_so_far(i + 1))[i]["hc"]), fmt="0")
            s.put(f"F{rr}", F(f"IF(B{rr}=B{rr - 1},F{rr - 1}+{A(sh)},{A(sh)})",
                              lambda res, i=i: iqae_chain(hits_so_far(i + 1))[i]["nc"]), fmt="0")
        Kc = f"(4*B{rr}+2)"
        eps = f"SQRT(LN(2*{IQ_ROUNDS}/{A(alpha)})/(2*F{rr}))"
        al = f"MAX(0,E{rr}/F{rr}-{eps})"
        au = f"MIN(1,E{rr}/F{rr}+{eps})"
        mn = f"IF(C{rr}=1,ACOS(1-2*{al}),2*PI()-ACOS(1-2*{au}))"
        mx = f"IF(C{rr}=1,ACOS(1-2*{au}),2*PI()-ACOS(1-2*{al}))"
        tl_prev = "0" if i == 0 else f"G{rr - 1}"
        tu_prev = "PI()/2" if i == 0 else f"H{rr - 1}"
        s.put(f"G{rr}", F(f"MAX({tl_prev},(2*PI()*INT({Kc}*{tl_prev}/(2*PI()))+{mn})/{Kc})",
                          lambda res, i=i: iqae_chain(hits_so_far(i + 1))[i]["tl"]), fmt="0.00000")
        s.put(f"H{rr}", F(f"MIN({tu_prev},(2*PI()*INT({Kc}*{tu_prev}/(2*PI()))+{mx})/{Kc})",
                          lambda res, i=i: iqae_chain(hits_so_far(i + 1))[i]["tu"]), fmt="0.00000")
    last = t0 + IQ_ROUNDS
    s.row = last + 1
    fin = lambda res: iqae_chain(hits_so_far(IQ_ROUNDS))[IQ_ROUNDS - 1]
    alo = s.field("a: low end", F(f"SIN(G{last})^2", lambda res: math.sin(fin(res)["tl"]) ** 2),
                  f"the last interval, {round((1 - IQ_ALPHA) * 100)}% confidence", "0.0000", inputs=False)
    ahi = s.field("a: high end", F(f"SIN(H{last})^2", lambda res: math.sin(fin(res)["tu"]) ** 2), "", "0.0000",
                  inputs=False)
    est = s.field("Estimate of a", F(f"({A(alo)}+{A(ahi)})/2", lambda res: (math.sin(fin(res)["tl"]) ** 2 +
                                                                          math.sin(fin(res)["tu"]) ** 2) / 2),
                  "the middle of the last interval", "0.0000", inputs=False)
    s.field("Exact a", F(f"{A(ex)}/MAX(E{g0 + 1}:E{g0 + 4})", a_true), "", "0.0000", inputs=False)
    s.field("Option price (IQAE)", F(f"EXP(-{A(rr_)}*{T_})*MAX(E{g0 + 1}:E{g0 + 4})*{A(est)}",
                                     lambda res: disc * scale * (math.sin(fin(res)["tl"]) ** 2 +
                                                                 math.sin(fin(res)["tu"]) ** 2) / 2),
            f"with {round((1 - IQ_ALPHA) * 100)}% confidence within the interval below", "0.0000", inputs=False)
    s.field("Price interval", F(f'TEXT(EXP(-{A(rr_)}*{T_})*MAX(E{g0 + 1}:E{g0 + 4})*{A(alo)},"0.0000")&" to "&TEXT('
                                f'EXP(-{A(rr_)}*{T_})*MAX(E{g0 + 1}:E{g0 + 4})*{A(ahi)},"0.0000")', None), "",
            inputs=False)
    uses = s.field("Uses of A", F(f"{A(sh)}*SUMPRODUCT(2*B{t0 + 1}:B{last}+1)", lambda res: IQ_SHOTS * sum(
        2 * r_["k"] + 1 for r_ in iqae_chain(hits_so_far(IQ_ROUNDS))[:IQ_ROUNDS])),
        "each A Q^k uses A 2k + 1 times", "0", inputs=False)
    s.field("Classical Monte Carlo error with as many samples", F(f"SQRT({A(est)}*(1-{A(est)})/{A(uses)})", None),
            "one standard deviation, for comparison with the half-width of the last interval", "0.0000",
            inputs=False)
    s.tries([
        ("Press F9 a few times.", "Each run draws new shots: k climbs from 0 to 2 as the interval narrows (the "
         "next allowed k, 5, is above the cap of 4), and the last interval holds the exact value at least 95% of the "
         "time."),
        ("Raise the strike to 2.3.", "Fewer price points pay off: a is smaller, the option is cheaper, and the "
         "circuits follow."),
        ("Compare the grid price with Black-Scholes.", "They differ by more than IQAE's error: 4 price points "
         "discretize the distribution coarsely. Real applications use 5 to 10 qubits for the price.")])
    s.heading("What to notice")
    s.bullets([
        "No phase estimation and no extra qubits: only A Q^k, the same circuits as MLAE, chosen adaptively.",
        "The cap of 4 Grover steps keeps the circuits short; without it IQAE would jump to k of 10 or more in "
        "the last rounds, and the interval would be narrower still.",
        "The error budget: the price grid (classical modelling) and the estimation (quantum) are separate "
        "errors. Amplitude estimation only speeds up the second."])
    s.page()
    return s


# ==================================================================== quantum Monte Carlo integration
IN_C0, IN_C1, IN_KS, IN_SHOTS = 0.2, 1.2, (0, 1, 2, 4), 100


def integrand_rows(c0, c1):
    """A: x uniform over the 8 midpoints (i + 0.5) / 8 on qubits 0-2; qubit 3 is 1 with probability
    sin^2(c0 + c1 x). c0, c1: (cell, value)."""
    (r0, v0), (r1, v1) = c0, c1
    rows = [("h 0; h 1; h 2",), ("ry", 3, F(f"2*{r0}+{r1}/8", 2 * v0 + v1 / 8))]
    for b in range(3):
        rows += cry(F(f"{2 ** (b + 1)}*{r1}/8", 2 ** (b + 1) * v1 / 8), b, 3)
    return rows


def integration(book):
    s = Sheet(book, "QMC integration", "Quantum Monte Carlo integration: an integral by amplitude estimation",
              "Computes the integral of f(x) = sin^2(c0 + c1 x) from 0 to 1: a uniform superposition of 8 points "
              "samples x, a rotation encodes f, and maximum-likelihood amplitude estimation reads the average.")
    wide(s, ["P", "Q", "R", "S", "T", "U", "V", "W"], 8)
    s.heading("What it is for")
    s.para("Every price, risk figure and expected value in finance is an integral over the scenarios. With many "
           "risk factors only Monte Carlo is practical, and its error falls like 1/sqrt(N). Quantum Monte Carlo "
           "integration (Montanaro, 2015) estimates the same average with error about 1/N. There are two errors "
           "to keep apart: the grid of points (how the integral is discretized) and the estimation (how well the "
           "average over the grid is measured). The quantum speed-up is in the second.")
    s.heading("The idea in plain words")
    s.bullets([
        "Hadamards on qubits 0-2 give the 8 midpoints x = (i + 0.5) / 8 with equal weight: no loading needed.",
        "Qubit 3 is rotated by 2 (c0 + c1 x), a sum of one rotation per bit of i: P(qubit 3 = 1) is the "
        "average of f over the grid, the midpoint rule.",
        "Amplitude estimation: run A Q^k for k = 0, 1, 2, 4 and find the angle that explains all counts best "
        "(MLAE, as in the Numerical workbook). Qubit 4 helps reflect about |0000> (a three-controlled Z)."])
    s.heading("Inputs")
    c0 = s.field("c0", IN_C0, "f(x) = sin^2(c0 + c1 x)", "0.000")
    c1 = s.field("c1", IN_C1, "", "0.000")
    bk, sh = s.settings(shots=IN_SHOTS)
    grid = sum(math.sin(IN_C0 + IN_C1 * (i + 0.5) / 8) ** 2 for i in range(8)) / 8
    exact = 0.5 - (math.sin(2 * IN_C0 + 2 * IN_C1) - math.sin(2 * IN_C0)) / (4 * IN_C1)
    ex = s.field("Exact integral", F(f"0.5-(SIN(2*{A(c0)}+2*{A(c1)})-SIN(2*{A(c0)}))/(4*{A(c1)})", exact),
                 "by calculus", "0.000000", inputs=False)
    gr = s.field("Midpoint rule on 8 points", F("SUMPRODUCT(SIN(" + A(c0) + "+" + A(c1) +
                                                 "*({0.5,1.5,2.5,3.5,4.5,5.5,6.5,7.5}/8))^2)/8", grid),
                 "what the circuit estimates", "0.000000", inputs=False)
    arows = integrand_rows((A(c0), IN_C0), (A(c1), IN_C1))
    qrows = q_rows(arows, 3, S0_4)
    pa = simulate(plain(arows), 5)
    assert abs(sum(pa[i] for i in range(32) if i >> 3 & 1) - grid) < 1e-9
    s.put("J3", "A Q^k for each k (qubit 3 marks 'good'; qubit 4 helps the reflection)", BOLD)
    top, ranges = 5, []
    th = math.asin(math.sqrt(grid))
    for k in IN_KS:
        s.put(f"J{top}", f"k = {k}: A, then Q {k} times", NOTE)
        nxt = put_circuit(s, arows + qrows * k, top)
        ranges.append(f"$K${top}:$N${nxt - 1}")
        pk = simulate(plain(arows + qrows * k), 5)
        assert abs(sum(pk[i] for i in range(32) if i >> 3 & 1) - math.sin((2 * k + 1) * th) ** 2) < 1e-9, k
        top = nxt + 1
    s.heading("Runs")
    t0 = s.row
    for k, h in enumerate(("k", "Hits (qubit 3 = 1)", "Share", "Theory sin^2((2k+1) theta)")):
        s.put(f"{'ABCD'[k]}{t0}", h, BOLD)
    s.put("P3", "QCOUNTS of each run (outcomes, qubit 4 first, and counts)", BOLD)
    hits = []

    def hit(i):
        return lambda res: sum(c for o, c in book.result(s.name, f"{get_column_letter(16 + 2 * i)}5")
                               if o[-4] == "1")
    for i, k in enumerate(IN_KS):
        rr = t0 + 1 + i
        oc, cc = get_column_letter(16 + 2 * i), get_column_letter(17 + 2 * i)
        s.put(f"{oc}4", f"k = {k}", BOLD)

        def chk(res, k=k, i=i):
            h = sum(c for o, c in res if o[-4] == "1")
            assert abs(h / IN_SHOTS - math.sin((2 * k + 1) * th) ** 2) < 0.15, (k, h)
            if i == len(IN_KS) - 1:
                hs = [hit(j)(None) for j in range(len(IN_KS) - 1)] + [h]
                e = mlae_estimate(hs, [IN_SHOTS] * len(IN_KS), IN_KS)
                assert abs(e - grid) < 0.03, (e, grid)
                return (f"QMC integration: MLAE {e:.4f}, midpoint rule {grid:.4f}, integral {exact:.4f}")
        s.call(f"{oc}5:{cc}20", "QCOUNTS", [R(ranges[i]), R(A(sh)), R(A(bk))], chk, fmt="0")
        for r in range(5, 21):
            s.ws[f"{oc}{r}"].number_format = "@"
        s.put(f"A{rr}", k, fmt="0")
        s.put(f"B{rr}", F(f'SUMIF({oc}5:{oc}20,"*1???",{cc}5:{cc}20)', hit(i)), fmt="0")
        s.put(f"C{rr}", F(f"B{rr}/{A(sh)}", lambda res, i=i: hit(i)(res) / IN_SHOTS), fmt="0.000")
        s.put(f"D{rr}", F(f"SIN((2*A{rr}+1)*ASIN(SQRT({A(gr)})))^2", math.sin((2 * k + 1) * th) ** 2), fmt="0.000")
        hits.append(f"$B${rr}")
    s.row = t0 + len(IN_KS) + 1
    est = mlae_grid(s, hits, [A(sh)] * len(IN_KS), IN_KS, 26, 5)
    s.put("Z3", "MLAE: log-likelihood of theta", BOLD)

    def est_v(res):
        return mlae_estimate([hit(i)(res) for i in range(len(IN_KS))], [IN_SHOTS] * len(IN_KS), IN_KS)
    e1 = s.field("Plain sampling (k = 0 only)", F(f"C{t0 + 1}", lambda res: hit(0)(res) / IN_SHOTS), "", "0.0000",
                 inputs=False)
    e2 = s.field("MLAE estimate", F(est, est_v), "", "0.0000", inputs=False)
    s.field("Grid error (midpoint rule - integral)", F(f"{A(gr)}-{A(ex)}", grid - exact), "classical: more points "
            "(qubits) shrink it", "0.0000", inputs=False)
    s.field("Estimation error of MLAE", F(f"{A(e2)}-{A(gr)}", lambda res: est_v(res) - grid), "", "0.0000",
            inputs=False)
    s.field("Estimation error of plain sampling", F(f"{A(e1)}-{A(gr)}", lambda res: hit(0)(res) / IN_SHOTS - grid),
            "", "0.0000", inputs=False)
    s.tries([
        ("Press F9 a few times.", "Plain sampling with 100 shots wanders by about 0.05; MLAE's estimate stays "
         "within about 0.01 of the midpoint rule."),
        ("Set c1 to 3.", "f oscillates faster: the 8-point grid misses more, the grid error grows; the "
         "estimation error does not care."),
        ("Set c1 to 0.", "f is constant, every grid is exact, and the integral is sin^2(c0).")])
    s.heading("What to notice")
    s.bullets([
        "The circuit never lists the 8 points: n qubits hold 2^n of them at the cost of n Hadamards. In many "
        "dimensions this is where classical grids fail and Monte Carlo (classical or quantum) is the only option.",
        "Uses of A: 100 x (1 + 3 + 5 + 9) = 1800 for MLAE; plain sampling with as many samples would have an error "
        "of about 0.011, MLAE's is several times smaller and shrinks faster as k grows."])
    s.page()
    return s


# ==================================================================== portfolio optimization
PF_NAMES = ("Tech", "Energy", "Health", "Bonds")
PF_MU = (0.12, 0.08, 0.10, 0.05)
PF_COV = ((0.040, 0.006, 0.010, -0.006),
          (0.006, 0.030, 0.004, 0.000),
          (0.010, 0.004, 0.020, 0.001),
          (-0.006, 0.000, 0.001, 0.005))
PF_B, PF_P, PF_QS, PF_LAYERS = 2, 1.0, (0.0, 0.5, 1.5, 2.0, 6.0), 3


def pf_cost(x, q, mu=PF_MU, cov=PF_COV, B=PF_B, P=PF_P):
    ret = sum(mu[i] for i in range(4) if x >> i & 1)
    risk = sum(cov[i][j] for i in range(4) for j in range(4) if x >> i & 1 and x >> j & 1)
    n = bin(x).count("1")
    return q * risk - ret + P * (n - B) ** 2, ret, risk


def portfolio(book):
    s = Sheet(book, "Portfolio optimization", "Quantum portfolio optimization: return against risk",
              "Chooses 2 of 4 assets to maximize return minus risk aversion times risk (Markowitz), written as a "
              "QUBO and solved by QAOA for five levels of risk aversion: the efficient choices.")
    s.heading("What it is for")
    s.para("Markowitz's mean-variance portfolio: maximize expected return while keeping the variance (risk) low. "
           "With whole lots, a fixed number of assets or transaction costs the problem becomes combinatorial: a "
           "choice among 2^n portfolios. Written as a QUBO (a cost of yes/no bits) it is a natural candidate for "
           "QAOA and quantum annealers (Barkoutsos et al., 2020; Brandhofer et al., 2022).")
    s.heading("The idea in plain words")
    s.bullets([
        "One bit per asset: held or not. Return mu . x; risk x . Sigma . x (the covariance matrix).",
        "Cost: q x . Sigma . x - mu . x + P (number held - 2)^2. q is the risk aversion; the penalty P forces "
        "exactly two assets.",
        "Expanded, the cost is a QUBO: one row per asset (q Sigma_ii - mu_i - 3P) and one per pair "
        "(2 q Sigma_ij + 2P). The five tables at the right are the rows for five values of q.",
        "QAOA (3 layers) returns the cheapest bits it found; the brute-force table below checks all 16."])
    s.heading("Inputs: assets")
    a0 = s.row
    s.table("A", a0, ("Asset", "Return", "Cov: Tech", "Cov: Energy", "Cov: Health", "Cov: Bonds"), [])
    for i in range(4):
        rr = a0 + 1 + i
        s.put(f"A{rr}", PF_NAMES[i], BOLD)
        s.inp(f"B{rr}", PF_MU[i], "0.000")
        for j in range(4):
            if j >= i:
                s.inp(f"{'CDEF'[j]}{rr}", PF_COV[i][j], "0.000")
            else:
                s.put(f"{'CDEF'[j]}{rr}", F(f"{'CDEF'[i]}{a0 + 1 + j}", PF_COV[i][j]), NOTE, fmt="0.000")
    s.row = a0 + 5
    s.para("Edit the upper triangle of the covariance matrix; the lower half copies it.", NOTE)
    pen = s.field("Penalty P", PF_P, "must outweigh any gain from holding 1 or 3 assets", "0.00")
    layers = s.field("QAOA layers", PF_LAYERS, "", "0", choices=range(1, 9))
    bk, sh = s.settings()
    mu = [f"$B${a0 + 1 + i}" for i in range(4)]
    cv = [[f"${'CDEF'[j]}${a0 + 1 + i}" for j in range(4)] for i in range(4)]
    # brute force
    s.heading("All 16 portfolios (cost for each risk aversion q)")
    b0 = s.row
    s.put(f"A{b0}", "Bits", BOLD)
    s.put(f"B{b0}", "Return", BOLD)
    s.put(f"C{b0}", "Risk", BOLD)
    qcells = []
    for m, q in enumerate(PF_QS):
        s.put(f"{'DEFGH'[m]}{b0 - 1}", q, BOLD, fmt="0.0")
        s.put(f"{'DEFGH'[m]}{b0}", f"cost, q = {q:g}", BOLD)
        qcells.append(f"${'DEFGH'[m]}${b0 - 1}")
    s.put(f"C{b0 - 1}", "q =", BOLD)
    for x in range(16):
        rr = b0 + 1 + x
        bits = format(x, "04b")
        s.put(f"A{rr}", bits, MONO)
        held = lambda i: f'MID($A{rr},{4 - i},1)="1"'
        ret = "+".join(f"IF({held(i)},{mu[i]},0)" for i in range(4))
        risk = "+".join(f"IF(AND({held(i)},{held(j)}),{cv[i][j]},0)" for i in range(4) for j in range(4))
        c, rt, rk = pf_cost(x, 0)
        s.put(f"B{rr}", F(ret, rt), fmt="0.000")
        s.put(f"C{rr}", F(risk, rk), fmt="0.0000")
        n = "+".join(f"IF({held(i)},1,0)" for i in range(4))
        for m, q in enumerate(PF_QS):
            s.put(f"{'DEFGH'[m]}{rr}", F(f"{qcells[m]}*C{rr}-B{rr}+{A(pen)}*({n}-{PF_B})^2", pf_cost(x, q)[0]),
                  fmt="0.0000")
    s.row = b0 + 17
    # QUBO tables and QAOA
    s.put("J3", "QUBO rows for each q: bit i, bit j, weight", BOLD)
    s.heading("QAOA for each risk aversion")
    r0 = s.row
    for k, h in enumerate(("q", "QAOA bits", "Assets", "Return", "Risk", "Best (brute force)", "Same?")):
        s.put(f"{'ABCDEFG'[k]}{r0}", h, BOLD)
    for m, q in enumerate(PF_QS):
        col = 10 + 4 * m                                   # J, N, R, V, Z
        cj, ck, cl = (get_column_letter(col + d) for d in range(3))
        s.put(f"{cj}4", f"q = {q:g}", BOLD)
        r = 5
        for i in range(4):
            s.put(f"{cj}{r}", i, fmt="0")
            s.put(f"{ck}{r}", i, fmt="0")
            w = q * PF_COV[i][i] - PF_MU[i] + PF_P * (1 - 2 * PF_B)
            s.put(f"{cl}{r}", F(f"{qcells[m]}*{cv[i][i]}-{mu[i]}+{A(pen)}*(1-2*{PF_B})", w), fmt="0.0000")
            r += 1
        for i in range(4):
            for j in range(i + 1, 4):
                s.put(f"{cj}{r}", i, fmt="0")
                s.put(f"{ck}{r}", j, fmt="0")
                w = 2 * q * PF_COV[i][j] + 2 * PF_P
                s.put(f"{cl}{r}", F(f"2*{qcells[m]}*{cv[i][j]}+2*{A(pen)}", w), fmt="0.0000")
                r += 1
        cost = f"${cj}$5:${cl}${r - 1}"
        rr = r0 + 1 + m
        best = min(range(16), key=lambda x: pf_cost(x, q)[0])

        def chk(res, q=q, best=best):
            x = int(res[0][0], 2)
            assert x == best, (q, res, best)
            c, rt, rk = pf_cost(x, q)
            return f"Portfolio: q = {q:g}: QAOA holds {format(x, '04b')} (return {rt:.3f}, risk {rk:.4f}), the optimum"
        s.put(f"A{rr}", F(qcells[m], q), fmt="0.0")
        hc = get_column_letter(col)
        s.call(f"{hc}16:{get_column_letter(col + 3)}16", "QAOA", [R(cost), R(A(layers)), R(A(sh)), R(A(bk))], chk)
        s.put(f"{hc}15", "QAOA result", BOLD)
        bits = lambda res, m=m: book.result(s.name, f"{get_column_letter(10 + 4 * m)}16")[0][0]
        s.put(f"B{rr}", F(f"{hc}16", bits), MONO)
        s.ws[f"{hc}16"].number_format = "@"
        names = "&".join(f'IF(MID(B{rr},{4 - i},1)="1","{PF_NAMES[i]} ","")' for i in range(4))
        s.put(f"C{rr}", F(names, lambda res, m=m: "".join(PF_NAMES[i] + " " for i in range(4)
                                                          if int(bits(res, m), 2) >> i & 1)))
        s.put(f"D{rr}", F(f"INDEX($B${b0 + 1}:$B${b0 + 16},BIN2DEC(B{rr})+1)",
                          lambda res, m=m: pf_cost(int(bits(res, m), 2), 0)[1]), fmt="0.000")
        s.put(f"E{rr}", F(f"INDEX($C${b0 + 1}:$C${b0 + 16},BIN2DEC(B{rr})+1)",
                          lambda res, m=m: pf_cost(int(bits(res, m), 2), 0)[2]), fmt="0.0000")
        colq = "DEFGH"[m]
        s.put(f"F{rr}", F(f"INDEX($A${b0 + 1}:$A${b0 + 16},MATCH(MIN(${colq}${b0 + 1}:${colq}${b0 + 16}),"
                          f"${colq}${b0 + 1}:${colq}${b0 + 16},0))", format(best, "04b")), MONO)
        s.put(f"G{rr}", F(f'IF(B{rr}=F{rr},"yes","no")', lambda res, m=m, best=best: "yes" if int(bits(res, m), 2)
                          == best else "no"))
    s.row = r0 + len(PF_QS) + 1
    curve(s, f"A{s.row + 1}", 1, r0 + 1, r0 + len(PF_QS), [(4, "Return"), (5, "Risk (variance)")],
          "The chosen portfolio against risk aversion", "Risk aversion q", "Return, risk", "0.00")
    s.row += 16
    s.tries([
        ("Raise the return of Bonds to 0.11.", "Even without risk aversion (q = 0) Tech and Bonds (0.23) now "
         "beat Tech and Health (0.22)."),
        ("Set the penalty P to 0.01.", "Too weak: for small q the cheapest bits break the rule (all four "
         "assets), and QAOA finds those."),
        ("Set the covariance of Tech and Bonds to 0.006.", "Bonds no longer hedge Tech: the pair Tech + Bonds "
         "drops out, and the choice jumps from Tech + Health straight to Health + Bonds.")])
    s.heading("What to notice")
    s.bullets([
        "As q grows the choice moves from the highest-return pair to the lowest-risk pair: the efficient "
        "frontier, sampled by the bits.",
        "Four assets are trivial classically (16 portfolios); the QUBO and the circuit are the same for 400 "
        "assets, where enumeration is impossible and QAOA or annealing are heuristics to compare with "
        "classical solvers."])
    s.page()
    return s


def curve(s, anchor, xcol, r0, r1, series, title, x, y, fmt="0.00"):
    from .chemistry import curve as _c
    return _c(s, anchor, xcol, r0, r1, series, title, x, y, fmt)


# ==================================================================== risk analysis: VaR and CVaR
RK_P, RK_ALPHA, RK_KS, RK_SHOTS = (0.3, 0.2, 0.02), 0.95, (0, 1, 2), 100
RK_STEPS = 3


def rk_dist(p=RK_P):
    return [(p[0] if x & 1 else 1 - p[0]) * (p[1] if x & 2 else 1 - p[1]) * (p[2] if x & 4 else 1 - p[2])
            for x in range(8)]


def risk(book):
    s = Sheet(book, "Risk VaR CVaR", "Quantum risk analysis: value at risk and conditional value at risk",
              "Finds the 95% value at risk of a small credit portfolio by bisection, each step estimating a "
              "probability P(loss <= l) by amplitude estimation; then the conditional value at risk from two more "
              "estimates.")
    wide(s, [get_column_letter(c) for c in range(16, 46)], 7)
    s.heading("What it is for")
    s.para("Banks must hold capital against rare large losses. The value at risk VaR(95%) is the loss that is "
           "not exceeded with 95% probability; the conditional value at risk CVaR is the average loss beyond it. "
           "Both are tail statistics of a loss distribution, usually estimated by Monte Carlo with very many "
           "samples. Woerner and Egger (2019) estimate them with amplitude estimation: a quadratic saving in "
           "samples for the same precision.")
    s.heading("The idea in plain words")
    s.bullets([
        "Three loans of 1, 2 and 4 (million) default independently with probabilities p1, p2, p3. A qubit per "
        "loan is 1 with its default probability (one RY each), so the three bits ARE the loss: 0 to 7.",
        "A 'comparator' rotates qubit 3 to 1 exactly when the loss is <= l: a uniformly controlled RY with "
        "angle pi for those losses, 0 for the others. Then P(qubit 3 = 1) = P(loss <= l), the CDF.",
        "Amplitude estimation (MLAE with k = 0, 1, 2) estimates that probability. Bisection over l = 0..7 needs "
        "3 such estimates to find the smallest l with CDF >= 95%: the VaR.",
        "CVaR = E[loss | loss >= VaR]: estimate the tail probability, and the tail's loss with the angles "
        "2 asin(sqrt(loss / 7)) for losses >= VaR, then divide."])
    s.heading("Inputs")
    pc = [s.field(f"Default probability, loan {i + 1} (loss {2 ** i})", RK_P[i], "", "0.00") for i in range(3)]
    al = s.field("Confidence level", RK_ALPHA, "", "0.00")
    bk, sh = s.settings(shots=RK_SHOTS)
    P = rk_dist()
    s.heading("The loss distribution (exact, for comparison)")
    d0 = s.row
    for k, h in enumerate(("Loss", "Probability", "CDF P(loss <= l)")):
        s.put(f"{'ABC'[k]}{d0}", h, BOLD)
    cum = 0
    for x in range(8):
        rr = d0 + 1 + x
        cum += P[x]
        s.put(f"A{rr}", x, fmt="0")
        terms = "*".join(f"IF(MOD(INT(A{rr}/{2 ** i}),2)=1,{A(pc[i])},1-{A(pc[i])})" for i in range(3))
        s.put(f"B{rr}", F(terms, P[x]), fmt="0.0000")
        s.put(f"C{rr}", F(f"SUM($B${d0 + 1}:B{rr})", cum), fmt="0.0000")
    s.row = d0 + 9
    var_ex = next(x for x in range(8) if sum(P[:x + 1]) >= RK_ALPHA - 1e-12)
    tail_ex = sum(P[x] for x in range(var_ex, 8))
    cvar_ex = sum(P[x] * x for x in range(var_ex, 8)) / tail_ex
    vex = s.field("Exact VaR", F(f'INDEX(A{d0 + 1}:A{d0 + 8},MATCH(TRUE,INDEX(C{d0 + 1}:C{d0 + 8}>={A(al)}-1E-12,0),0))',
                                 var_ex), "the smallest loss whose CDF reaches the level", "0", inputs=False)
    s.field("Exact CVaR", F(f"SUMPRODUCT((A{d0 + 1}:A{d0 + 8}>={A(vex)})*A{d0 + 1}:A{d0 + 8},B{d0 + 1}:B{d0 + 8})/"
                            f"SUMPRODUCT((A{d0 + 1}:A{d0 + 8}>={A(vex)})*B{d0 + 1}:B{d0 + 8})", cvar_ex),
            "the average loss from the VaR up", "0.000", inputs=False)
    load = [("ry", i, F(f"2*ASIN(SQRT({A(pc[i])}))", 2 * math.asin(math.sqrt(RK_P[i])))) for i in range(3)]
    stages = [f"CDF step {i + 1}" for i in range(RK_STEPS)] + ["Tail probability", "Tail loss / 7"]
    s.put("J3", "Each estimate: A (the losses, then the comparator or payoff into qubit 3), then A Q^k, k = 0, 1, 2",
          BOLD)
    s.put("P3", "QCOUNTS of each run (outcomes, qubit 4 first, and counts)", BOLD)
    s.put("P22", "Angles of qubit 3 for each loss, per estimate", BOLD)
    s.put("P40", "MLAE log-likelihoods", BOLD)

    def hits(st, j):
        c = get_column_letter(16 + 2 * (len(RK_KS) * st + j))
        return lambda res: sum(cnt for o, cnt in book.result(s.name, f"{c}5") if o[-4] == "1")

    def est(st):
        return lambda res: mlae_estimate([hits(st, j)(res) for j in range(len(RK_KS))], [RK_SHOTS] * len(RK_KS),
                                         RK_KS)

    def bisect(upto):
        lo, hi, rows = 0, 7, []
        for i in range(upto):
            mid = (lo + hi) // 2
            c = est(i)(None)
            rows.append((lo, hi, mid, c))
            lo, hi = (lo, mid) if c >= RK_ALPHA else (mid + 1, hi)
        return rows, lo, hi

    def thetas(st, res):
        if st < RK_STEPS:
            mid = (bisect(st)[1] + bisect(st)[2]) // 2
            return [math.pi if x <= mid else 0.0 for x in range(8)]
        v = bisect(RK_STEPS)[1]
        if st == RK_STEPS:
            return [math.pi if x >= v else 0.0 for x in range(8)]
        return [2 * math.asin(math.sqrt(x / 7)) if x >= v else 0.0 for x in range(8)]
    s.heading("Bisection for the VaR")
    b0 = s.row
    for k, h in enumerate(("Step", "Low", "High", "Middle l", "Hits k=0", "k=1", "k=2", "P(loss <= l)")):
        s.put(f"{'ABCDEFGH'[k]}{b0}", h, BOLD)
    t1 = b0 + RK_STEPS + 5
    top = 5
    for st, name in enumerate(stages):
        tc = get_column_letter(16 + 2 * st)
        s.put(f"{tc}23", name, NOTE)
        if st < RK_STEPS:
            rr = b0 + 1 + st
            s.put(f"A{rr}", st + 1, fmt="0")
            if st == 0:
                s.put(f"B{rr}", 0, fmt="0")
                s.put(f"C{rr}", 7, fmt="0")
            else:
                s.put(f"B{rr}", F(f"IF(H{rr - 1}>={A(al)},B{rr - 1},D{rr - 1}+1)", lambda res, st=st: bisect(st)[1]),
                      fmt="0")
                s.put(f"C{rr}", F(f"IF(H{rr - 1}>={A(al)},D{rr - 1},C{rr - 1})", lambda res, st=st: bisect(st)[2]),
                      fmt="0")
            s.put(f"D{rr}", F(f"INT((B{rr}+C{rr})/2)", lambda res, st=st: (bisect(st)[1] + bisect(st)[2]) // 2),
                  fmt="0")
            cond = lambda x, rr=rr: (f"IF({x}<=$D${rr},PI(),0)")
            hit_row = rr
        else:
            rr = t1 + (st - RK_STEPS)
            hit_row = rr
            if st == RK_STEPS:
                cond = lambda x: f"IF({x}>=$B${b0 + RK_STEPS + 1},PI(),0)"
            else:
                cond = lambda x: f"IF({x}>=$B${b0 + RK_STEPS + 1},2*ASIN(SQRT({x}/7)),0)"
        th_cells = []
        for x in range(8):
            ref = f"${tc}${24 + x}"
            s.put(f"{tc}{24 + x}", F(cond(x), lambda res, st=st, x=x: thetas(st, res)[x]), NOTE, fmt="0.000")
            th_cells.append((ref, (lambda res, st=st, x=x: thetas(st, res)[x])))
        arows = load + ucry(th_cells, [0, 1, 2], 3)
        qrows = q_rows(arows, 3, S0_4)
        hit_cells = []
        for j, k in enumerate(RK_KS):
            s.put(f"J{top}", f"{name}: k = {k}", NOTE)
            nxt = put_circuit(s, arows + qrows * k, top)
            rng = f"$K${top}:$N${nxt - 1}"
            top = nxt + 1
            oc = get_column_letter(16 + 2 * (len(RK_KS) * st + j))
            cc = get_column_letter(17 + 2 * (len(RK_KS) * st + j))
            s.put(f"{oc}4", f"{name[:10]} k={k}", NOTE)

            def chk(res, st=st, j=j, k=k):
                th = thetas(st, None)
                p_ = rk_dist()
                a = sum(p_[x] * math.sin(th[x] / 2) ** 2 for x in range(8))
                want = math.sin((2 * k + 1) * math.asin(math.sqrt(a))) ** 2
                got = sum(c for o, c in res if o[-4] == "1") / RK_SHOTS
                assert abs(got - want) < 0.2, (st, k, got, want)
                if st == len(stages) - 1 and j == len(RK_KS) - 1:
                    rows, lo, hi = bisect(RK_STEPS)
                    m_, t_ = est(RK_STEPS)(None), est(RK_STEPS + 1)(None)
                    assert lo == var_ex, (rows, var_ex)
                    cv = 7 * t_ / m_
                    assert abs(cv - cvar_ex) < 0.5, (cv, cvar_ex)
                    return (f"Risk: CDF estimates {[round(r_[3], 3) for r_ in rows]} at l = {[r_[2] for r_ in rows]}: "
                            f"VaR = {lo} (exact {var_ex}); CVaR {cv:.3f} (exact {cvar_ex:.3f})")
            s.call(f"{oc}5:{cc}20", "QCOUNTS", [R(rng), R(A(sh)), R(A(bk))], chk, fmt="0")
            for r in range(5, 21):
                s.ws[f"{oc}{r}"].number_format = "@"
            s.put(f"{'EFG'[j]}{hit_row}", F(f'SUMIF({oc}5:{oc}20,"*1???",{cc}5:{cc}20)', hits(st, j)), fmt="0")
            hit_cells.append(f"${'EFG'[j]}${hit_row}")
        e = mlae_grid(s, hit_cells, [A(sh)] * len(RK_KS), RK_KS, 16 + 3 * st, 42)
        s.put(f"H{hit_row}", F(e, est(st)), fmt="0.0000")
    vr = b0 + RK_STEPS + 1
    s.put(f"A{vr}", "After the steps", BOLD)
    s.put(f"B{vr}", F(f"IF(H{vr - 1}>={A(al)},B{vr - 1},D{vr - 1}+1)", lambda res: bisect(RK_STEPS)[1]), fmt="0")
    s.put(f"C{vr}", F(f"IF(H{vr - 1}>={A(al)},D{vr - 1},C{vr - 1})", lambda res: bisect(RK_STEPS)[2]), fmt="0")
    s.put(f"D{vr}", "= the VaR", NOTE)
    s.row = vr + 1
    s.heading("The tail: CVaR")
    for k, h in enumerate(("Estimate", "", "", "", "Hits k=0", "k=1", "k=2", "MLAE")):
        if h:
            s.put(f"{'ABCDEFGH'[k]}{t1 - 1}", h, BOLD)
    s.put(f"A{t1}", "P(loss >= VaR)", BOLD)
    s.put(f"A{t1 + 1}", "E[loss; loss >= VaR] / 7", BOLD)
    s.row = t1 + 2
    s.field("VaR (quantum)", F(f"B{vr}", lambda res: bisect(RK_STEPS)[1]), "", "0", inputs=False)
    s.field("CVaR (quantum)", F(f"7*H{t1 + 1}/H{t1}", lambda res: 7 * est(RK_STEPS + 1)(res) / est(RK_STEPS)(res)),
            "7 x tail loss / tail probability", "0.000", inputs=False)
    s.tries([
        ("Press F9 a few times.", "The CDF estimates move by about 0.01; the bisection still lands on VaR = 3. "
         "CVaR, a ratio of two small numbers, moves more: tails are hard to estimate."),
        ("Set the confidence level to 0.9.", "The CDF passes 0.9 at loss 2: VaR = 2, and CVaR falls."),
        ("Raise the default probability of loan 3 to 0.1.", "The big loss (4) becomes likely: VaR jumps to 4 and "
         "CVaR to 4.7.")])
    s.heading("What to notice")
    s.bullets([
        "Bisection needs only log2(8) = 3 CDF estimates; each is an amplitude estimation, so the quadratic saving "
        "applies to every step.",
        "Correlated defaults (a common economic factor) are loaded with one more register and controlled "
        "rotations (Egger et al., 2021); the comparator and the estimation stay the same."])
    s.page()
    return s


# ==================================================================== Bayesian inference by quantum rejection sampling
BY_PR = 0.3                                   # P(bear market)
BY_S = (0.3, 0.8)                             # P(stock falls | bull), P(stock falls | bear)
BY_B = (0.4, 0.7)                             # P(bonds rise | bull), P(bonds rise | bear)
BY_K, BY_KMAX, BY_SHOTS = 1, 3, 1000


def by_model(pr=BY_PR, ps=BY_S, pb=BY_B):
    joint = {}
    for x in range(8):
        r, st, b = x & 1, x >> 1 & 1, x >> 2 & 1
        joint[x] = (pr if r else 1 - pr) * (ps[r] if st else 1 - ps[r]) * (pb[r] if b else 1 - pb[r])
    pe = joint[6] + joint[7]
    return joint, pe, joint[7] / pe


def bayes(book):
    s = Sheet(book, "Bayesian inference", "Quantum Bayesian inference: rejection sampling with amplification",
              "Samples a small Bayesian network of markets, keeps only the samples that match the evidence, and "
              "uses amplitude amplification to make matching samples far more frequent: the posterior with fewer "
              "runs.")
    s.heading("What it is for")
    s.para("Bayesian networks model how hidden causes (a market regime) drive what we observe (stocks, bonds). "
           "Inference asks: given what we saw, how likely is each cause? Rejection sampling draws from the "
           "network and throws away samples that disagree with the evidence; when the evidence is unlikely, "
           "almost everything is thrown away. Quantum rejection sampling (Low, Yoder and Chuang, 2014) prepares "
           "all samples in superposition and amplifies the ones that agree: the cost falls from 1/P(evidence) to "
           "about 1/sqrt(P(evidence)) per accepted sample.")
    s.heading("The idea in plain words")
    s.bullets([
        "Qubit 0: the regime, 1 = bear market. Qubit 1: the stock falls. Qubit 2: bonds rise. Each is an RY, "
        "the last two controlled by the regime (uniformly controlled RY): A prepares the whole joint distribution.",
        "Evidence: the stock fell AND bonds rose (qubits 1 and 2 both 1). The oracle flips the sign of those "
        "states (cz 1 2).",
        "Grover's step: oracle, then reflect about A|0> (A^-1, reflect about |000>, A). After k steps the "
        "evidence has probability sin^2((2k+1) theta), sin^2 theta = P(evidence). The ratio between regimes "
        "inside the evidence does not change: the posterior is untouched.",
        "Measure, keep the shots with the evidence, and count bear among them: the posterior P(bear | evidence)."])
    s.heading("Inputs")
    pr = s.field("P(bear market)", BY_PR, "", "0.00")
    s1 = s.field("P(stock falls | bull)", BY_S[0], "", "0.00")
    s2 = s.field("P(stock falls | bear)", BY_S[1], "", "0.00")
    b1 = s.field("P(bonds rise | bull)", BY_B[0], "", "0.00")
    b2 = s.field("P(bonds rise | bear)", BY_B[1], "", "0.00")
    kc = s.field("Grover steps k", BY_K, f"0 to {BY_KMAX}; 0 is classical rejection sampling", "0",
                 choices=range(BY_KMAX + 1))
    bk, sh = s.settings(shots=BY_SHOTS)
    joint, pe, post = by_model()
    th = math.asin(math.sqrt(pe))
    ang = lambda c, v: F(f"2*ASIN(SQRT({A(c)}))", 2 * math.asin(math.sqrt(v)))
    arows = [("ry", 0, ang(pr, BY_PR))]
    arows += ucry([(f"2*ASIN(SQRT({A(s1)}))", 2 * math.asin(math.sqrt(BY_S[0]))),
                   (f"2*ASIN(SQRT({A(s2)}))", 2 * math.asin(math.sqrt(BY_S[1])))], [0], 1)
    arows += ucry([(f"2*ASIN(SQRT({A(b1)}))", 2 * math.asin(math.sqrt(BY_B[0]))),
                   (f"2*ASIN(SQRT({A(b2)}))", 2 * math.asin(math.sqrt(BY_B[1])))], [0], 2)
    pa = simulate(plain(arows), 3)
    assert all(abs(pa[x] - joint[x]) < 1e-9 for x in range(8))
    qrows = [("cz 1 2",)] + dagger(arows) + [(S0_3,)] + arows
    s.put("J3", "The circuits: A alone (classical sampling), and A then k Grover steps", BOLD)
    s.put("J5", "Run 1: A alone", NOTE)
    nxt = put_circuit(s, arows, 5)
    r1 = f"$K$5:$N${nxt - 1}"
    top = nxt + 1
    s.put(f"J{top}", "Run 2: A", NOTE)
    nxt = put_circuit(s, arows, top)
    for j in range(1, BY_KMAX + 1):
        s.put(f"J{nxt}", f"Grover step {j} (runs when k >= {j})", NOTE)
        nxt = put_circuit(s, qrows, nxt, cond=True, kcell=A(kc), kval=lambda res: BY_K, j=j)
    r2 = f"$K${top}:$N${nxt - 1}"
    for kk in range(BY_KMAX + 1):
        p_ = simulate(plain(arows + qrows * kk), 3)
        assert abs(p_[6] + p_[7] - math.sin((2 * kk + 1) * th) ** 2) < 1e-9
        assert abs(p_[7] / (p_[6] + p_[7]) - post) < 1e-9
    s.heading("The joint distribution (exact) and the two runs")
    t0 = s.row
    for k, h in enumerate(("Outcome", "Regime", "Stock", "Bonds", "Exact p", "Run 1 (k = 0)", "Run 2 (k steps)",
                           "Evidence?")):
        s.put(f"{'ABCDEFGH'[k]}{t0}", h, BOLD)
    outs = [format(x, "03b") for x in range(8)]
    s.put("P3", "Outcomes", BOLD)
    for x in range(8):
        s.put(f"{get_column_letter(16 + x)}4", outs[x], MONO)
    p1 = [simulate(plain(arows), 3)[x] for x in range(8)]
    pk = simulate(plain(arows + qrows * BY_K), 3)

    def chk(run):
        def f(res):
            got = res[0]
            tot = sum(got)
            want = p1 if run == 1 else pk
            assert all(abs(g / tot - w) < 0.06 for g, w in zip(got, want)), (run, got)
            if run == 2:
                post_ = got[7] / (got[6] + got[7])
                acc1 = sum(book.result(s.name, "P5")[0][6:8]) / BY_SHOTS
                assert abs(post_ - post) < 0.05, post_
                return (f"Bayes: accepted {acc1:.0%} of shots without and {(got[6] + got[7]) / tot:.0%} with "
                        f"{BY_K} Grover step; P(bear | evidence) = {post_:.3f} (exact {post:.3f})")
        return f
    s.call("P5:W5", "QCOUNTS", [R(r1), R(A(sh)), R(A(bk)), R("$P$4:$W$4")], chk(1), fmt="0")
    s.call("P6:W6", "QCOUNTS", [R(r2), R(A(sh)), R(A(bk)), R("$P$4:$W$4")], chk(2), fmt="0")
    s.put("O5", "Run 1", NOTE)
    s.put("O6", "Run 2", NOTE)
    for x in range(8):
        rr = t0 + 1 + x
        c = get_column_letter(16 + x)
        s.put(f"A{rr}", outs[x], MONO)
        s.put(f"B{rr}", "bear" if x & 1 else "bull")
        s.put(f"C{rr}", "falls" if x >> 1 & 1 else "rises")
        s.put(f"D{rr}", "rise" if x >> 2 & 1 else "fall")
        s.put(f"E{rr}", F(f"IF(MID(A{rr},3,1)=\"1\",{A(pr)},1-{A(pr)})*IF(MID(A{rr},2,1)=\"1\",IF(MID(A{rr},3,1)=\"1\","
                          f"{A(s2)},{A(s1)}),1-IF(MID(A{rr},3,1)=\"1\",{A(s2)},{A(s1)}))*IF(MID(A{rr},1,1)=\"1\","
                          f"IF(MID(A{rr},3,1)=\"1\",{A(b2)},{A(b1)}),1-IF(MID(A{rr},3,1)=\"1\",{A(b2)},{A(b1)}))",
                          joint[x]), fmt="0.0000")
        s.put(f"F{rr}", F(f"{c}5", lambda res, x=x: book.result(s.name, "P5")[0][x]), fmt="0")
        s.put(f"G{rr}", F(f"{c}6", lambda res, x=x: book.result(s.name, "P6")[0][x]), fmt="0")
        s.put(f"H{rr}", "yes" if x >= 6 else "")
    s.row = t0 + 9
    r6, r7 = t0 + 7, t0 + 8
    acc = lambda col: lambda res: sum(book.result(s.name, f"P{col}")[0][6:8])
    s.field("P(evidence), exact", F(f"E{r6}+E{r7}", pe), "", "0.0000", inputs=False)
    s.field("Posterior P(bear | evidence), exact", F(f"E{r7}/(E{r6}+E{r7})", post), "Bayes' rule", "0.0000",
            inputs=False)
    s.field("Run 1: accepted shots", F(f"F{r6}+F{r7}", acc(5)), "classical rejection sampling keeps these", "0",
            inputs=False)
    s.field("Run 1: posterior", F(f"F{r7}/(F{r6}+F{r7})", lambda res: book.result(s.name, "P5")[0][7] /
                                  acc(5)(res)), "", "0.0000", inputs=False)
    s.field("Run 2: accepted shots", F(f"G{r6}+G{r7}", acc(6)), "after amplification", "0", inputs=False)
    s.field("Run 2: posterior", F(f"G{r7}/(G{r6}+G{r7})", lambda res: book.result(s.name, "P6")[0][7] /
                                  acc(6)(res)), "", "0.0000", inputs=False)
    s.field("Best k", F(f"MAX(0,ROUND(PI()/(4*ASIN(SQRT(E{r6}+E{r7})))-0.5,0))",
                        max(0, round(math.pi / (4 * th) - 0.5))), "about pi / (4 theta) - 1/2", "0", inputs=False)
    s.bars(f"A{s.row + 1}", (1, t0 + 1, t0 + 8), (6, t0 + 1, t0 + 8), "Shots per outcome: without and with "
           "amplification", "Outcome (bonds, stock, regime)", "Shots", series=[(7, t0 + 1, t0 + 8, "k steps")],
           name="k = 0")
    s.row += 16
    s.tries([
        ("Set k to 0, then 1, 2, 3.", "Accepted shots: about 25%, then nearly 100% at k = 1, then fewer again: "
         "amplification overshoots, as in Grover's search. The posterior stays near 0.667 for every k."),
        ("Make the evidence rarer: P(stock falls | bull) = 0.05 and P(bonds rise | bear) = 0.2.", "Now only a few "
         "percent of classical samples survive; with the best k most do."),
        ("Change the prior P(bear market) to 0.1.", "The posterior falls (to 0.34): the same evidence, a more "
         "optimistic starting belief.")])
    s.heading("What to notice")
    s.bullets([
        "Amplification never changes ratios inside the evidence, only how often the evidence occurs: inference "
        "stays exact, only cheaper.",
        "For networks with many variables the evidence is typically very unlikely, and the square-root saving "
        "matters most there."])
    s.page()
    return s


INTRO = (
    "Quantum algorithms for finance: pricing derivatives and integrating by amplitude estimation, optimizing "
    "portfolios with QAOA, measuring tail risk (VaR, CVaR), and Bayesian inference with amplified sampling.",
    "The models are small (3 to 5 qubits) so that everything runs here; each sheet computes the exact classical "
    "answer beside the quantum estimate, and says which error the quantum method reduces.")
LESSONS = (
    ("IQAE option pricing", "A European call priced by iterative amplitude estimation", "3",
     "Amplitude estimation (Fundamental)"),
    ("QMC integration", "An integral by maximum-likelihood amplitude estimation: grid and estimation errors", "5",
     "Quantum Monte Carlo (Numerical)"),
    ("Portfolio optimization", "Markowitz with whole assets: a QUBO solved by QAOA for five risk aversions", "4",
     "QAOA (Optimization)"),
    ("Risk VaR CVaR", "Value at risk by bisection over amplitude estimates; conditional value at risk", "5",
     "IQAE option pricing"),
    ("Bayesian inference", "Posterior of a market regime by amplified rejection sampling", "3",
     "Amplitude amplification (Fundamental)"))
PATH = (
    "Estimation: QMC integration, then IQAE option pricing, then Risk VaR CVaR.",
    "Optimization: Portfolio optimization.",
    "Inference: Bayesian inference.")


def build(book):
    for f in (iqae, integration, portfolio, risk, bayes):
        f(book)
    start_sheet(book, INTRO, LESSONS, PATH)
    glossary_sheet(book, (
        ("European call option", "The right to buy an asset at the strike K on the expiry date: worth max(S - K, 0) "
                                 "then; its price today is the discounted expected value."),
        ("Risk-neutral distribution", "The probabilities used for pricing: the asset grows at the interest rate; "
                                      "log-normal in the Black-Scholes model."),
        ("Amplitude estimation", "Estimating a probability a = sin^2(theta) from circuits A Q^k: error about 1/N "
                                 "after N uses of A, against 1/sqrt(N) by sampling."),
        ("IQAE", "Iterative amplitude estimation: chooses each k from the current confidence interval."),
        ("MLAE", "Maximum-likelihood amplitude estimation: fixed k's, then the theta that explains all counts."),
        ("QUBO", "Quadratic unconstrained binary optimization: a cost of 0/1 bits with linear and pair terms."),
        ("Efficient frontier", "The portfolios with the best return for each level of risk."),
        ("VaR", "Value at risk: the loss not exceeded with the given probability (95%)."),
        ("CVaR", "Conditional value at risk (expected shortfall): the average loss from the VaR up."),
        ("Bayesian network", "Variables with arrows from causes to effects, each with a table of conditional "
                             "probabilities."),
        ("Posterior", "The probability of a cause after seeing the evidence (Bayes' rule).")))
