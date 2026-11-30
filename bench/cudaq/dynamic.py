# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Quantag IT Solutions GmbH
"""A three-qubit repetition code for R rounds (the argument): each round a small error RX(0.2) on every data
qubit, the parities measured on two ancillas mid-circuit, the flip corrected by gates conditioned on both
syndrome bits, the ancillas reset; then the data read. 2000 shots (cudaq.run). Prints the shots that read 000."""
import sys
from common import now
import cudaq


@cudaq.kernel
def code(rounds: int) -> int:
    q = cudaq.qvector(5)
    for r in range(rounds):
        for i in range(3):
            rx(0.2, q[i])
        x.ctrl(q[0], q[3])
        x.ctrl(q[1], q[3])
        x.ctrl(q[1], q[4])
        x.ctrl(q[2], q[4])
        s0 = mz(q[3])
        s1 = mz(q[4])
        if s0 and not s1:
            x(q[0])
        if s0 and s1:
            x(q[1])
        if s1 and not s0:
            x(q[2])
        reset(q[3])
        reset(q[4])
    d0 = mz(q[0])
    d1 = mz(q[1])
    d2 = mz(q[2])
    return int(d0) + 2 * int(d1) + 4 * int(d2)


rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 1
times = []
for run in range(2):                              # cold (with CUDA-Q's JIT), then warm
    t0 = now()
    out = cudaq.run(code, rounds, shots_count=2000)
    times.append(now() - t0)
print(f"result dynamic {sum(1 for v in out if v == 0)} of 2000\ntime {times[0]:.6f} {times[1]:.6f}")
