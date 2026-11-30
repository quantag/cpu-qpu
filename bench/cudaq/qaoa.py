# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""QAOA for MaxCut on a ring of n with chords (i, i + n/2), 3 layers: 20 energies at 20 angle settings
(cudaq.observe 20 times). Prints the energies' sum and the first."""
import sys
from common import now
import cudaq
from cudaq import spin

P, EVALS = 3, 20


@cudaq.kernel
def qaoa(n: int, ea: list[int], eb: list[int], theta: list[float]):
    q = cudaq.qvector(n)
    h(q)
    for l in range(3):
        for e in range(len(ea)):                  # exp(-i gamma/2 Z_a Z_b)
            x.ctrl(q[ea[e]], q[eb[e]])
            rz(theta[2 * l], q[eb[e]])
            x.ctrl(q[ea[e]], q[eb[e]])
        for j in range(n):                        # exp(-i beta X_j)
            rx(2 * theta[2 * l + 1], q[j])


n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
edges = [(i, (i + 1) % n) for i in range(n)] + [(i, i + n // 2) for i in range(n // 2)]
ea, eb = [a for a, _ in edges], [b for _, b in edges]
H = -0.5 * len(edges)
for a, b in edges:
    H += 0.5 * spin.z(a) * spin.z(b)
times = []
for run in range(2):                              # cold (with CUDA-Q's JIT), then warm
    t0 = now()
    total, first = 0.0, None
    for i in range(EVALS):
        th = []
        for l in range(P):
            th += [0.1 * (l + 1) + 0.01 * i, 0.4 - 0.1 * l - 0.005 * i]
        e = cudaq.observe(qaoa, H, n, ea, eb, th).expectation()
        total += e
        first = e if first is None else first
    times.append(now() - t0)
print(f"result qaoa {total:.10f} {first:.10f}\ntime {times[0]:.6f} {times[1]:.6f}")
