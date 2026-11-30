/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * A three-qubit repetition code for R rounds (the argument): each round a small error RX(0.2) on every data
 * qubit, the parities measured on two ancillas mid-circuit, the flip corrected by gates conditioned on both
 * syndrome bits, the ancillas reset; then the data read. 2000 shots (QDCIRC). Prints the shots that read 000. */
#include <stdio.h>
#include <stdlib.h>
#include "qarm.h"
#include "bench.h"

int main(int argc, char **argv)
{
    int rounds = argc > 1 ? atoi(argv[1]) : 1, shots = 2000, k = 0;
    qarm_gate *g = malloc(sizeof *g * (size_t)(rounds * 14 + 3));
    for (int r = 0; r < rounds; r++) {
        for (int q = 0; q < 3; q++) g[k++] = (qarm_gate){QARM_G_RX, (uint8_t)q, 0, 0, 0, 0.2};
        g[k++] = (qarm_gate){QARM_G_CX, 0, 3, 0, 0, 0};
        g[k++] = (qarm_gate){QARM_G_CX, 1, 3, 0, 0, 0};
        g[k++] = (qarm_gate){QARM_G_CX, 1, 4, 0, 0, 0};
        g[k++] = (qarm_gate){QARM_G_CX, 2, 4, 0, 0, 0};
        g[k++] = (qarm_gate){QARM_G_MEASURE, 3, 0, 0, 0, 0};
        g[k++] = (qarm_gate){QARM_G_MEASURE, 4, 1, 0, 0, 0};
        g[k++] = (qarm_gate){QARM_G_X, 0, 0, 0, QARM_IF(0, 2, 1), 0};
        g[k++] = (qarm_gate){QARM_G_X, 1, 0, 0, QARM_IF(0, 2, 3), 0};
        g[k++] = (qarm_gate){QARM_G_X, 2, 0, 0, QARM_IF(0, 2, 2), 0};
        g[k++] = (qarm_gate){QARM_G_RESET, 3, 0, 0, 0, 0};
        g[k++] = (qarm_gate){QARM_G_RESET, 4, 0, 0, 0, 0};
    }
    for (int q = 0; q < 3; q++) g[k++] = (qarm_gate){QARM_G_MEASURE, (uint8_t)q, (uint8_t)(2 + q), 0, 0, 0};
    qarm_dcircuit c = {5, (uint32_t)k, 5, 0, g};
    static uint64_t s[2000];
    double times[2];
    for (int run = 0; run < 2; run++) {
        double t0 = bench_now();
        if (qarm_drun(&c, shots, s) < 0) return 2;
        times[run] = bench_now() - t0;
    }

    int ok = 0;
    for (int i = 0; i < shots; i++) ok += (s[i] >> 2 & 7) == 0;
    printf("result dynamic %d of %d\ntime %.6f %.6f\n", ok, shots, times[0], times[1]);
    free(g);
    return 0;
}
