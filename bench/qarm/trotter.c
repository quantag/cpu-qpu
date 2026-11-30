/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * Time evolution of the Ising chain H = sum Z_i Z_i+1 + 0.7 sum X_i on n qubits from |0..0>, t = 1, by the
 * second-order product formula with 50 steps (QEVOLVE, a fixed step count); <Z_0(t)>. */
#include <stdio.h>
#include <stdlib.h>
#include "qarm.h"
#include "bench.h"

int main(int argc, char **argv)
{
    int n = argc > 1 ? atoi(argv[1]) : 8, T = 0;
    static qarm_pauli terms[128], z0[1] = {{0, 1, 1.0}};
    for (int i = 0; i + 1 < n; i++) terms[T++] = (qarm_pauli){0, 3ULL << i, 1.0};
    for (int i = 0; i < n; i++) terms[T++] = (qarm_pauli){1ULL << i, 0, 0.7};
    qarm_hamiltonian h = {(uint32_t)n, (uint32_t)T, 0, terms}, o = {(uint32_t)n, 1, 0, z0};
    double at[1] = {1.0}, out[1];
    qarm_evolution e = {&h, &o, at, 1, QARM_EV_PRODUCT, 2, 0, 0, 0, 50, 0};
    qarm_evolve_info info;
    double times[2];
    for (int run = 0; run < 2; run++) {
        double t0 = bench_now();
        if (qarm_evolve(&e, out, &info) < 0) return 2;
        times[run] = bench_now() - t0;
    }

    printf("result trotter %.10f\ntime %.6f %.6f\n", out[0], times[0], times[1]);
    return 0;
}
