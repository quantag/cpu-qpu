// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// Two C functions small enough to run as oracles on today's quantum computers (qcpu_run.py):
//   hidden(x)   = parity(x & 0xB5): Bernstein-Vazirani finds the mask 0xB5 with one call
//   is_three(x) = (x == 3): Grover's search finds 3 with one call
//
//   python3 qcpucc.py --qcpu-mode qoracle --qcpu-export oracle examples/small_oracles.c -o small_oracles
//   python3 qcpu_run.py bv oracle/hidden_phase.qasm --expect 0xB5 --backend preview
//   python3 qcpu_run.py grover oracle/is_three_phase.qasm --expect 3 --backend preview
#include <stdio.h>
#include <qcpu.h>

__qcpu__ int QCPU_RESULT_BITS(1) hidden(int QCPU_BITS(8) x) { return __builtin_parity(x & 0xB5); }
__qcpu__ int QCPU_RESULT_BITS(1) is_three(int QCPU_BITS(2) x) { return x == 3; }

int main(void)
{
    int mask = 0;
    for (int bit = 0; bit < 8; bit++)          /* classically: one call per bit */
        mask |= hidden(1 << bit) << bit;
    printf("hidden mask: 0x%X\n", mask);
    for (int x = 0; x < 4; x++)
        if (is_three(x)) printf("is_three: %d\n", x);
    return 0;
}
