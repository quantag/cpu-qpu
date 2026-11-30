# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""GHZ on n qubits, 1000 shots (cudaq.sample). Prints how many shots are all 0 or all 1."""
import sys
from common import now
import cudaq


@cudaq.kernel
def ghz(n: int):
    q = cudaq.qvector(n)
    h(q[0])
    for i in range(1, n):
        x.ctrl(q[i - 1], q[i])
    mz(q)


n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
times = []
for run in range(2):                              # cold (with CUDA-Q's JIT), then warm
    t0 = now()
    counts = cudaq.sample(ghz, n, shots_count=1000)
    times.append(now() - t0)
good = sum(c for b, c in counts.items() if b in ("0" * n, "1" * n))
print(f"result ghz {good} of 1000\ntime {times[0]:.6f} {times[1]:.6f}")
