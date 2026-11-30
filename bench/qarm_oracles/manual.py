# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""The hand-assembled phase oracle for bounded subset sum (WP2's "manually constructed" path, first version).

Built the way a Qiskit user would build it, from Qiskit's circuit library, not from the C function:
  s = sum of W[i] over the set bits of x     WeightedAdder(n, W)
  c = number of set bits                     WeightedAdder(n, [1] * n)
  e = (s == T)                               X on the bits where T is 0, an AND of all bits of s, X again
  l = (c <= K)                               IntegerComparator(K + 1, bits of c, geq=False)
  then Z on e AND l, and everything undone (U, phase, U^-1), so every work qubit returns to 0.

It is a fair baseline for "what reuse costs" only if it is a reasonable hand construction; it is not an optimized
one (a tuned design would share the two adders, or count with fewer carries). The study reports it as such.

The circuit is flattened into the same gate set as qoracle's (X, CNOT, Toffoli, Z), so qubits, Toffoli count and
depth are measured the same way for both, and it is verified the same way: on every input, as bit planes.
A multi-controlled X with k controls becomes 2(k - 2) + 1 Toffolis on k - 2 clean ancillas (its own, if the
library gave it some, else fresh ones), the textbook V-chain.
"""
import warnings


def _flatten(qc, qmap, out, alloc):
    """qc's operations onto qubits qmap[i], as ("x", q) ("cx", c, t) ("ccx", a, b, t) tuples."""
    for inst in qc.data:
        op = inst.operation
        qs = [qmap[qc.find_bit(q).index] for q in inst.qubits]
        name = op.name
        if name in ("barrier",):
            continue
        if name == "x":
            out.append(("x", qs[0]))
        elif name == "cx":
            out.append(("cx", qs[0], qs[1]))
        elif name == "ccx":
            out.append(("ccx", qs[0], qs[1], qs[2]))
        elif name.startswith("mcx") or name == "mcx":
            k = op.num_ctrl_qubits
            ctrl, tgt, anc = qs[:k], qs[k], qs[k + 1:]
            ctrl_state = getattr(op, "ctrl_state", (1 << k) - 1)
            flips = [ctrl[i] for i in range(k) if not ctrl_state >> i & 1]
            out.extend(("x", q) for q in flips)
            _mcx(ctrl, tgt, list(anc), out, alloc)
            out.extend(("x", q) for q in flips)
        elif op.definition is not None:
            _flatten(op.definition, qs, out, alloc)
        else:
            raise ValueError(f"no decomposition for {name}")


def _mcx(ctrl, tgt, anc, out, alloc):
    k = len(ctrl)
    if k == 0:
        out.append(("x", tgt))
    elif k == 1:
        out.append(("cx", ctrl[0], tgt))
    elif k == 2:
        out.append(("ccx", ctrl[0], ctrl[1], tgt))
    else:
        while len(anc) < k - 2:
            anc.append(alloc())
        chain = [("ccx", ctrl[0], ctrl[1], anc[0])]
        for j in range(2, k - 1):
            chain.append(("ccx", ctrl[j], anc[j - 2], anc[j - 1]))
        out.extend(chain)
        out.append(("ccx", ctrl[k - 1], anc[k - 3], tgt))
        out.extend(reversed(chain))


def build(W, T, K):
    """The phase oracle as {"n", "first", "list"} (the format qarm_exec.oracle_signs takes)."""
    warnings.filterwarnings("ignore")
    from qiskit import QuantumCircuit
    from qiskit.circuit.library import IntegerComparator, WeightedAdder
    n = len(W)
    sums = WeightedAdder(n, list(W))           # a copy: WeightedAdder converts its list in place
    cnt = WeightedAdder(n, [1] * n)
    m, cb = sums.num_sum_qubits, cnt.num_sum_qubits
    cmp_ = IntegerComparator(cb, K + 1, geq=False)
    # qubits: x | s | sums' work | c | cnt's work | e | l | cmp's work | f
    layout, nq = {}, 0
    for name, size in (("x", n), ("s", m), ("sw", sums.num_qubits - n - m), ("c", cb),
                       ("cw", cnt.num_qubits - n - cb), ("e", 1), ("l", 1), ("lw", cmp_.num_qubits - cb - 1),
                       ("f", 1)):
        layout[name] = list(range(nq, nq + size))
        nq += size
    U = QuantumCircuit(nq)
    U.compose(sums, layout["x"] + layout["s"] + layout["sw"], inplace=True)
    U.compose(cnt, layout["x"] + layout["c"] + layout["cw"], inplace=True)
    if T >= 1 << m:
        raise ValueError(f"T = {T} does not fit the {m}-bit sum")
    zeros = [layout["s"][j] for j in range(m) if not T >> j & 1]
    for q in zeros:
        U.x(q)
    U.mcx(layout["s"], layout["e"][0])
    for q in zeros:
        U.x(q)
    U.compose(cmp_, layout["c"] + layout["l"] + layout["lw"], inplace=True)
    extra = []

    def alloc():
        extra.append(nq + len(extra))
        return extra[-1]

    fwd = []
    _flatten(U, list(range(nq)), fwd, alloc)
    f = layout["f"][0]
    gates = fwd + [("ccx", layout["e"][0], layout["l"][0], f), ("z", f), ("ccx", layout["e"][0], layout["l"][0], f)]
    gates += list(reversed(fwd))                 # every gate here is its own inverse
    return {"n": nq + len(extra), "first": 0, "list": gates, "sum_bits": m, "count_bits": cb}
