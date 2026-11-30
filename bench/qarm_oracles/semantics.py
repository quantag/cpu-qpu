# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""WP3: the generated oracle's semantics against independent references (predicates/semantics.c).

qoracle checks its circuit against the machine code run in a CPU emulator, which establishes circuit = machine
code. This checks the other link, machine code = what the C source means: each predicate gets a Python reference
written from the C standard (truncating division, two's-complement conversion, unsigned wrap-around), and the
phase oracle's signs on all 256 inputs must equal it."""
import math


def sc(x):                                        # (signed char)x
    x &= 0xFF
    return x - 256 if x >= 128 else x


def cdiv(a, b):                                   # C's /: toward zero
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def cmod(a, b):                                   # C's %: a - (a / b) * b
    return a - cdiv(a, b) * b


TABLE = [7, 3, 12, 9, 0, 15, 5, 10, 1, 14, 6, 2, 13, 8, 4, 11]


def _branches(x):
    k = x & 3
    if k == 0:
        return x > 100
    if k == 1:
        return (x >> 2) % 3 == 1
    if k == 2:
        return x < 40 or x > 240
    return (x ^ 0x5A) < 0x20


def _stack(x):
    a = [(x >> (2 * i)) & 3 for i in range(4)]
    return a[x >> 6] == 1 and a[0] != a[1]


def _wrap(x):
    u = (x * 40503 + 0xFFFFF000) % (1 << 32)
    return ((u >> 12) & 0xFF) == 0x2A or (u >> 24) == 0x01


REFERENCES = {
    "signed_cmp": lambda x: -100 < sc(x) < -5,
    "wrap": _wrap,
    "signed_div": lambda x: cdiv(sc(x), 3) == -4 or cmod(sc(x), 5) == -2,
    "arith_shift": lambda x: (sc(x) >> 2) == -3 or (sc(x) >> 5) == 2,    # Python's >> is arithmetic
    "branches": _branches,
    "lookup": lambda x: (TABLE[x & 15] ^ (x >> 4)) == 5,
    "stack_array": _stack,
    "multiply": lambda x: (x & 15) * (x >> 4) == 36 or (x & 15) * (x >> 4) * 3 == 105,
}


def check_all(src, bits=8):
    """{name: {"check", "qubits", "toffoli", "solutions"}} for every predicate, built from src by qoracle."""
    import qoracle
    import qarm_exec
    out = {}
    for name, ref in REFERENCES.items():
        o = qoracle.build(src, name, [f"x:{bits}"], mode="phase")
        c = o.circuit
        circ = {"n": c.nqubits, "first": dict((n, f) for n, f, _ in c.regs)["x"], "list": c.gates}
        sign = qarm_exec.oracle_signs(circ, bits)
        bad = [x for x in range(1 << bits) if (sign[x] == -1) != bool(ref(x))]
        out[name] = {"check": "ok" if not bad else f"differs at x = {bad[:5]}", "qubits": c.nqubits,
                     "toffoli": sum(g[0] == "ccx" for g in c.gates),
                     "solutions": sum(bool(ref(x)) for x in range(1 << bits))}
    return out
