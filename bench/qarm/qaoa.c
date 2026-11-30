/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * QAOA for MaxCut on a ring of n with chords (i, i + n/2), 3 layers: 20 energies at 20 angle settings, as an
 * optimizer would ask for them (QVLOAD, then QEXPECT 20 times). Prints the energies' sum and the first. */
#include <stdio.h>
#include <stdlib.h>
#include "qarm.h"
#include "bench.h"

#define P 3
#define EVALS 20

int main(int argc, char **argv)
{
    int n = argc > 1 ? atoi(argv[1]) : 8, E = 0, k = 0;
    static qarm_pauli terms[128];
    static qarm_op ops[1024];
    for (int i = 0; i < n; i++) terms[E++] = (qarm_pauli){0, 1ULL << i | 1ULL << (i + 1) % n, 0.5};
    for (int i = 0; i < n / 2; i++) terms[E++] = (qarm_pauli){0, 1ULL << i | 1ULL << (i + n / 2), 0.5};
    for (int q = 0; q < n; q++) ops[k++] = (qarm_op){QARM_H, (uint8_t)q, 0, 0, 0, 0, 0, 0};
    for (int l = 0; l < P; l++) {
        for (int e = 0; e < E; e++) ops[k++] = (qarm_op){QARM_PAULI_ROT, 0, 0, (uint8_t)(2 * l), 0, 0.5, 0, terms[e].z};
        for (int q = 0; q < n; q++) ops[k++] = (qarm_op){QARM_PAULI_ROT, 0, 0, (uint8_t)(2 * l + 1), 0, 1.0, 1ULL << q, 0};
    }
    qarm_hamiltonian h = {(uint32_t)n, (uint32_t)E, -0.5 * E, terms};
    qarm_ansatz a = {(uint32_t)n, 2 * P, (uint32_t)k, 0, 0, ops};
    double sum = 0, first = 0;
    double times[2];
    for (int run = 0; run < 2; run++) {
        double t0 = bench_now();
        sum = 0; first = 0;
        qarm_vqe v;
        if (qarm_vqe_load(&h, &a, &v) < 0) return 2;
        for (int i = 0; i < EVALS; i++) {
            double th[2 * P];
            for (int l = 0; l < P; l++) {
                th[2 * l] = 0.1 * (l + 1) + 0.01 * i;
                th[2 * l + 1] = 0.4 - 0.1 * l - 0.005 * i;
            }
            double e = qarm_expect(&v, th, 0);
            sum += e;
            if (!i) first = e;
        }
        qarm_vqe_free(&v);
        times[run] = bench_now() - t0;
    }
    printf("result qaoa %.10f %.10f\ntime %.6f %.6f\n", sum, first, times[0], times[1]);
    return 0;
}
