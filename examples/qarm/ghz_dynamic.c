/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * PARITY (ISA 1.4) in a dynamic circuit: a GHZ state on n qubits in constant depth.
 *
 * A GHZ state built with a CX chain needs n - 1 layers. With mid-circuit measurement it needs a fixed number:
 *   1. H on the n data qubits.
 *   2. Ancilla i, between data qubits i and i + 1, takes the parity of the two (two CX) and is measured: m_i.
 *      All the ancillas work at once.
 *   3. The data qubits then hold x or not-x, where x_j = x_0 XOR m_0 XOR ... XOR m_(j-1). Flipping data qubit j
 *      when that prefix parity is 1 leaves (|0...0> + |1...1>) / sqrt 2.
 *
 * Step 3 needs the parity of j measured bits, inside the shot. With PARITY each correction is two gates: the
 * parity into a classical bit, then an X conditioned on that bit. With 1.3's conditions alone (a slice of up to 8
 * bits equal to a value), qubit j needs one conditioned X for each odd value of j bits, 2^(j-1) of them: 2^(n-1) - 1
 * in all, and a GHZ state on more than 9 qubits cannot be corrected that way.
 *
 * The program runs both forms and the uncorrected circuit, and reads the data qubits: every shot should be 0...0
 * or 1...1, about half each. Under a runtime without QARM_F_PARITY it runs the slice form only.
 *   aarch64-linux-gnu-gcc -O1 -iquote include examples/qarm/ghz_dynamic.c -o ghz_dynamic -lm
 *   python3 qarm_exec.py ghz_dynamic [n] */
#include <stdio.h>
#include <stdlib.h>
#include "qarm.h"

#define SHOTS 2000
#define MAXN 6                                    /* 2n - 1 qubits: 11; a plain CPU simulates up to 12 */

static uint64_t out[SHOTS];
static qarm_gate g[512];

enum { PARITY_FORM, SLICE_FORM, UNCORRECTED };

static int odd(unsigned v) { int p = 0; for (; v; v &= v - 1) p ^= 1; return p; }

/* the circuit for n data qubits; returns the shots that read all 0 or all 1 (zeros: those all 0), or -1 */
static int ghz(int n, int form, int *gates, int *corrections, int *zeros)
{
    int k = 0, anc = n, m0 = 0, p0 = n - 1, d0 = 2 * n - 2;    /* qubits; clbits: m, parities, data */
    for (int j = 0; j < n; j++) g[k++] = (qarm_gate){QARM_G_H, (uint8_t)j, 0, 0, 0, 0};
    for (int i = 0; i + 1 < n; i++) {
        g[k++] = (qarm_gate){QARM_G_CX, (uint8_t)i, (uint8_t)(anc + i), 0, 0, 0};
        g[k++] = (qarm_gate){QARM_G_CX, (uint8_t)(i + 1), (uint8_t)(anc + i), 0, 0, 0};
        g[k++] = (qarm_gate){QARM_G_MEASURE, (uint8_t)(anc + i), (uint8_t)(m0 + i), 0, 0, 0};
    }
    int first = k;
    for (int j = 1; j < n; j++) {
        if (form == PARITY_FORM) {
            qarm_gate p = QARM_PARITY(p0 + j - 1, m0, (1u << j) - 1, 0);   /* m_0 ^ ... ^ m_(j-1) */
            g[k++] = p;
            g[k++] = (qarm_gate){QARM_G_X, (uint8_t)j, 0, 0, QARM_IF_BIT(p0 + j - 1, 1), 0};
        } else if (form == SLICE_FORM) {
            for (unsigned v = 0; v < 1u << j; v++)                       /* every value of odd parity */
                if (odd(v)) g[k++] = (qarm_gate){QARM_G_X, (uint8_t)j, 0, 0, QARM_IF(m0, j, v), 0};
        }
    }
    *corrections = k - first;
    for (int j = 0; j < n; j++) g[k++] = (qarm_gate){QARM_G_MEASURE, (uint8_t)j, (uint8_t)(d0 + j), 0, 0, 0};
    *gates = k;
    qarm_dcircuit c = {(uint32_t)(2 * n - 1), (uint32_t)k, (uint32_t)(3 * n - 2), 0, g};
    if (qarm_drun(&c, SHOTS, out) < 0) return -1;
    int ok = 0;
    *zeros = 0;
    uint64_t all = (1ULL << n) - 1;
    for (int i = 0; i < SHOTS; i++) {
        uint64_t d = out[i] >> d0 & all;
        ok += d == 0 || d == all;
        *zeros += d == 0;
    }
    return ok;
}

int main(int argc, char **argv)
{
    int n = argc > 1 ? atoi(argv[1]) : 5;
    if (n < 2 || n > MAXN) { fprintf(stderr, "n: 2 to %d\n", MAXN); return 2; }
    int f = qarm_features(), parity = f == 0 || (f & QARM_F_PARITY);   /* a plain CPU simulates PARITY itself */
    int gates, corr, zeros, ok;
    printf("GHZ on %d qubits in constant depth: %d ancillas measured in the middle, corrections fed forward\n", n,
           n - 1);
    if (parity) {
        ok = ghz(n, PARITY_FORM, &gates, &corr, &zeros);
        if (ok < 0) return 1;
        printf("with PARITY: %d of %d shots all equal (%d all 0); %d correction gates, %d in all\n", ok, SHOTS, zeros,
               corr, gates);
    } else {
        printf("with PARITY: not run (the runtime does not claim QARM_F_PARITY)\n");
    }
    ok = ghz(n, SLICE_FORM, &gates, &corr, &zeros);
    if (ok < 0) return 1;
    printf("with slice conditions: %d of %d shots all equal (%d all 0); %d correction gates, %d in all\n", ok, SHOTS,
           zeros, corr, gates);
    ok = ghz(n, UNCORRECTED, &gates, &corr, &zeros);
    if (ok < 0) return 1;
    printf("uncorrected: %d of %d shots all equal (expected about %.0f)\n", ok, SHOTS, (double)SHOTS / (1 << (n - 1)));
    return 0;
}
