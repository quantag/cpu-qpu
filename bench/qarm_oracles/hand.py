# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""A hand-optimized phase oracle for bounded subset sum (WP2's "manual" baseline).

Written gate by gate for this one problem, with the usual reversible-arithmetic techniques. It is meant to be a
competent design, not a proven optimum:

  count += x_i and sum += x_i * W_i for each item i, in place:
    - the first item is copied, not added: the registers start at 0, so CNOTs from x_0 suffice (no Toffoli);
    - each later addition of a constant controlled by x_i is a ripple-carry adder. The carries go into ancillas,
      one Toffoli each (a majority with CNOT conjugation), and are uncomputed inside the same addition from the
      updated sum, so the carry ancillas are reused by every item;
    - each addition is only as wide as the running maximum needs (the prefix sums of W), so the top carries,
      which are always 0, are never computed.
  e = (sum == T)       X on the bits of sum where T is 0, an AND of all bits (a Toffoli V-chain), X again
  l = (count <= K)     the borrow of count - (K + 1), as a chain of one Toffoli per bit
  the phase on e AND l, and everything undone in reverse (every gate is its own inverse).

Gates: X, CNOT, Toffoli, Z, as in the generated and library oracles (bench/qarm_oracles/run.py counts all three
the same way and checks them on every input).
"""


class _B:
    def __init__(self):
        self.n = 0
        self.g = []

    def reg(self, k):
        r = list(range(self.n, self.n + k))
        self.n += k
        return r

    def x(self, q):
        self.g.append(("x", q))

    def cx(self, c, t):
        self.g.append(("cx", c, t))

    def ccx(self, a, b, t):
        self.g.append(("ccx", a, b, t))


def _maj(b, s, y, c, out):
    """out ^= MAJ(s, y, c) with one Toffoli: (s ^ c)(y ^ c) ^ c; s and y restored. y may be None (a 0 bit)."""
    if c is None:                                 # no carry in: MAJ = s AND y
        if y is not None:
            b.ccx(s, y, out)
        return
    if y is None:                                 # MAJ(s, 0, c) = s AND c
        b.ccx(s, c, out)
        return
    b.cx(c, s)
    b.cx(c, y)
    b.ccx(s, y, out)
    b.cx(c, out)
    b.cx(c, y)
    b.cx(c, s)


def _add_const(b, reg, width, const, ctrl, carries):
    """reg[:width] += ctrl * const (no overflow past width), carries uncomputed; carries: width - 1 clean qubits."""
    y = [ctrl if const >> j & 1 else None for j in range(width)]
    c = [None] + carries[:width - 1]              # c[j]: the carry into bit j
    for j in range(width - 1):                    # the carries, from the old reg
        if y[j] is None and c[j] is None:
            c[j + 1] = None                       # always 0: nothing to compute
            continue
        _maj(b, reg[j], y[j], c[j], c[j + 1])
    for j in range(width):                        # the sum bits
        if y[j] is not None:
            b.cx(y[j], reg[j])
        if c[j] is not None:
            b.cx(c[j], reg[j])
    for j in range(width - 2, -1, -1):            # the carries uncomputed, from the new reg (old bit restored)
        if c[j + 1] is None:
            continue
        if y[j] is not None:
            b.cx(y[j], reg[j])
        if c[j] is not None:
            b.cx(c[j], reg[j])
        _maj(b, reg[j], y[j], c[j], c[j + 1])
        if c[j] is not None:
            b.cx(c[j], reg[j])
        if y[j] is not None:
            b.cx(y[j], reg[j])


def _and_all(b, qs, out, anc):
    """out ^= AND of qs (a V-chain on len(qs) - 2 clean ancillas)."""
    k = len(qs)
    if k == 1:
        b.cx(qs[0], out)
        return
    if k == 2:
        b.ccx(qs[0], qs[1], out)
        return
    chain = [("ccx", qs[0], qs[1], anc[0])] + [("ccx", qs[j], anc[j - 2], anc[j - 1]) for j in range(2, k - 1)]
    b.g += chain
    b.ccx(qs[k - 1], anc[k - 3], out)
    b.g += list(reversed(chain))


def _less_than(b, reg, k, anc):
    """anc[-1] = (reg < k) for a constant k, as the borrow chain of reg - k; anc: len(reg) clean qubits."""
    w = len(reg)
    bor = [None] + anc[:w]                        # bor[j]: the borrow into bit j
    for j in range(w):
        kj = k >> j & 1
        if bor[j] is None:                        # bit 0: borrow out = (not r) and k_j
            if kj:
                b.cx(reg[j], bor[j + 1])
                b.x(bor[j + 1])
            else:
                bor[j + 1] = None
            continue
        if kj:                                    # borrow out = not r or borrow = not (r and not borrow)
            b.x(bor[j])
            b.ccx(reg[j], bor[j], bor[j + 1])
            b.x(bor[j])
            b.x(bor[j + 1])
        else:                                     # borrow out = not r and borrow
            b.x(reg[j])
            b.ccx(reg[j], bor[j], bor[j + 1])
            b.x(reg[j])
    return bor[w]


def build(W, T, K):
    """The phase oracle as {"n", "first", "list"} (the format of qarm_exec.oracle_signs)."""
    W = [int(w) for w in W]
    n = len(W)
    b = _B()
    x = b.reg(n)
    sb = max(1, sum(W).bit_length())
    cb = max(1, n.bit_length())
    if T >= 1 << sb:
        raise ValueError("T does not fit the sum")
    s, c = b.reg(sb), b.reg(cb)
    carries = b.reg(max(sb, cb) - 1)
    U = b.g
    prefix = 0
    for i, w in enumerate(W):
        prefix += w
        ws, wc = prefix.bit_length(), (i + 1).bit_length()
        if i == 0:                                # the registers are 0: copy
            for j in range(ws):
                if w >> j & 1:
                    b.cx(x[0], s[j])
            b.cx(x[0], c[0])
            continue
        _add_const(b, s, ws, w, x[i], carries)
        _add_const(b, c, wc, 1, x[i], carries)
    e, l, f = b.reg(1)[0], None, None
    eq_anc = b.reg(max(0, sb - 2))
    zeros = [s[j] for j in range(sb) if not T >> j & 1]
    for q in zeros:
        b.x(q)
    _and_all(b, s, e, eq_anc)
    for q in zeros:
        b.x(q)
    lt_anc = b.reg(cb)
    l = _less_than(b, c, K + 1, lt_anc)
    if l is None:                                 # K + 1 has no set bit below cb: never
        raise ValueError("K + 1 must be below 2^count bits")
    f = b.reg(1)[0]
    fwd = list(U)
    gates = fwd + [("ccx", e, l, f), ("z", f), ("ccx", e, l, f)] + list(reversed(fwd))
    return {"n": b.n, "first": 0, "list": gates, "sum_bits": sb, "count_bits": cb}
