/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * VQE: the transverse-field Ising chain H = -sum Z_i Z_i+1 - sum X_i on n qubits, a hardware-efficient ansatz (4
 * layers of RY on every qubit and a CZ ladder, then RY again: 5n parameters); the energy and its full gradient
 * once (QGRAD). Prints the energy and the gradient's sum and largest entry. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include "qarm.h"
#include "bench.h"

#define L 4

int main(int argc, char **argv)
{
    int n = argc > 1 ? atoi(argv[1]) : 8, T = 0, k = 0, np = n * (L + 1);
    static qarm_pauli terms[128];
    static qarm_op ops[1024];
    for (int i = 0; i + 1 < n; i++) terms[T++] = (qarm_pauli){0, 3ULL << i, -1.0};
    for (int i = 0; i < n; i++) terms[T++] = (qarm_pauli){1ULL << i, 0, -1.0};
    for (int l = 0; l <= L; l++) {
        for (int q = 0; q < n; q++) ops[k++] = (qarm_op){QARM_RY, (uint8_t)q, 0, (uint8_t)(l * n + q), 0, 1.0, 0, 0};
        if (l < L)
            for (int q = 0; q + 1 < n; q++) ops[k++] = (qarm_op){QARM_CZ, (uint8_t)q, (uint8_t)(q + 1), 0, 0, 0, 0, 0};
    }
    qarm_hamiltonian h = {(uint32_t)n, (uint32_t)T, 0, terms};
    qarm_ansatz a = {(uint32_t)n, (uint32_t)np, (uint32_t)k, 0, 0, ops};
    static double th[256], g[256];
    for (int i = 0; i < np; i++) th[i] = 0.1 + 0.37 * sin(1.3 * i);
    double times[2], e = 0;
    for (int run = 0; run < 2; run++) {
        double t0 = bench_now();
        qarm_vqe v;
        if (qarm_vqe_load(&h, &a, &v) < 0) return 2;
        e = qarm_grad(&v, th, g);
        qarm_vqe_free(&v);
        times[run] = bench_now() - t0;
    }
    double sum = 0, big = 0;
    for (int i = 0; i < np; i++) { sum += g[i]; big = fabs(g[i]) > fabs(big) ? g[i] : big; }
    printf("result vqe %.10f %.10f %.10f\ntime %.6f %.6f\n", e, sum, big, times[0], times[1]);
    return 0;
}
