# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Fundamental quantum algorithms: a lesson sheet for each of Grover, Shor, QFT, QPE, Deutsch-Jozsa,
Bernstein-Vazirani, Simon, amplitude amplification, amplitude estimation and a quantum walk."""
import math

from openpyxl.utils import get_column_letter

from .common import (A, BOLD, F, Formula, NOTE, R, RESULT_FILL, Sheet, TEXT, bits, cp, cry, cswap,
                     glossary_sheet, num, simulate, start_sheet, text)

TITLE = "Fundamental quantum algorithms"


def share(counts, shots):
    return [c / shots for c in counts]


# ==================================================================== Grover
GROVER_MARKED, GROVER_ITER, GROVER_MAX = 11, 3, 6
MCZ = "ccx 0 1 4; ccx 2 4 5; cz 5 3; ccx 2 4 5; ccx 0 1 4"        # a Z on qubit 3 when qubits 0, 1, 2 are 1 too
DIFFUSION = "h 0; h 1; h 2; h 3; x 0; x 1; x 2; x 3; " + MCZ + "; x 0; x 1; x 2; x 3; h 0; h 1; h 2; h 3"


def grover_oracle(m):
    flips = "".join(f"x {i}; " for i in range(4) if not m >> i & 1)
    return flips + MCZ + "; " + flips


def grover(book):
    s = Sheet(book, "Grover", "Grover's algorithm: searching without an index",
              "Finds the one marked item among N in about (pi/4) sqrt(N) looks, where a classical search needs N/2 "
              "on average.")
    s.heading("What it is for")
    s.para("A list of N items has one item you want, and the only thing you can do is ask, for an item, \"is this "
           "the one?\". Classically you check items one by one: N/2 questions on average. Grover's algorithm asks "
           "the question to all items at once, in superposition, and needs only about 0.785 sqrt(N) rounds.")
    s.heading("The idea in plain words")
    s.bullets([
        "Start: Hadamard gates put the 4 qubits in an equal superposition of all 16 items. Every item has amplitude "
        "1/4, so each would be measured with probability 1/16.",
        "Oracle: a circuit that knows the answer flips the sign of the marked item's amplitude. The probabilities "
        "do not change yet: the sign is invisible to a measurement.",
        "Diffusion: a reflection of every amplitude about their mean. The marked amplitude, now negative, is far "
        "below the mean, so it bounces far above it; the others shrink a little.",
        "Repeat oracle + diffusion. Each round turns the state by the same angle towards the marked item. After "
        "the right number of rounds (3 for 16 items) a measurement gives the marked item with 96% probability."])

    s.heading("Inputs")
    m = s.field("Marked item (0-15)", GROVER_MARKED, "the item the oracle recognises", "0",
                choices=range(16))
    k = s.field("Rounds (0-6)", GROVER_ITER, "oracle + diffusion, repeated", "0", choices=range(GROVER_MAX + 1))
    b, sh = s.settings()
    r = s.row
    s.put(f"A{r}", "Marked item in bits", BOLD)
    s.put(f"B{r}", "qubit 3 2 1 0:", NOTE, align="right")
    bit = {}
    for i in range(4):
        ref = f"{'FEDC'[i]}{r}"
        bit[i] = ref
        s.put(ref, F(f"MOD(INT({A(m)}/2^{i}),2)", GROVER_MARKED >> i & 1), BOLD, align="center")
    s.row += 1

    # the circuit
    mm, kk = A(m), A(k)
    flips = '&'.join(f'IF({A(bit[i])}=0,"x {i}; ","")' for i in range(4))
    blocks = [("Start: every item equally likely (amplitude 1/4 each)", [("h 0; h 1; h 2; h 3",)])]
    for j in range(1, GROVER_MAX + 1):
        on = j <= GROVER_ITER
        blocks.append((f"Round {j}, oracle: the marked item's amplitude changes sign",
                       [(F(f'IF({kk}>={j},{flips}&"{MCZ}; "&{flips},"")',
                           grover_oracle(GROVER_MARKED) if on else ""),)]))
        blocks.append((f"Round {j}, diffusion: every amplitude reflected about the mean", [(F(f'IF({kk}>={j},"{DIFFUSION}","")', DIFFUSION if on else ""),)]))
    gates, last = s.circuit(blocks)
    for i, line in enumerate((
            "A round runs when Rounds is at least its number; the rows of the other rounds are empty.",
            "Oracle: X on the qubits where the marked item has a 0, then a Z that acts only when qubits 0-3",
            "are all 1 (qubits 4 and 5 help, and end at 0), then the X again.",
            "Diffusion: H and X on all four, the same Z, X and H again.")):
        s.put(f"J{last + 2 + i}", line, NOTE)

    # results
    s.heading("Result")
    top = s.row
    s.table("A", top, ("Item", "Bits", "Outcome", "Count", "Measured", "Theory"), [])
    rows = list(range(16))
    theta = math.asin(1 / 4)
    good = math.sin((2 * GROVER_ITER + 1) * theta) ** 2
    circ = [("h 0; h 1; h 2; h 3",)] + [(t,) for _ in range(GROVER_ITER)
                                        for t in (grover_oracle(GROVER_MARKED), DIFFUSION)]
    probs = simulate(circ, 6)
    for i in rows:
        rr = top + 1 + i
        s.put(f"A{rr}", i, TEXT, fmt="0")
        s.put(f"B{rr}", bits(i, 4))
        s.put(f"C{rr}", "00" + bits(i, 4), NOTE)
        s.put(f"E{rr}", F(f"IF({A(sh)}=0,0,D{rr}/{A(sh)})", None), fmt="0.0%")
        s.put(f"F{rr}", F(f"IF(A{rr}={mm},SIN((2*{kk}+1)*ASIN(1/4))^2,(1-SIN((2*{kk}+1)*ASIN(1/4))^2)/15)",
                          good if i == GROVER_MARKED else (1 - good) / 15), fmt="0.0%")
    first, lastr = top + 1, top + 16

    def check(res):
        counts = [r_[0] for r_ in res]
        assert len(counts) == 16 and sum(counts) == 1000, counts
        best = max(range(16), key=lambda i: counts[i])
        assert best == GROVER_MARKED and counts[best] > 900, counts
        assert abs(probs[GROVER_MARKED] - good) < 1e-9
        return f"Grover: item {best} measured {int(counts[best])} times in 1000 (theory {good:.1%})"
    s.call(f"D{first}:D{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$C${first}:$C${lastr}")],
           check, fmt="0")
    s.row = lastr + 1
    found = s.field("Item found (most often)", F(f"INDEX($A${first}:$A${lastr},MATCH(MAX($D${first}:$D${lastr}),"
                                                 f"$D${first}:$D${lastr},0))", None), "", "0", inputs=False)
    s.field("Right?", F(f'IF({A(found)}={mm},"yes","no")', None), inputs=False)
    s.field("Chance of the marked item", F(f"SIN((2*{kk}+1)*ASIN(1/4))^2", good),
            "theory: sin^2((2k+1) theta), sin theta = 1/sqrt(16)", "0.0%", inputs=False)
    s.bars(f"H{top}", (1, first, lastr), (5, first, lastr), "Measured share of each item", "Item", "Share",
           width=13, height=7)

    s.heading("How the chance grows and falls with the rounds")
    t0 = s.row
    s.table("A", t0, ("Rounds", "Chance"), [])
    for j in range(GROVER_MAX + 1):
        s.put(f"A{t0 + 1 + j}", j, fmt="0")
        s.put(f"B{t0 + 1 + j}", F(f"SIN((2*A{t0 + 1 + j}+1)*ASIN(1/4))^2",
                                  math.sin((2 * j + 1) * theta) ** 2), fmt="0.0%")
    s.row = t0 + GROVER_MAX + 2
    s.tries([
        ("Set Rounds to 0.", "No rounds: every item about 1/16 (6%). This is the uniform superposition."),
        ("Set Rounds to 1, then 2, then 3.", "The marked item grows to 47%, 91%, 96%: each round turns the state "
         "closer to it."),
        ("Set Rounds to 4, 5, 6.", "The chance falls again: 58%, 13%, 2%. Too many rounds turn the state past "
         "the answer: Grover's algorithm must stop at the right moment."),
        ("Change the marked item.", "Only the X gates of the oracle change; the answer follows."),
        ("Set Backend to simulator and Shots to 20.", "Twenty samples are enough to see the answer: about 19 of "
         "them are the marked item.")])
    s.heading("What to notice")
    s.bullets([
        "The best number of rounds is about (pi/4) sqrt(N): 3 for N = 16, 25 for N = 1000, 785 for a million. A "
        "classical search needs N/2: the speed-up is quadratic, not exponential.",
        "The oracle must be a circuit. Here it is built from the answer, to show how it acts; in a real problem it "
        "checks a condition (a solution of a puzzle, a key that decrypts) without knowing which item passes.",
        "With several marked items the best number of rounds is smaller: the Amplitude amplification sheet shows "
        "the general rule."])
    s.page()
    return s


# ==================================================================== Shor
SHOR_N, SHOR_A, SHOR_T = 15, 7, 8                  # factor 15 with a = 7; 8 counting qubits (0-7), work 8-11
SHOR_AS = (2, 4, 7, 8, 11, 13, 14)
ROTATE = "cx 10 11; ccx {k} 11 10; cx 10 11; cx 9 10; ccx {k} 10 9; cx 9 10; cx 8 9; ccx {k} 9 8; cx 8 9; "
NEGATE = "cx {k} 8; cx {k} 9; cx {k} 10; cx {k} 11; "


def shor_mult(m):
    """multiplying by m mod 15 is multiplying by +-2^s: (shift, negate)"""
    for sft in range(4):
        if m == 2 ** sft % 15:
            return sft, 0
        if m == (15 - 2 ** sft) % 15:
            return sft, 1
    raise ValueError(m)


def shor_power_gates(m, k):
    sft, neg = shor_mult(m)
    return ROTATE.format(k=k) * sft + (NEGATE.format(k=k) if neg else "")


def inverse_qft_rows(n, top=0):
    """the inverse QFT on qubits top..top+n-1 (qubit top the lowest bit), a row of text for each qubit"""
    rows = [("; ".join(f"swap {top + q} {top + n - 1 - q}" for q in range(n // 2)), "Swap the order of the qubits")]
    for j in range(n):
        st = []
        for m_ in range(j):
            d = j - m_
            st += [f"rz {top + m_} -pi/{2 ** (d + 1)}", f"cx {top + m_} {top + j}", f"rz {top + j} pi/{2 ** (d + 1)}",
                   f"cx {top + m_} {top + j}", f"rz {top + j} -pi/{2 ** (d + 1)}"]
        st.append(f"h {top + j}")
        what = (f"Qubit {top + j}: undo the phases that qubits {top}-{top + j - 1} put on it, then H" if j else
                f"Qubit {top}: H")
        rows.append(("; ".join(st), what))
    return rows


def shor_order(a, n=SHOR_N):
    r, v = 1, a % n
    while v != 1:
        v, r = v * a % n, r + 1
    return r


def shor(book):
    s = Sheet(book, "Shor", "Shor's algorithm: factoring 15",
              "Finds the factors of a number N by finding the period of a^x mod N, which a quantum computer does "
              "exponentially faster than any known classical method.")
    s.heading("What it is for")
    s.para("Multiplying two primes is easy; splitting their product back into them is hard. RSA encryption relies "
           "on it: the best classical methods need time that grows almost exponentially with the number of digits. "
           "Shor's algorithm factors in polynomial time, which is why a large quantum computer would break RSA. "
           "Here it factors N = 15, the classic first demonstration.")
    s.heading("The idea in plain words")
    s.bullets([
        "Pick a number a that shares no factor with N. The powers a^0, a^1, a^2, ... taken mod N repeat with some "
        "period r (see the table below).",
        "If r is even, a^(r/2) - 1 and a^(r/2) + 1 share factors with N: gcd(a^(r/2) +- 1, N) are the factors. "
        "Everything is classical except finding r.",
        "The quantum part finds r: 8 counting qubits hold every x from 0 to 255 at once, and the 4 work qubits get "
        "a^x mod 15 for each x. The counting register then holds a wave with period r.",
        "The inverse quantum Fourier transform turns that wave into peaks at multiples of 256/r. A measurement "
        "gives one of the peaks, y, and y/256 = j/r reveals r."])

    s.heading("Inputs")
    a = s.field("N", SHOR_N, "the number to factor (fixed: this circuit is built for 15)", "0", inputs=False)
    a = s.field("a", SHOR_A, "a number with no common factor with 15", "0", choices=SHOR_AS)
    aa = A(a)
    b, sh = s.settings()

    # the powers, classically
    s.heading("The period, classically: a^x mod 15")
    t0 = s.row
    s.put(f"A{t0}", "x", BOLD)
    s.put(f"A{t0 + 1}", "a^x mod 15", BOLD)
    v = 1
    for x in range(12):
        col = get_column_letter(2 + x) if x < 7 else None
        if x >= 7:
            break
        s.put(f"{col}{t0}", x, BOLD, align="center")
        prev = f"{get_column_letter(1 + x)}{t0 + 1}"
        s.put(f"{col}{t0 + 1}", F(f"MOD({prev}*{aa},15)" if x else "1", v), align="center")
        v = v * SHOR_A % 15
    s.row = t0 + 2
    s.para("The row repeats: the period r is where 1 comes back. For 15 every period is 1, 2 or 4.", NOTE)

    # a^(2^k) mod 15 for the controlled multiplications
    s.heading("What the circuit multiplies by")
    h0 = s.row
    s.table("A", h0, ("Counting qubit k", "a^(2^k) mod 15", "shift s", "negative?"), [])
    mref = []
    m = SHOR_A
    for kq in range(SHOR_T):
        rr = h0 + 1 + kq
        s.put(f"A{rr}", kq, fmt="0", align="center")
        s.put(f"B{rr}", F(f"MOD(B{rr - 1}^2,15)" if kq else f"{aa}", m), align="center")
        sft, neg = shor_mult(m)
        s.put(f"C{rr}", F(f"IF(OR(B{rr}=1,B{rr}=14),0,IF(OR(B{rr}=2,B{rr}=13),1,IF(OR(B{rr}=4,B{rr}=11),2,3)))", sft),
              align="center")
        s.put(f"D{rr}", F(f"IF(OR(B{rr}=7,B{rr}=11,B{rr}=13,B{rr}=14),1,0)", neg), align="center")
        mref.append((f"$B${rr}", f"$C${rr}", f"$D${rr}", m))
        m = m * m % 15
    s.row = h0 + SHOR_T + 1
    s.para("Multiplying by 2 mod 15 moves the 4 bits of the work register one place up (the top bit comes round "
           "to the bottom); multiplying by 15 - y flips all 4 bits. So every multiplication here is a few "
           "controlled swaps and controlled X gates.", NOTE)

    blocks = [("Counting qubits 0-7: every x from 0 to 255 at once", [("; ".join(f"h {q}" for q in range(8)),)]),
              ("Work qubits 8-11 start at 1", [("x 8",)])]
    for kq, (mc, sc, nc, mv) in enumerate(mref):
        val = shor_power_gates(mv, kq)
        blocks.append((f"If qubit {kq} is 1: work register x a^{2 ** kq} mod 15",
                       [(F(f'REPT("{ROTATE.format(k=kq)}",{sc})&IF({nc}=1,"{NEGATE.format(k=kq)}","")', val),)]))
    iq = inverse_qft_rows(SHOR_T)
    blocks.append(("Inverse QFT on qubits 0-7: period r becomes peaks at multiples of 256/r", [(t_,) for t_, _ in iq]))
    gates, last = s.circuit(blocks)
    for i, line in enumerate((
            "A multiplication by +-2^s mod 15 is s controlled shifts of the 4 work bits (3 controlled swaps",
            "each), then a controlled flip of all 4 when the sign is negative: see the table at the left.",
            "The angles of the Fourier transform are text (pi/4, pi/8, ...): the same in every language of Excel.")):
        s.put(f"J{last + 2 + i}", line, NOTE)

    # model
    circ = [("; ".join(f"h {q}" for q in range(8)),), ("x 8",)]
    m = SHOR_A
    for kq in range(SHOR_T):
        circ.append((shor_power_gates(m, kq),))
        m = m * m % 15
    circ += [(t_,) for t_, _ in iq]
    probs = simulate(circ, 12)
    order = shor_order(SHOR_A)
    peaks = {}
    for i, p in enumerate(probs):
        if p > 1e-9:
            peaks[i & 255] = peaks.get(i & 255, 0) + p
    assert sorted(peaks) == [j * 256 // order for j in range(order)], peaks

    s.heading("Result: what the counting register measured")
    top = s.row
    s.table("A", top, ("Outcome", "Count", "y (counting)", "y / 256", "r = 256/gcd(y,256)", "a^r mod 15 = 1?", "r if so"), [])
    ROWS = 32
    first, lastr = top + 1, top + ROWS
    for i in range(ROWS):
        rr = first + i
        s.put(f"C{rr}", F(f'IFERROR(BIN2DEC(RIGHT(A{rr},8)),"")', None), align="center")
        s.put(f"D{rr}", F(f'IF(C{rr}="","",C{rr}/256)', None), fmt="0.000", align="center")
        s.put(f"E{rr}", F(f'IF(C{rr}="","",256/GCD(C{rr},256))', None), fmt="0", align="center")
        s.put(f"F{rr}", F(f'IF(C{rr}="","",IF(E{rr}>128,"no",IF(INDEX($B${h0 + 1}:$B${h0 + 8},LOG(E{rr},2)+1)=1,'
                          f'"yes","no")))', None), align="center")
        s.put(f"G{rr}", F(f'IF(F{rr}="yes",E{rr},"")', None), fmt="0", align="center")

    def check(res):
        rows = [r_ for r_ in res if r_ and r_[0] not in (None, "")]
        assert sum(r_[1] for r_ in rows) == 1000 and len(rows) <= ROWS, rows
        ys = {int(r_[0][-8:], 2) for r_ in rows}
        assert ys == set(j * 256 // order for j in range(order)), ys
        return f"Shor: a = {SHOR_A}, the counting register gave {sorted(ys)}: period {order}, factors 3 and 5"
    s.call(f"A{first}:B{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b))], check, fmt="0")
    s.ws[f"A{first}"].number_format = "@"
    s.row = lastr + 1
    s.para("The table has room for 32 outcomes; cells beyond the outcomes that came show #N/A.", NOTE)
    pr = s.field("Period r", F(f'IF(COUNT(G{first}:G{lastr})=0,"none yet",MIN(G{first}:G{lastr}))', order),
                 "the smallest r that the peaks give and that a^r mod 15 confirms", "0", inputs=False)
    half = s.field("a^(r/2) mod 15", F(f'IF(ISNUMBER({A(pr)}),IF(MOD({A(pr)},2)=0,INDEX($B${h0 + 1}:$B${h0 + 8},'
                                       f'LOG({A(pr)}/2,2)+1),"r is odd"),"")',
                                       pow(SHOR_A, order // 2, 15)), "", "0", inputs=False)
    hf = A(half)
    f1 = s.field("Factor gcd(a^(r/2) - 1, 15)", F(f'IF(ISNUMBER({hf}),IF({hf}=14,"a^(r/2) = -1: try another a",'
                                                  f'GCD({hf}-1,15)),"")', math.gcd(pow(SHOR_A, order // 2, 15) - 1, 15)),
                 "", "0", inputs=False)
    f2 = s.field("Factor gcd(a^(r/2) + 1, 15)", F(f'IF(ISNUMBER({hf}),IF({hf}=14,"",GCD({hf}+1,15)),"")',
                                                  math.gcd(pow(SHOR_A, order // 2, 15) + 1, 15)), "", "0", inputs=False)
    s.field("Check", F(f'IF(AND(ISNUMBER({A(f1)}),ISNUMBER({A(f2)})),IF({A(f1)}*{A(f2)}=15,{A(f1)}&" x "&{A(f2)}&'
                       f'" = 15","no"),"")', "3 x 5 = 15"), inputs=False)

    # histogram over y, at the right
    hx = lastr + 3
    s.put(f"P{hx - 1}", "y", BOLD)
    s.put(f"Q{hx - 1}", "Count", BOLD)
    for y in range(256):
        s.put(f"P{hx + y}", y, NOTE)
        s.put(f"Q{hx + y}", F(f"SUMIF($C${first}:$C${lastr},P{hx + y},$B${first}:$B${lastr})", None), NOTE)
    s.bars(f"J{last + 6}", (16, hx, hx + 255), (17, hx, hx + 255), "Counting register: peaks at multiples of 256/r",
           "y", "Count", width=20, height=8)

    s.tries([
        ("Change a to 4, 11 or 14.", "The period becomes 2: peaks at 0 and 128. For 4 and 11 the factors come "
         "out; for 14, a^(r/2) = 14 = -1 mod 15 and the method fails: Shor's algorithm then picks another a."),
        ("Change a to 2, 8 or 13.", "Period 4 again, peaks at 0, 64, 128, 192: factors 3 and 5."),
        ("Look at the outcome y = 0.", "It gives r = 1, which fails the check a^1 = 1. A real run discards such "
         "results and measures again: about half of the shots are useful here."),
        ("Set Backend to simulator and Shots to 10.", "A handful of shots is enough: one shot at y = 64 or 192 "
         "already gives r = 4.")])
    s.heading("What to notice")
    s.bullets([
        "Only the period finding is quantum; choosing a and the gcds are ordinary arithmetic.",
        "For 15 every period divides 256, so the peaks are exact. For other N the peaks are spread, and r comes "
        "from the continued fraction of y/2^t.",
        "This circuit uses 12 qubits and the multiplications are hand-made for 15. Factoring a 2048-bit RSA key "
        "needs thousands of error-corrected qubits and billions of gates: far beyond today's machines.",
        "The phase of a^x is what QPE (Phase estimation sheet) estimates; the Fourier transform is on the QFT sheet."])
    s.page()
    return s


def outcome_table(s, top, n_out, labels, outcome_of, heads=("Value", "Bits", "Outcome", "Count", "Share")):
    """A table of fixed outcomes: label, its bits, the outcome string, then the count (from the add-in) and the
    share. Gives (first row, last row)."""
    s.table("A", top, heads, [])
    first = top + 1
    for i, lab in enumerate(labels):
        rr = first + i
        s.put(f"A{rr}", lab, fmt="0")
        s.put(f"B{rr}", bits(lab, n_out) if isinstance(lab, int) else "")
        s.put(f"C{rr}", outcome_of(lab), NOTE)
    return first, first + len(labels) - 1


def shares(s, first, last, sh, col="E", count="D"):
    for rr in range(first, last + 1):
        s.put(f"{col}{rr}", F(f"IF({A(sh)}=0,0,{count}{rr}/{A(sh)})", None), fmt="0.0%")


# ==================================================================== QFT
QFT_F = 5


def qft(book):
    s = Sheet(book, "QFT", "The quantum Fourier transform: finding a frequency",
              "Turns a wave stored in the phases of a register into a single number, its frequency: the heart of "
              "Shor's algorithm and of phase estimation.")
    s.heading("What it is for")
    s.para("The discrete Fourier transform finds the frequencies in a signal; on N numbers it takes about N log N "
           "steps. The quantum Fourier transform does the same to the 2^n amplitudes of n qubits with only about "
           "n^2/2 gates. It cannot read out all the frequencies, but when the state holds one clear frequency, a "
           "single measurement gives it.")
    s.heading("The idea in plain words")
    s.bullets([
        "4 qubits hold 16 numbers x = 0..15 at once. A phase can be attached to each: x gets the phase f x / 16 "
        "of a full turn. That is a wave of frequency f, written into the register.",
        "The H gates and the rotations below (RZ on qubit q by 2 pi f 2^q / 16) write exactly that wave.",
        "The inverse QFT turns the wave into the number f: the measurement gives f with certainty when f is a "
        "whole number.",
        "Read from right to left, the same circuit is the QFT itself: it turns a number into a wave."])
    s.heading("Inputs")
    f = s.field("Frequency f (0-15)", QFT_F, "whole numbers give one clear answer; try 5.5 too", "0.0")
    b, sh = s.settings()
    s.heading("The wave written into the register")
    w0 = s.row
    s.table("A", w0, ("x", "Phase (turns)", "cos(2 pi f x / 16)"), [])
    for x in range(16):
        rr = w0 + 1 + x
        s.put(f"A{rr}", x, fmt="0")
        s.put(f"B{rr}", F(f"MOD({A(f)}*A{rr}/16,1)", (QFT_F * x / 16) % 1), fmt="0.000")
        s.put(f"C{rr}", F(f"COS(2*PI()*{A(f)}*A{rr}/16)", math.cos(2 * math.pi * QFT_F * x / 16)), fmt="0.000")
    s.row = w0 + 18
    lines = [(f"h {q}", None, None, None) for q in range(4)]
    rz = [("rz", q, F(f"2*PI()*{A(f)}*2^{q}/16", 2 * math.pi * QFT_F * 2 ** q / 16)) for q in range(4)]
    iq = inverse_qft_rows(4)
    blocks = [("All 16 numbers x at once", [("h 0; h 1; h 2; h 3",)]),
              ("Qubit q turns by 2 pi f 2^q / 16: number x gets the phase f x / 16", rz),
              ("Inverse QFT: the wave becomes the number f", [(t_,) for t_, _ in iq])]
    gates, last = s.circuit(blocks)
    model = simulate([("h 0; h 1; h 2; h 3",)] + [(g, q, a.value) for g, q, a in rz] + [(t_,) for t_, _ in iq], 4)
    assert abs(model[QFT_F] - 1) < 1e-9, model

    s.heading("Result")
    top = s.row
    first, lastr = outcome_table(s, top, 4, list(range(16)), lambda v: bits(v, 4))
    shares(s, first, lastr, sh)

    def check(res):
        counts = [r_[0] for r_ in res]
        assert counts[QFT_F] == 1000, counts
        return f"QFT: frequency {QFT_F} measured in all 1000 shots"
    s.call(f"D{first}:D{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$C${first}:$C${lastr}")], check, fmt="0")
    s.row = lastr + 1
    s.field("Frequency found", F(f"INDEX($A${first}:$A${lastr},MATCH(MAX($D${first}:$D${lastr}),$D${first}:$D${lastr},0))",
                                 None), "", "0", inputs=False)
    s.bars(f"J{last + 3}", (1, first, lastr), (5, first, lastr), "Measured frequency", "f", "Share", width=14, height=7)
    s.bars(f"J{last + 19}", (1, w0 + 1, w0 + 16), (3, w0 + 1, w0 + 16), "The wave: cos(2 pi f x / 16)", "x", "",
           width=14, height=6)
    s.tries([
        ("Change f to 1, 2, 8.", "The answer follows f every time. f = 8 is the fastest wave: the phase flips "
         "sign from one x to the next."),
        ("Set f to 5.5.", "Between two frequencies the answer spreads: about 40% each on 5 and 6, the rest on "
         "the others. That spread is why Shor's and phase estimation use more qubits than the answer needs."),
        ("Set f to 0.", "No wave: the answer is 0, and the inverse QFT just undoes the H gates.")])
    s.heading("What to notice")
    s.bullets([
        "The QFT on n qubits needs n(n-1)/2 controlled rotations and n H gates: 6 + 4 here. The classical fast "
        "Fourier transform on 2^n numbers needs about n 2^n operations.",
        "That speed is not free: the amplitudes cannot be read out, only sampled. The QFT helps when the answer is "
        "a single frequency or a few, as in Shor's algorithm and phase estimation."])
    s.page()
    return s


# ==================================================================== QPE
QPE_PHI = 0.3125                                  # 5/16


def qpe(book):
    s = Sheet(book, "Phase estimation", "Quantum phase estimation (QPE): reading an eigenvalue",
              "Estimates the phase phi of an eigenvalue e^(2 pi i phi) of a unitary operation U, to t bits with t "
              "counting qubits.")
    s.heading("What it is for")
    s.para("Many questions are questions about eigenvalues: the energy levels of a molecule, the period in Shor's "
           "algorithm, the solution of a linear system (HHL). If U |u> = e^(2 pi i phi) |u>, QPE writes the binary "
           "digits of phi into a register of counting qubits.")
    s.heading("The idea in plain words")
    s.bullets([
        "Here U is a phase gate on qubit 4: it leaves |0> alone and multiplies |1> by e^(2 pi i phi). Qubit 4 is "
        "set to |1>, the eigenvector.",
        "Counting qubit k controls U applied 2^k times. Because qubit 4 is an eigenvector, the phase kicks back "
        "onto the control: counting qubit k gets the phase 2^k phi.",
        "That is the same wave as on the QFT sheet, with frequency 16 phi; the inverse QFT turns it into the "
        "number y = 16 phi. The estimate is y / 16.",
        "With 4 counting qubits phi is read to 1/16. A phi that is not a multiple of 1/16 gives the nearest "
        "values most of the time."])
    s.heading("Inputs")
    ph = s.field("Phase phi (0-1)", QPE_PHI, "5/16 = 0.3125 is exact with 4 bits; try 0.3", "0.0000")
    b, sh = s.settings()
    cps = []
    for k in range(4):
        cps += cp(F(f"2*PI()*{A(ph)}*2^{k}", 2 * math.pi * QPE_PHI * 2 ** k), k, 4)
    iq = inverse_qft_rows(4)
    blocks = [("Counting qubits 0-3 in superposition; qubit 4 set to the eigenvector |1>",
               [("h 0; h 1; h 2; h 3; x 4",)]),
              ("Controlled U^(2^k) for k = 0..3: controlled phases 2 pi phi 2^k (5 gates each)", cps),
              ("Inverse QFT on the counting qubits", [(t_,) for t_, _ in iq])]
    gates, last = s.circuit(blocks)
    model = simulate([("h 0; h 1; h 2; h 3; x 4",)] + [tuple(x.value if isinstance(x, Formula) else x for x in g)
                                                       for g in cps] + [(t_,) for t_, _ in iq], 5)
    assert abs(model[16 + 5] - 1) < 1e-9, model[16:]
    s.heading("Result")
    top = s.row
    first, lastr = outcome_table(s, top, 4, list(range(16)), lambda v: "1" + bits(v, 4),
                                 ("y", "Bits", "Outcome", "Count", "Share"))
    shares(s, first, lastr, sh)
    for rr in range(first, lastr + 1):
        s.put(f"F{rr}", F(f"A{rr}/16", (rr - first) / 16), fmt="0.0000")
    s.put(f"F{top}", "y / 16", BOLD)

    def check(res):
        counts = [r_[0] for r_ in res]
        assert counts[5] == 1000, counts
        return "Phase estimation: phi = 0.3125 read as y = 5 (0101) in all shots"
    s.call(f"D{first}:D{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$C${first}:$C${lastr}")], check, fmt="0")
    s.row = lastr + 1
    est = s.field("Estimate of phi", F(f"INDEX($F${first}:$F${lastr},MATCH(MAX($D${first}:$D${lastr}),$D${first}:$D${lastr},0))",
                                       None), "the most frequent y / 16", "0.0000", inputs=False)
    s.field("Error", F(f"{A(est)}-{A(ph)}", None), "", "0.0000", inputs=False)
    s.bars(f"J{last + 3}", (6, first, lastr), (5, first, lastr), "Measured y / 16", "y / 16", "Share", width=14, height=7)
    s.tries([
        ("Set phi to 0.5, 0.25, 0.0625.", "Each is a multiple of 1/16: the estimate is exact every time."),
        ("Set phi to 0.3.", "Between 4/16 and 5/16: the answer is 5/16 = 0.3125 most often (about 88%), 4/16 "
         "sometimes (about 6%). More counting qubits would read it closer."),
        ("Set phi to 0.97.", "Close to 1, which is the same as 0: the answer is 0 or 15/16. Phases go round in a "
         "circle.")])
    s.heading("What to notice")
    s.bullets([
        "QPE needs U^(2^k), applied with a control. Here that is cheap (a phase gate); for a molecule it is the "
        "costly part, and the reason variational methods (VQE) are used on today's machines.",
        "Shor's algorithm is QPE with U = multiplication by a mod N; HHL uses QPE to invert a matrix."])
    s.page()
    return s


# ==================================================================== Deutsch-Jozsa
DJ_KIND, DJ_MASK = "balanced", 5
DJ_KINDS = ("constant 0", "constant 1", "balanced")


def dj_oracle(kind, mask):
    if kind == "constant 0":
        return ""
    if kind == "constant 1":
        return "x 3; "
    return "".join(f"cx {i} 3; " for i in range(3) if mask >> i & 1)


def deutsch_jozsa(book):
    s = Sheet(book, "Deutsch-Jozsa", "The Deutsch-Jozsa algorithm: constant or balanced?",
              "Tells with one question whether a function of n bits is constant (the same for every input) or "
              "balanced (0 for half the inputs, 1 for the other half).")
    s.heading("What it is for")
    s.para("A function f takes 3 bits and gives 0 or 1, and it is promised to be either constant or balanced. "
           "Classically you may need to ask f for 5 of its 8 inputs (2^(n-1) + 1) to be sure. The quantum "
           "algorithm asks once. It solves a made-up problem, but it was the first proof that a quantum computer "
           "can need exponentially fewer questions.")
    s.heading("The idea in plain words")
    s.bullets([
        "H gates put the 3 input qubits in a superposition of all 8 inputs; the helper qubit 3 is put in |->.",
        "The oracle flips the helper when f(x) = 1. Because the helper is |->, the flip becomes a sign: input x "
        "gets the sign (-1)^f(x). This is phase kickback.",
        "H gates again. If f is constant all the signs are the same and the state goes back to 000. If f is "
        "balanced, half the signs differ and 000 has amplitude 0.",
        "So: measure the inputs. 000 means constant; anything else means balanced."])
    s.heading("Inputs")
    kind = s.field("Function", DJ_KIND, "constant 0, constant 1 or balanced", choices=DJ_KINDS)
    mask = s.field("Balanced: f(x) = parity of the bits in", DJ_MASK, "a mask 1-7: which input bits f adds up",
                   "0", choices=range(1, 8))
    b, sh = s.settings()
    s.heading("The function, as a table")
    t0 = s.row
    s.table("A", t0, ("x", "Bits", "f(x)"), [])
    for x in range(8):
        rr = t0 + 1 + x
        s.put(f"A{rr}", x, fmt="0")
        s.put(f"B{rr}", bits(x, 3))
        fx = bin(x & DJ_MASK).count("1") % 2
        s.put(f"C{rr}", F(f'IF({A(kind)}="constant 0",0,IF({A(kind)}="constant 1",1,MOD(' +
                          "+".join(f"MOD(INT(A{rr}/{2 ** i}),2)*MOD(INT({A(mask)}/{2 ** i}),2)" for i in range(3)) +
                          ",2)))", fx), align="center")
    s.row = t0 + 9
    s.field("Ones in the table", F(f"SUM(C{t0 + 1}:C{t0 + 8})", 4), "0 or 8: constant. 4: balanced", "0",
            inputs=False)
    orc = F(f'IF({A(kind)}="constant 0","",IF({A(kind)}="constant 1","x 3; ",' +
            "&".join(f'IF(MOD(INT({A(mask)}/{2 ** i}),2)=1,"cx {i} 3; ","")' for i in range(3)) + "))",
            dj_oracle(DJ_KIND, DJ_MASK))
    blocks = [("Helper qubit 3 to |1>, then H on all: inputs in superposition, helper in |->",
               [("x 3; h 0; h 1; h 2; h 3",)]),
              ("The oracle: flips the helper when f(x) = 1 (empty for constant 0)", [(orc,)]),
              ("H on all again", [("h 0; h 1; h 2; h 3",)])]
    gates, last = s.circuit(blocks)
    s.heading("Result")
    top = s.row
    first, lastr = outcome_table(s, top, 3, list(range(8)), lambda v: "1" + bits(v, 3),
                                 ("Inputs", "Bits", "Outcome", "Count", "Share"))
    shares(s, first, lastr, sh)

    def check(res):
        counts = [r_[0] for r_ in res]
        assert counts[DJ_MASK] == 1000, counts
        for kd in DJ_KINDS:
            p = simulate([("x 3; h 0; h 1; h 2; h 3",), (dj_oracle(kd, DJ_MASK),), ("h 0; h 1; h 2; h 3",)], 4)
            assert (abs(p[8] - 1) < 1e-9) == kd.startswith("constant"), (kd, p)
        return f"Deutsch-Jozsa: the balanced f with mask {DJ_MASK} gives {bits(DJ_MASK, 3)}, never 000"
    s.call(f"D{first}:D{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$C${first}:$C${lastr}")], check, fmt="0")
    s.row = lastr + 1
    s.field("The answer", F(f'IF(D{first}={A(sh)},"constant",IF(D{first}=0,"balanced","noisy: mostly "&'
                            f'IF(D{first}>{A(sh)}/2,"constant","balanced")))', None), "000 means constant",
            inputs=False)
    s.tries([
        ("Set Function to constant 0, then constant 1.", "Always 000: one question proves the function constant."),
        ("Set Function to balanced and try masks 1, 2, 7.", "Never 000. The outcome is the mask itself: that is "
         "the Bernstein-Vazirani algorithm, on the next sheet."),
        ("Set Backend to simulator and Shots to 1.", "One shot is enough: that is the point of the algorithm.")])
    s.heading("What to notice")
    s.bullets([
        "The helper in |-> turns 'flip a bit' into 'flip a sign': phase kickback. Grover's, Bernstein-Vazirani's "
        "and Simon's oracles all use it.",
        "A randomised classical algorithm can answer with high confidence after a few questions, so the advantage "
        "is only over deterministic classical algorithms. Simon's algorithm removes that loophole."])
    s.page()
    return s


# ==================================================================== Bernstein-Vazirani
BV_SECRET, BV_N = "101101", 6


def bernstein_vazirani(book):
    s = Sheet(book, "Bernstein-Vazirani", "The Bernstein-Vazirani algorithm: a hidden bit string in one question",
              "Finds a secret string s of n bits, hidden in f(x) = s.x mod 2, with one question instead of n.")
    s.heading("What it is for")
    s.para("A box computes f(x) = s1 x1 + s2 x2 + ... + sn xn mod 2 for a secret string s. Classically each "
           "question reveals one bit of s (ask x = 100000, then 010000, ...): n questions. The quantum algorithm "
           "asks f once, with all inputs in superposition, and reads all n bits of s.")
    s.heading("The idea in plain words")
    s.bullets([
        "As in Deutsch-Jozsa, H gates prepare all 64 inputs and the helper qubit 6 in |->.",
        "The oracle is a CNOT from each qubit i where s has a 1 onto the helper. With the helper in |->, each "
        "CNOT puts a minus sign on the inputs where x_i = 1: input x gets the sign (-1)^(s.x).",
        "H on each input qubit turns that pattern of signs into the bit string s itself."])
    s.heading("Inputs")
    sec = s.field("Secret string s (6 bits)", BV_SECRET, "zeros and ones; qubit 0 is the last character")
    s.ws[sec].number_format = "@"
    b, sh = s.settings()
    txt = f'TEXT({A(sec)},"000000")'
    orc = F("&".join(f'IF(MID({txt},{BV_N - i},1)="1","cx {i} 6; ","")' for i in range(BV_N)),
            "".join(f"cx {i} 6; " for i in range(BV_N) if BV_SECRET[BV_N - 1 - i] == "1"))
    blocks = [("Helper qubit 6 to |->, inputs 0-5 in superposition", [("x 6; " + "; ".join(f"h {q}" for q in range(7)),)]),
              ("The oracle: a CNOT onto the helper from each qubit where s has a 1", [(orc,)]),
              ("H on all: the signs become the string s", [("; ".join(f"h {q}" for q in range(7)),)])]
    gates, last = s.circuit(blocks)
    s.heading("Result")
    r0 = s.row
    s.table("A", r0, ("Outcome", "Count"), [])
    first, lastr = r0 + 1, r0 + 4

    def check(res):
        rows = [r_ for r_ in res if r_ and r_[0] not in (None, "")]
        assert rows == [["1" + BV_SECRET, 1000]] or (len(rows) == 1 and rows[0][0] == "1" + BV_SECRET), rows
        return f"Bernstein-Vazirani: one outcome, 1{BV_SECRET}: the secret {BV_SECRET} with the helper 1"
    s.call(f"A{first}:B{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b))], check, fmt="0")
    s.row = lastr + 1
    s.para("The first character is the helper qubit 6 (always 1); the other six are s. Unused rows show #N/A.", NOTE)
    found = s.field("Secret found", F(f"RIGHT(A{first},6)", BV_SECRET), "the last 6 characters of the outcome",
                    inputs=False)
    s.field("Right?", F(f'IF({A(found)}={txt},"yes","no")', "yes"), inputs=False)
    s.tries([
        ("Type another secret, such as 111000 or 000001.", "The answer is always the secret, in every shot."),
        ("Set Backend to simulator and Shots to 1.", "One question, one shot: all 6 bits."),
        ("Compare with the classical way.", "Classically 6 questions are needed, and n for n bits: the quantum "
         "algorithm needs 1 whatever n is.")])
    s.heading("What to notice")
    s.bullets([
        "The circuit is the Deutsch-Jozsa circuit with a different promise: the balanced functions there were "
        "exactly these f(x) = s.x.",
        "The speed-up is n to 1: polynomial. Simon's algorithm, next, turns the same idea into an exponential one."])
    s.page()
    return s


# ==================================================================== Simon
SIMON_S = 6                                       # 110


def simon_oracle(sec):
    out = [f"cx {i} {3 + i}" for i in range(3)]
    j = (sec & -sec).bit_length() - 1
    out += [f"cx {j} {3 + i}" for i in range(3) if sec >> i & 1]
    return "; ".join(out)


def simon(book):
    s = Sheet(book, "Simon", "Simon's algorithm: a hidden period of bits",
              "Finds the hidden string s in a function with f(x) = f(x XOR s), with about n questions where a "
              "classical algorithm needs about 2^(n/2).")
    s.heading("What it is for")
    s.para("A function of 3 bits gives the same answer for x and for x XOR s, and different answers otherwise: it "
           "is 2-to-1 with a hidden 'period' s. Classically you must find two inputs with the same answer, which "
           "takes about 2^(n/2) questions even with luck on your side. Simon's algorithm needs about n. It was the "
           "first exponential speed-up, and it inspired Shor.")
    s.heading("The idea in plain words")
    s.bullets([
        "H gates put the input register (qubits 0-2) in a superposition of all inputs; the oracle writes f(x) "
        "into the output register (qubits 3-5).",
        "Measuring the outputs (or just ignoring them) leaves the inputs in a mix of x and x XOR s, for some x.",
        "H gates on the inputs. The measurement now gives a random y with y.s = 0 mod 2: a linear equation that "
        "s satisfies.",
        "A few different y's pin down s: here the classical part tries every non-zero s and keeps the one that "
        "fits all the measured y's."])
    s.heading("Inputs")
    sec = s.field("Secret s (1-7)", SIMON_S, "3 bits, not 000; 6 = 110", "0", choices=range(1, 8))
    b, sh = s.settings()
    ss = A(sec)
    low = f"IF(MOD({ss},2)=1,0,IF(MOD(INT({ss}/2),2)=1,1,2))"
    copy = "cx 0 3; cx 1 4; cx 2 5; "
    orc = F(f'"{copy}"&' + "&".join(f'IF(MOD(INT({ss}/{2 ** i}),2)=1,"cx "&{low}&" {3 + i}; ","")' for i in range(3)),
            copy + "".join(f"cx {(SIMON_S & -SIMON_S).bit_length() - 1} {3 + i}; " for i in range(3)
                           if SIMON_S >> i & 1))
    blocks = [("Inputs 0-2 in superposition", [("h 0; h 1; h 2",)]),
              ("The oracle: copy x into qubits 3-5, then XOR in s when the lowest bit of s is set in x", [(orc,)]),
              ("H on the inputs", [("h 0; h 1; h 2",)])]
    gates, last = s.circuit(blocks)
    s.heading("Result: the inputs measured")
    r0 = s.row
    s.table("A", r0, ("Outcome", "Count", "y (inputs)", "y bits"), [])
    ROWS = 20
    first, lastr = r0 + 1, r0 + ROWS
    for rr in range(first, lastr + 1):
        s.put(f"C{rr}", F(f'IFERROR(BIN2DEC(RIGHT(A{rr},3)),"")', None), align="center")
        s.put(f"D{rr}", F(f'IF(C{rr}="","",RIGHT(A{rr},3))', None), align="center")

    def check(res):
        rows = [r_ for r_ in res if r_ and r_[0] not in (None, "")]
        ys = {int(r_[0][-3:], 2) for r_ in rows}
        assert ys == {y for y in range(8) if bin(y & SIMON_S).count("1") % 2 == 0}, ys
        return f"Simon: the inputs gave y in {sorted(ys)}, all with y.s = 0, which leaves s = {bits(SIMON_S, 3)}"
    s.call(f"A{first}:B{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b))], check, fmt="0")
    s.row = lastr + 1
    s.heading("The classical part: which s fits every y?")
    c0 = s.row
    s.table("A", c0, ("Candidate s", "Bits", "y's with y.s = 1", "Fits?"), [])
    for cnd in range(1, 8):
        rr = c0 + cnd
        s.put(f"A{rr}", cnd, fmt="0")
        s.put(f"B{rr}", bits(cnd, 3))
        dot = "+".join(f"MOD(INT(IF($C${first}:$C${lastr}=\"\",0,$C${first}:$C${lastr})/{2 ** i}),2)*{cnd >> i & 1}"
                       for i in range(3))
        s.put(f"C{rr}", F(f"SUMPRODUCT(--(MOD({dot},2)=1))", None), fmt="0", align="center")
        s.put(f"D{rr}", F(f'IF(C{rr}=0,"yes","")', None), align="center")
    s.row = c0 + 8
    s.field("s found", F(f'IF(COUNTIF(D{c0 + 1}:D{c0 + 7},"yes")=1,INDEX(B{c0 + 1}:B{c0 + 7},MATCH("yes",D{c0 + 1}:D{c0 + 7},0)),'
                         f'"measure more y")', None), "one candidate left: that is s", inputs=False)
    s.tries([
        ("Try every s from 1 to 7.", "The measured y's are always the 4 strings with y.s = 0; the candidate table "
         "keeps exactly one s."),
        ("Set Backend to simulator and Shots to 2.", "Two y's may not be enough (one of them can be 000, which "
         "says nothing): then the table keeps 2 or 3 candidates. About n good y's are needed."),
        ("Look at the output register (the first 3 characters).", "It holds f(x) for one x: each output value "
         "comes with all four y's.")])
    s.heading("What to notice")
    s.bullets([
        "Each run gives one random equation y.s = 0; n - 1 independent equations fix s. So about n runs, against "
        "about 2^(n/2) classical questions.",
        "Shor's algorithm has the same structure, with x -> a^x mod N in place of f and the Fourier transform over "
        "the integers in place of H."])
    s.page()
    return s


# ==================================================================== amplitude amplification
QAA_P = (0.6, 0.5, 0.4)
QAA_K = 2
QAA_MAX = 4
CCZ = "h 2; ccx 0 1 2; h 2"


def qaa_rows(p, k_on, kk_ref=None, j=None):
    """the rows of one round: oracle, A dagger, reflection about 000, A"""
    th = [2 * math.asin(math.sqrt(x)) for x in p]
    return th


def qaa(book):
    s = Sheet(book, "Amplitude amplification", "Quantum amplitude amplification: boosting a good outcome",
              "Raises the chance of the outcomes you want from a to nearly 1 in about 1/sqrt(a) rounds: Grover's "
              "algorithm for any way of preparing the state.")
    s.heading("What it is for")
    s.para("A circuit A prepares a state in which good outcomes come with probability a. Repeating A and checking "
           "needs about 1/a tries. Amplitude amplification needs about 1/sqrt(a) uses of A. Grover's algorithm is "
           "the case where A is H on every qubit.")
    s.heading("The idea in plain words")
    s.bullets([
        "A prepares 3 qubits; qubit q is 1 with probability p_q. The good outcome is 111, with probability "
        "a = p0 p1 p2.",
        "A round: the oracle flips the sign of 111; then A dagger, a reflection about 000, and A: together a "
        "reflection about the state A prepares.",
        "Two reflections are a rotation: each round turns the state by 2 theta towards the good outcome, where "
        "sin^2 theta = a. After k rounds the chance is sin^2((2k+1) theta)."])
    s.heading("Inputs")
    ps = [s.field(f"p{q}: chance that qubit {q} is 1", QAA_P[q], "", "0.00") for q in range(3)]
    k = s.field("Rounds (0-4)", QAA_K, "", "0", choices=range(QAA_MAX + 1))
    b, sh = s.settings()
    a0 = QAA_P[0] * QAA_P[1] * QAA_P[2]
    a = s.field("a: chance of 111 without rounds", F("*".join(A(x) for x in ps), a0), "", "0.0%", inputs=False)
    th = s.field("theta = asin(sqrt(a))", F(f"ASIN(SQRT({A(a)}))", math.asin(math.sqrt(a0))), "radians", "0.0000",
                 inputs=False)
    ang = [F(f"2*ASIN(SQRT({A(x)}))", 2 * math.asin(math.sqrt(v))) for x, v in zip(ps, QAA_P)]
    kk = A(k)
    blocks = [("A: qubit q is 1 with probability p_q (RY by 2 asin(sqrt(p)))", [("ry", q, ang[q]) for q in range(3)])]
    model = [("ry", q, ang[q].value) for q in range(3)]
    for j in range(1, QAA_MAX + 1):
        on = j <= QAA_K
        def g(name, val, cond=f"{kk}>={j}"):
            if isinstance(val, Formula):
                return F(f'IF({cond},{val.text[1:]},"")', val.value if on else "")
            return F(f'IF({cond},"{val}","")', val if on else "")
        rows = [(g("t", CCZ),)]
        rows += [(g("t", "ry"), g("t", q) if False else F(f'IF({kk}>={j},{q},"")', q if on else ""),
                  F(f'IF({kk}>={j},-{ang[q].text[1:]},"")', -ang[q].value if on else "")) for q in range(3)]
        rows += [(g("t", "x 0; x 1; x 2; " + CCZ + "; x 0; x 1; x 2"),)]
        rows += [(g("t", "ry"), F(f'IF({kk}>={j},{q},"")', q if on else ""),
                  F(f'IF({kk}>={j},{ang[q].text[1:]},"")', ang[q].value if on else "")) for q in range(3)]
        blocks.append((f"Round {j}: oracle (sign of 111), A dagger, reflect about 000, A", rows))
        if on:
            model += [(CCZ,)] + [("ry", q, -ang[q].value) for q in range(3)] + [("x 0; x 1; x 2; " + CCZ + "; x 0; x 1; x 2",)] \
                + [("ry", q, ang[q].value) for q in range(3)]
    gates, last = s.circuit(blocks)
    probs = simulate(model, 3)
    good = math.sin((2 * QAA_K + 1) * math.asin(math.sqrt(a0))) ** 2
    assert abs(probs[7] - good) < 1e-9, (probs, good)
    s.heading("Result")
    top = s.row
    first, lastr = outcome_table(s, top, 3, list(range(8)), lambda v: bits(v, 3), ("Value", "Bits", "Outcome", "Count", "Share"))
    shares(s, first, lastr, sh)

    def check(res):
        counts = [r_[0] for r_ in res]
        assert abs(counts[7] / 1000 - good) < 0.06, (counts, good)
        return f"Amplitude amplification: 111 from {a0:.0%} to {counts[7] / 10:.1f}% after {QAA_K} rounds (theory {good:.1%})"
    s.call(f"D{first}:D{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$C${first}:$C${lastr}")], check, fmt="0")
    s.row = lastr + 1
    s.field("Chance of 111, theory", F(f"SIN((2*{kk}+1)*{A(th)})^2", good), "sin^2((2k+1) theta)", "0.0%",
            inputs=False)
    s.field("Best number of rounds", F(f"MAX(0,ROUND(PI()/(4*{A(th)})-1/2,0))",
                                       max(0, round(math.pi / (4 * math.asin(math.sqrt(a0))) - 0.5))),
            "about pi / (4 theta) - 1/2", "0", inputs=False)
    s.bars(f"J{last + 3}", (2, first, lastr), (5, first, lastr), "Measured outcomes", "Outcome", "Share", width=14,
           height=7)
    s.tries([
        ("Set Rounds to 0, 1, 2, 3.", "12% at first, then 76%, 96%, and down to 38%: two rounds are best for "
         "a = 12%, as the Best number of rounds cell says."),
        ("Make the good outcome rarer: p0 = p1 = p2 = 0.3 (a = 2.7%).", "Now about 4 rounds are best, as the "
         "Best number of rounds cell says: the rule is about 0.785 / sqrt(a)."),
        ("Set all p to 0.5.", "a = 1/8: the same as Grover's algorithm with 3 qubits and one marked item.")])
    s.heading("What to notice")
    s.bullets([
        "Rounds needed: about (pi/4)/sqrt(a). Classical repetition needs about 1/a tries: a quadratic speed-up "
        "for any procedure that succeeds with probability a.",
        "Too many rounds overshoot, as in Grover's algorithm. When a is unknown, amplitude estimation (next sheet) "
        "or random round counts help."])
    s.page()
    return s


# ==================================================================== amplitude estimation
QAE_P, QAE_T = 0.3, 5


def qae(book):
    s = Sheet(book, "Amplitude estimation", "Quantum amplitude estimation: measuring a probability",
              "Estimates the probability a that a circuit gives a good outcome to an accuracy of about 1/M with M "
              "uses of the circuit, where sampling needs about 1/M^2.")
    s.heading("What it is for")
    s.para("Estimating a probability by sampling: with M samples the error is about 1/sqrt(M), so 100 times more "
           "accuracy costs 10 000 times more samples. Amplitude estimation gets an error of about 1/M from M "
           "uses: a quadratic saving. It is the core of quantum Monte Carlo methods, option pricing and risk "
           "analysis (see the Finance workbook).")
    s.heading("The idea in plain words")
    s.bullets([
        "A prepares qubit 5 with probability a of being 1: RY by 2 theta, with sin^2 theta = a.",
        "The Grover operator Q of amplitude amplification is here a rotation RY by 4 theta. Its eigenvalues are "
        "e^(+-2 i theta): the probability sits in a phase.",
        "Phase estimation with 5 counting qubits reads that phase: y / 32 is about theta / pi (or 1 - theta / "
        "pi). Then a = sin^2(pi y / 32)."])
    s.heading("Inputs")
    p = s.field("Probability a to estimate", QAE_P, "between 0 and 1", "0.000")
    b, sh = s.settings()
    th = s.field("theta = asin(sqrt(a))", F(f"ASIN(SQRT({A(p)}))", math.asin(math.sqrt(QAE_P))), "", "0.0000",
                 inputs=False)
    thv = math.asin(math.sqrt(QAE_P))
    tgt = QAE_T
    rows = [("ry", tgt, F(f"2*{A(th)}", 2 * thv))]
    crs = []
    for kq in range(QAE_T):
        crs += cry(F(f"4*{A(th)}*2^{kq}", 4 * thv * 2 ** kq), kq, tgt)
    iq = inverse_qft_rows(QAE_T)
    blocks = [("Counting qubits 0-4 in superposition", [("; ".join(f"h {q}" for q in range(QAE_T)),)]),
              ("A: qubit 5 is 1 with probability a", rows),
              ("Controlled Q^(2^k) = controlled RY(4 theta 2^k), k = 0..4", crs),
              ("Inverse QFT on the counting qubits", [(t_,) for t_, _ in iq])]
    gates, last = s.circuit(blocks)
    model = simulate([("; ".join(f"h {q}" for q in range(QAE_T)),), ("ry", tgt, 2 * thv)] +
                     [tuple(x.value if isinstance(x, Formula) else x for x in g) for g in crs] + [(t_,) for t_, _ in iq], 6)
    py = [model[y] + model[y + 32] for y in range(32)]
    best = max(range(32), key=lambda y: py[y])
    assert best in (6, 26), best
    s.heading("Result")
    top = s.row
    s.table("A", top, ("y", "Count", "Share", "a = sin^2(pi y / 32)"), [])
    s.put(f"F{top}", "Outcome", BOLD)
    s.put(f"G{top}", "Count", BOLD)
    first, lastr = top + 1, top + 32
    for y in range(32):
        rr = first + y
        s.put(f"A{rr}", y, fmt="0")
        s.put(f"B{rr}", F(f"SUMIF($H${first}:$H${first + 63},A{rr},$G${first}:$G${first + 63})", None), fmt="0")
        s.put(f"C{rr}", F(f"IF({A(sh)}=0,0,B{rr}/{A(sh)})", None), fmt="0.0%")
        s.put(f"D{rr}", F(f"SIN(PI()*A{rr}/32)^2", math.sin(math.pi * y / 32) ** 2), fmt="0.000")
    for i in range(64):
        rr = first + i
        s.put(f"H{rr}", F(f'IFERROR(BIN2DEC(RIGHT(F{rr},5)),"")', None), NOTE)
    s.put(f"H{top}", "y", BOLD)

    def check(res):
        rows = [r_ for r_ in res if r_ and r_[0] not in (None, "")]
        cnt = [0] * 32
        for o, c in rows:
            cnt[int(o[-5:], 2)] += c
        y = max(range(32), key=lambda i: cnt[i])
        est = math.sin(math.pi * y / 32) ** 2
        assert y in (6, 26) and abs(est - QAE_P) < 0.02, (y, est)
        return f"Amplitude estimation: a = {QAE_P} estimated as {est:.3f} (y = {y}, {cnt[y]} of 1000 shots)"
    s.call(f"F{first}:G{first + 63}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b))], check, fmt="0")
    s.ws[f"F{first}"].number_format = "@"
    s.row = lastr + 1
    est = s.field("Estimate of a", F(f"INDEX($D${first}:$D${lastr},MATCH(MAX($B${first}:$B${lastr}),$B${first}:$B${lastr},0))",
                                     None), "from the most frequent y", "0.000", inputs=False)
    s.field("Error", F(f"{A(est)}-{A(p)}", None), "", "0.000", inputs=False)
    s.field("Error of plain sampling with as many uses", F(f"SQRT({A(p)}*(1-{A(p)})/31)",
                                                           math.sqrt(QAE_P * (1 - QAE_P) / 31)),
            "31 uses of Q, as sqrt(a(1-a)/31)", "0.000", inputs=False)
    s.para("Columns F and G hold the outcomes as they came (target qubit 5 first, then the counting bits); H reads y "
           "from them. Unused rows show #N/A.", NOTE)
    s.bars(f"J{last + 3}", (1, first, lastr), (3, first, lastr), "Measured y: two peaks, y and 32 - y", "y", "Share",
           width=14, height=7)
    s.tries([
        ("Set a to 0.5, 0.1, 0.9.", "The peaks move; the estimate stays within about 0.03 of a."),
        ("Set a to 0.146 (= sin^2(pi/8)).", "y = 4 exactly: the estimate is exact, as in phase estimation when "
         "the phase fits the bits."),
        ("Compare the two error cells.", "With the sample a = 0.3 the estimate is off by about 0.01, from 31 uses "
         "of Q; 31 plain samples would typically be off by about 0.08. With more counting qubits the gap grows.")])
    s.heading("What to notice")
    s.bullets([
        "The two peaks y and 32 - y give the same a: the eigenvalues e^(+-2 i theta) come in pairs.",
        "Iterative versions (IQAE) avoid the Fourier transform and the many counting qubits; the Finance workbook "
        "uses that idea for option pricing."])
    s.page()
    return s


# ==================================================================== quantum walk
WALK_STEPS, WALK_MAX, WALK_START, WALK_N = 6, 7, 8, 16
INC = "ccx 4 0 5; ccx 5 1 6; ccx 6 2 3; ccx 5 1 6; ccx 5 1 2; ccx 4 0 5; ccx 4 0 1; cx 4 0"
DEC = "; ".join(reversed(INC.split("; ")))
STEP = "h 4; " + INC + "; x 4; " + DEC + "; x 4"


def walk(book):
    s = Sheet(book, "Quantum walk", "A quantum walk: spreading faster than a random walk",
              "A walker on a line of 16 places, moved by a quantum coin: it spreads in proportion to the number of "
              "steps, where a random walker spreads with its square root.")
    s.heading("What it is for")
    s.para("Random walks explore graphs: searching, sampling, ranking. Quantum walks replace the coin toss by a "
           "quantum coin, and the paths interfere. On a line the quantum walker gets about k places away after k "
           "steps, a random walker about sqrt(k). Quantum walks give fast algorithms for search on graphs, for "
           "element distinctness and for evaluating formulas.")
    s.heading("The idea in plain words")
    s.bullets([
        "Qubits 0-3 hold the place (0-15); qubit 4 is the coin. The walker starts at place 8, in the middle.",
        "A step: H on the coin (a quantum coin toss), then move +1 where the coin is 1 and -1 where it is 0. The "
        "walker goes both ways at once.",
        "Paths that end at the same place interfere: in the middle they cancel, at the edges they add up. The "
        "distribution gets two peaks moving outwards, not one bump in the middle.",
        "The coin starts in (|0> + i|1>)/sqrt(2), so the walk is symmetric. Qubits 5 and 6 help the +1 and -1 "
        "and end at 0."])
    s.heading("Inputs")
    k = s.field("Steps (0-7)", WALK_STEPS, "the line has 16 places: 7 steps stay inside it", "0",
                choices=range(WALK_MAX + 1))
    b, sh = s.settings()
    kk = A(k)
    blocks = [("Start: the walker at place 8; the coin (|0> + i|1>)/sqrt(2)", [("x 3; h 4; s 4",)])]
    for j in range(1, WALK_MAX + 1):
        blocks.append((f"Step {j}: coin toss, then +1 if the coin is 1, -1 if it is 0",
                       [(F(f'IF({kk}>={j},"{STEP}","")', STEP if j <= WALK_STEPS else ""),)]))
    gates, last = s.circuit(blocks)
    for i, line in enumerate(("+1 on qubits 0-3, done only where the coin (qubit 4) is 1: the top bit flips when the",
                              "three below are 1, then the next, ... (ccx with helpers 5 and 6). -1 is the same gates",
                              "in reverse order, done where the coin is 0 (x 4 around it).")):
        s.put(f"J{last + 2 + i}", line, NOTE)
    probs = simulate([("x 3; h 4; s 4",)] + [(STEP,)] * WALK_STEPS, 7)
    place = [probs[x] + probs[x + 16] for x in range(WALK_N)]
    s.heading("Result")
    top = s.row
    s.table("A", top, ("Place", "Coin 0", "Coin 1", "Count 0", "Count 1", "Quantum", "Random walk"), [])
    first, lastr = top + 1, top + WALK_N
    for x in range(WALK_N):
        rr = first + x
        d = x - WALK_START
        s.put(f"A{rr}", x, fmt="0")
        s.put(f"B{rr}", "000" + bits(x, 4), NOTE)
        s.put(f"C{rr}", "001" + bits(x, 4), NOTE)
        s.put(f"F{rr}", F(f"IF({A(sh)}=0,0,(D{rr}+E{rr})/{A(sh)})", None), fmt="0.0%")
        rw = math.comb(WALK_STEPS, (WALK_STEPS + d) // 2) / 2 ** WALK_STEPS if abs(d) <= WALK_STEPS and \
            (WALK_STEPS + d) % 2 == 0 else 0
        s.put(f"G{rr}", F(f"IF(AND(ABS(A{rr}-{WALK_START})<={kk},MOD({kk}+A{rr}-{WALK_START},2)=0),"
                          f"COMBIN({kk},({kk}+A{rr}-{WALK_START})/2)/2^{kk},0)", rw), fmt="0.0%")

    def check(res):
        got = [(r_[0] + r_[1]) / 1000 for r_ in res]
        assert all(abs(g - p) < 0.06 for g, p in zip(got, place)), (got, place)
        assert got[4] > 0.2 and got[12] > 0.2 and got[8] < 0.2, got
        return "Quantum walk: after 6 steps peaks at places 4 and 12 (" + f"{got[4]:.0%}, {got[12]:.0%}" + \
            "); the random walk peaks at 8"
    s.call(f"D{first}:E{lastr}", "QCOUNTS", [R(gates), R(A(sh)), R(A(b)), R(f"$B${first}:$C${lastr}")], check, fmt="0")
    s.row = lastr + 1
    s.para("Coin 0 and Coin 1 are the outcomes asked for: helpers 0, the coin, then the place in 4 bits. The random "
           "walk column is the binomial distribution: C(k, (k + d)/2) / 2^k at distance d.", NOTE)
    s.field("Spread, quantum (standard deviation)", F(f"SQRT(SUMPRODUCT(F{first}:F{lastr},(A{first}:A{lastr}-{WALK_START})^2))",
                                                      None), "places", "0.00", inputs=False)
    s.field("Spread, random walk", F(f"SQRT({kk})", math.sqrt(WALK_STEPS)), "sqrt(steps)", "0.00", inputs=False)
    s.bars(f"J{last + 6}", (1, first, lastr), (6, first, lastr), "Where the walker is", "Place", "Share",
           width=15, height=7.5, series=[(7, first, lastr, "Random walk")], name="Quantum walk")
    s.tries([
        ("Set Steps to 1, 2, 3.", "Up to 3 steps the two walks look the same: interference needs a few steps to "
         "show."),
        ("Set Steps to 5, 6, 7.", "The quantum walker splits into two groups moving away from 8; the random walker "
         "stays bunched around 8. Compare the two spreads."),
        ("Set Steps to 0.", "Nothing moves: the walker is at 8.")])
    s.heading("What to notice")
    s.bullets([
        "After k steps the quantum walk's spread grows like k (about 0.54 k for long walks); the random walk's like "
        "sqrt(k). That linear spreading is what quantum search on graphs exploits.",
        "The walker is only on even or only on odd places: each step changes the place by 1.",
        "Continuous-time quantum walks, without a coin, are time evolution under a graph's adjacency matrix: "
        "QEVOLVE can run them."])
    s.page()
    return s


# ==================================================================== the workbook
FILE = "QNative-fundamental-algorithms.xlsx"
INTRO = (
    "Ten algorithms that every introduction to quantum computing teaches, each on its own sheet, each small "
    "enough to run on this computer in a moment: 4 to 12 qubits. The circuits are the real ones, gate by gate; "
    "only the sizes are small.",
    "Each sheet explains what the algorithm is for and how it works, lets you change its inputs, runs it, and "
    "checks the answer with ordinary Excel formulas. The Try this boxes are short experiments.")
LESSONS = (
    ("QFT", "The quantum Fourier transform: finding the frequency of a wave", "4", "-"),
    ("Phase estimation", "Reading the eigenvalue of an operation into bits (QPE)", "5", "QFT"),
    ("Shor", "Factoring 15 by finding the period of a^x mod 15", "12", "QFT, Phase estimation"),
    ("Deutsch-Jozsa", "Constant or balanced, in one question", "4", "-"),
    ("Bernstein-Vazirani", "A hidden bit string, in one question", "7", "Deutsch-Jozsa"),
    ("Simon", "A hidden XOR-period, exponentially faster than classically", "6", "Bernstein-Vazirani"),
    ("Grover", "Searching 16 items in 3 rounds", "6", "-"),
    ("Amplitude amplification", "Grover's idea for any state preparation (QAA)", "3", "Grover"),
    ("Amplitude estimation", "Measuring a probability with a quadratic saving (QAE)", "6",
     "Phase estimation, Amplitude amplification"),
    ("Quantum walk", "A walker that spreads faster than a random one", "7", "-"))
PATH = (
    "Interference and oracles: Deutsch-Jozsa, then Bernstein-Vazirani, then Simon. Each adds one idea to the "
    "same circuit.",
    "Fourier: QFT, then Phase estimation, then Shor. Shor is phase estimation of a multiplication.",
    "Search: Grover, then Amplitude amplification, then Amplitude estimation.",
    "Quantum walk stands on its own.")


def build(book):
    for f in (qft, qpe, shor, deutsch_jozsa, bernstein_vazirani, simon, grover, qaa, qae, walk):
        f(book)
    start_sheet(book, INTRO, LESSONS, PATH)
    glossary_sheet(book)
