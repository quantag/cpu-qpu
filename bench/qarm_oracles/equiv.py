# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""WP3: is a decomposed or transpiled oracle still the phase oracle, superpositions included?

The X/CNOT/Toffoli/Z oracle is settled by checking every basis input (docs/qarm_oracle_study.md, section 3). Once
its Toffolis become Clifford+T, or Qiskit rewrites it into an IBM basis (rz, sx, x, cx), that argument no longer
holds: intermediate states are superpositions and phases can cancel or not. So the rewritten circuit is run on the
uniform superposition of the inputs, with every work qubit 0, and its final state is compared with the ideal

    sum over x of (-1)^f(x) |x>|0> / sqrt(2^n)

by the overlap |<ideal|out>|, which must be 1 to 1e-9 (a global phase is allowed). A wrong relative phase between
any two inputs, a work qubit left entangled, or a missing gate lowers it.

The simulation is sparse ({basis state: amplitude}). A Toffoli's decomposition branches the state only inside the
Toffoli, so the state holds about 2^n entries however many work qubits there are; a cap stops a run that grows
past it. The rewritten circuits are logical (no device coupling map): routing is WP4's.
"""
import cmath
import math

T_CAP = 1 << 21


def toffoli_clifford_t(a, b, c):
    """The standard exact decomposition (Nielsen and Chuang, Fig. 4.9): 7 T or T-dagger, 6 CNOT, 2 H."""
    return [("h", c), ("cx", b, c), ("tdg", c), ("cx", a, c), ("t", c), ("cx", b, c), ("tdg", c), ("cx", a, c),
            ("t", b), ("t", c), ("h", c), ("cx", a, b), ("t", a), ("tdg", b), ("cx", a, b)]


def clifford_t(gates):
    out = []
    for g in gates:
        out += toffoli_clifford_t(*g[1:]) if g[0] == "ccx" else [g]
    return out


def to_qiskit(nq, gates):
    from qiskit import QuantumCircuit
    qc = QuantumCircuit(nq)
    for g in gates:
        if g[0] == "gphase":
            continue
        getattr(qc, {"z": "z", "x": "x", "cx": "cx", "ccx": "ccx", "h": "h", "t": "t", "tdg": "tdg"}[g[0]])(*g[1:])
    return qc


def from_qiskit(qc):
    out = []
    for inst in qc.data:
        qs = [qc.find_bit(q).index for q in inst.qubits]
        name = inst.operation.name
        if name == "rz":
            out.append(("rz", qs[0], float(inst.operation.params[0])))
        elif name in ("sx", "x", "cx"):
            out.append((name, *qs))
        elif name == "barrier":
            continue
        else:
            raise ValueError(f"unexpected gate {name}")
    return out


def transpile_ibm(nq, gates, level=1):
    """Qiskit's logical rewrite into an IBM basis, without a device: rz, sx, x, cx."""
    import warnings
    warnings.filterwarnings("ignore")
    from qiskit import transpile
    t = transpile(to_qiskit(nq, gates), basis_gates=["rz", "sx", "x", "cx"], optimization_level=level,
                  seed_transpiler=1)
    gp = t.global_phase
    return from_qiskit(t), float(gp)


def _qubits(g):
    return g[1:2] if g[0] == "rz" else g[1:]


def reorder(gates):
    """The same circuit, its gates in another topological order, chosen so that few qubits are in superposition at
    once. Qiskit writes its DAG out in an order that interleaves independent Toffolis, which opens many
    superpositions at the same time and makes a sparse state explode. Each step runs, among the gates that are
    ready, the first of: a single-qubit gate on an open qubit (one after an odd number of sx), a gate on an open
    qubit, else the earliest. Reordering gates that share no qubit changes nothing in the circuit."""
    import heapq
    queues = {}
    for i, g in enumerate(gates):
        for q in _qubits(g):
            queues.setdefault(q, []).append(i)
    head = {q: 0 for q in queues}

    def ready(i):
        return all(queues[q][head[q]] == i for q in _qubits(gates[i]))
    open_ = {}                                    # qubit -> sx count parity
    tiers = ([], [], [])                          # heaps: 1q on open, any on open, rest

    def tier(i):
        qs = _qubits(gates[i])
        on_open = any(open_.get(q) for q in qs)
        return 0 if on_open and len(qs) == 1 else 1 if on_open else 2

    def push(i):
        heapq.heappush(tiers[tier(i)], i)
    for q, lst in queues.items():
        if ready(lst[0]):
            push(lst[0])
    done, out = [False] * len(gates), []
    while any(tiers):
        t = next(k for k in range(3) if tiers[k])
        i = heapq.heappop(tiers[t])
        if done[i]:
            continue
        if tier(i) != t:                          # its tier changed since it was pushed
            push(i)
            continue
        done[i] = True
        g = gates[i]
        out.append(g)
        if g[0] in ("sx", "h"):
            open_[g[1]] = not open_.get(g[1])
        for q in _qubits(g):
            head[q] += 1
            if head[q] < len(queues[q]):
                j = queues[q][head[q]]
                if not done[j] and ready(j):
                    push(j)
        if g[0] in ("sx", "h"):                   # the qubit's waiting gates change tier
            for k in range(3):
                for j in list(tiers[k]):
                    if g[1] in _qubits(gates[j]) and tier(j) != k:
                        push(j)
    assert len(out) == len(gates)
    return out


