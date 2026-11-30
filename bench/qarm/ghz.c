/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * GHZ on n qubits, 1000 shots (QCIRC). Prints how many shots are all 0 or all 1. */
#include <stdio.h>
#include <stdlib.h>
#include "qarm.h"
#include "bench.h"

int main(int argc, char **argv)
{
    int n = argc > 1 ? atoi(argv[1]) : 8, shots = 1000;
    qarm_gate g[64];
    g[0] = (qarm_gate){QARM_G_H, 0, 0, 0, 0, 0};
    for (int q = 1; q < n; q++) g[q] = (qarm_gate){QARM_G_CX, (uint8_t)(q - 1), (uint8_t)q, 0, 0, 0};
    qarm_circuit c = {(uint32_t)n, (uint32_t)n, g};
    static uint64_t s[1000];
    double times[2];
    for (int run = 0; run < 2; run++) {
        double t0 = bench_now();
        if (qarm_run(&c, shots, s) < 0) return 2;
        times[run] = bench_now() - t0;
    }

    uint64_t ones = (1ULL << n) - 1;
    int ghz = 0;
    for (int i = 0; i < shots; i++) ghz += s[i] == 0 || s[i] == ones;
    printf("result ghz %d of %d\ntime %.6f %.6f\n", ghz, shots, times[0], times[1]);
    return 0;
}
