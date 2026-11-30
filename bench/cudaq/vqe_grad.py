# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""VQE: the transverse-field Ising chain H = -sum Z_i Z_i+1 - sum X_i on n qubits, a hardware-efficient ansatz
(4 layers of RY and a CZ ladder, then RY again: 5n parameters); the energy and its full gradient once, by the
parameter-shift rule (cudaq.observe at theta and theta +- pi/2 per parameter). Prints the energy and the
gradient's sum and largest entry."""
import math
import sys
from common import now
import cudaq
from cudaq import spin

L = 4


@cudaq.kernel
def hea(n: int, theta: list[float]):
    q = cudaq.qvector(n)
    for l in range(5):
        for j in range(n):
            ry(theta[l * n + j], q[j])
        if l < 4:
            for j in range(n - 1):
                z.ctrl(q[j], q[j + 1])


n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
H = 0.0 * spin.i(0)
for i in range(n - 1):
    H += -1.0 * spin.z(i) * spin.z(i + 1)
for i in range(n):
    H += -1.0 * spin.x(i)
npar = n * (L + 1)
th = [0.1 + 0.37 * math.sin(1.3 * i) for i in range(npar)]
times = []
for run in range(2):                              # cold (with CUDA-Q's JIT), then warm
    t0 = now()
    e = cudaq.observe(hea, H, n, th).expectation()
    g = []
    for i in range(npar):
        up, dn = list(th), list(th)
        up[i] += math.pi / 2
        dn[i] -= math.pi / 2
        g.append((cudaq.observe(hea, H, n, up).expectation() - cudaq.observe(hea, H, n, dn).expectation()) / 2)
    times.append(now() - t0)
big = max(g, key=abs)
print(f"result vqe {e:.10f} {sum(g):.10f} {big:.10f}\ntime {times[0]:.6f} {times[1]:.6f}")