def transpile_ibm_windows(nq, gates, level=1, window=12):
    """transpile_ibm on consecutive windows of `window` original gates, concatenated: every gate's translation and
    the optimizations inside a window are checked, those across window boundaries are not. A sparse state stays
    small because no window holds more than a few Toffolis. Returns (gates, global phase)."""
    out, gp = [], 0.0
    for k in range(0, len(gates), window):
        g, p = transpile_ibm(nq, gates[k:k + window], level)
        out += reorder(g)
        gp += p
    return out, gp


_H = 1 / math.sqrt(2)


def run(state, gates, cap=T_CAP):
    """Apply gates to a sparse state {basis: amplitude}."""
    for g in gates:
        k = g[0]
        if k == "x":
            m = 1 << g[1]
            state = {s ^ m: a for s, a in state.items()}
        elif k == "cx":
            c, m = 1 << g[1], 1 << g[2]
            state = {(s ^ m) if s & c else s: a for s, a in state.items()}
        elif k == "ccx":
            c1, c2, m = 1 << g[1], 1 << g[2], 1 << g[3]
            state = {(s ^ m) if s & c1 and s & c2 else s: a for s, a in state.items()}
        elif k in ("z", "t", "tdg", "s", "sdg", "rz"):
            m = 1 << g[1]
            if k == "rz":                         # exp(-i theta Z / 2)
                p0, p1 = cmath.exp(-0.5j * g[2]), cmath.exp(0.5j * g[2])
            else:
                p0, p1 = 1, {"z": -1, "t": cmath.exp(0.25j * math.pi), "tdg": cmath.exp(-0.25j * math.pi),
                             "s": 1j, "sdg": -1j}[k]
            state = {s: a * (p1 if s & m else p0) for s, a in state.items()}
        elif k in ("h", "sx"):
            m = 1 << g[1]
            if k == "h":
                u00, u01, u10, u11 = _H, _H, _H, -_H
            else:                                 # sqrt(X) = [[1+i, 1-i], [1-i, 1+i]] / 2
                u00 = u11 = (1 + 1j) / 2
                u01 = u10 = (1 - 1j) / 2
            new = {}
            for s, a in state.items():
                s0, s1 = s & ~m, s | m
                if s & m:                         # a on |1>: column 1
                    new[s0] = new.get(s0, 0) + u01 * a
                    new[s1] = new.get(s1, 0) + u11 * a
                else:
                    new[s0] = new.get(s0, 0) + u00 * a
                    new[s1] = new.get(s1, 0) + u10 * a
            state = {s: a for s, a in new.items() if abs(a) > 1e-13}
            if len(state) > cap:
                raise OverflowError(f"the sparse state grew past {cap} entries")
        else:
            raise ValueError(f"unexpected gate {k}")
    return state


def overlap(circ, gates, bits, f, global_phase=0.0):
    """|<ideal|U|uniform inputs, work 0>| for gates on circ's qubits; f(x) -> bool is the reference. The sparse
    state may hold at most 2^(bits + 10) entries (1,024 per input), so a run that would blow up stops early."""
    first = circ["first"]
    amp = 1 / math.sqrt(1 << bits)
    start = {x << first: amp for x in range(1 << bits)}
    out = run(start, gates, cap=1 << (bits + 10))
    ph = cmath.exp(1j * global_phase)
    ov = sum(((-1) ** f(x)) * amp * out.get(x << first, 0) * ph for x in range(1 << bits))
    norm = math.sqrt(sum(abs(a) ** 2 for a in out.values()))
    return abs(ov), norm, len(out)
