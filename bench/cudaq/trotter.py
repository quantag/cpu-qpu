# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""Time evolution of the Ising chain H = sum Z_i Z_i+1 + 0.7 sum X_i on n qubits from |0..0>, t = 1, by the
second-order product formula with 50 steps (the terms forward, then backward, each a half step); <Z_0(t)>."""
import sys
from common import now
import cudaq
from cudaq import spin


@cudaq.kernel
def evolve(n: int, steps: int, dt: float):
    q = cudaq.qvector(n)
    for s in range(steps):
        for i in range(n - 1):                    # forward: the ZZ terms, then the X terms
            x.ctrl(q[i], q[i + 1])
            rz(dt, q[i + 1])                      # exp(-i (dt/2) Z Z) = CX, RZ(dt), CX
            x.ctrl(q[i], q[i + 1])
        for i in range(n):
            rx(0.7 * dt, q[i])                    # exp(-i (dt/2) 0.7 X)
        for i in range(n):                        # backward
            rx(0.7 * dt, q[n - 1 - i])
        for i in range(n - 1):
            j = n - 2 - i
            x.ctrl(q[j], q[j + 1])
            rz(dt, q[j + 1])
            x.ctrl(q[j], q[j + 1])


n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
times = []
for run in range(2):                              # cold (with CUDA-Q's JIT), then warm
    t0 = now()
    z0 = cudaq.observe(evolve, spin.z(0), n, 50, 1.0 / 50).expectation()
    times.append(now() - t0)
print(f"result trotter {z0:.10f}\ntime {times[0]:.6f} {times[1]:.6f}")
