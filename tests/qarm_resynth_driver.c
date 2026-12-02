/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * qc_resynth (runtime/libqarm/qarm_resynth.c) on 400 random circuits on 4 qubits, a third of them on one pair:
 * the result must act as the circuit does on random states (up to global phase), the count of two-qubit gates it
 * reports saved must be right, and a circuit on one pair must end with 3 CZ at most. Built and run by
 * tests/test_libqarm.py. */
#include "qarm_internal.h"
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <string.h>
/* simulate a circuit on nq qubits (state vector) */
typedef struct { double re, im; } c_;
static void apply(const qcirc *c, c_ *v, int nq)
{
    long N = 1L << nq;
    for (int i = 0; i < c->n; i++) {
        const qgate *g = &c->g[i];
        if (g->kind == G_CX || g->kind == G_CZ) {
            for (long b = 0; b < N; b++) {
                if (!(b >> g->q0 & 1)) continue;
                if (g->kind == G_CZ) { if (b >> g->q1 & 1) { v[b].re = -v[b].re; v[b].im = -v[b].im; } }
                else if (!(b >> g->q1 & 1)) { long o = b | (1L << g->q1); c_ t = v[b]; v[b] = v[o]; v[o] = t; }
            }
            continue;
        }
        double h = 0.70710678118654752440, cc = cos(g->a / 2), s = sin(g->a / 2);
        c_ u[4];
        switch (g->kind) {
        case G_X: u[0] = (c_){0,0}; u[1] = (c_){1,0}; u[2] = (c_){1,0}; u[3] = (c_){0,0}; break;
        case G_H: u[0] = (c_){h,0}; u[1] = (c_){h,0}; u[2] = (c_){h,0}; u[3] = (c_){-h,0}; break;
        case G_S: u[0] = (c_){1,0}; u[1] = (c_){0,0}; u[2] = (c_){0,0}; u[3] = (c_){0,1}; break;
        case G_RY: u[0] = (c_){cc,0}; u[1] = (c_){-s,0}; u[2] = (c_){s,0}; u[3] = (c_){cc,0}; break;
        default: u[0] = (c_){cc,-s}; u[1] = (c_){0,0}; u[2] = (c_){0,0}; u[3] = (c_){cc,s}; break;
        }
        for (long b = 0; b < N; b++) {
            if (b >> g->q0 & 1) continue;
            long o = b | (1L << g->q0);
            c_ x = v[b], y = v[o];
            v[b] = (c_){u[0].re*x.re - u[0].im*x.im + u[1].re*y.re - u[1].im*y.im, u[0].re*x.im + u[0].im*x.re + u[1].re*y.im + u[1].im*y.re};
            v[o] = (c_){u[2].re*x.re - u[2].im*x.im + u[3].re*y.re - u[3].im*y.im, u[2].re*x.im + u[2].im*x.re + u[3].re*y.im + u[3].im*y.re};
        }
    }
}
static unsigned seed = 7;
static unsigned rnd(unsigned n) { seed = seed * 1103515245u + 12345u; return (seed >> 16) % n; }
int main(void)
{
    int nq = 4, bad = 0, total_before = 0, total_after = 0, hist[4] = {0};
    for (int trial = 0; trial < 400; trial++) {
        qcirc c = {0};
        c.qubits = nq;
        int ng = 3 + (int)rnd(40), two = 0;
        for (int i = 0; i < ng; i++) {
            int k = (int)rnd(10), a = (int)rnd(nq), b = (int)rnd(nq - 1);
            if (b >= a) b++;
            if (trial % 3 == 0) { a = (int)rnd(2); b = 1 - a; }     /* one pair: long blocks */
            if (k < 3) { qc_add(&c, k == 0 ? G_CX : G_CZ, a, b, 0); two++; }
            else qc_add(&c, (int[]){G_H, G_S, G_RY, G_RZ, G_X, G_RY, G_RZ}[k - 3], a, 0, rnd(628) / 100.0);
        }
        qcirc d = {0};
        d.qubits = nq;
        for (int i = 0; i < c.n; i++) qc_add(&d, c.g[i].kind, c.g[i].q0, c.g[i].q1, c.g[i].a);
        int saved = qc_resynth(&d), after = 0;
        for (int i = 0; i < d.n; i++) after += d.g[i].kind == G_CX || d.g[i].kind == G_CZ;
        total_before += two; total_after += after;
        if (two - after != saved) bad++;
        /* compare on 4 random input states: |<a|b>| = 1 up to one global phase */
        for (int s = 0; s < 3; s++) {
            c_ v1[16], v2[16];
            for (int i = 0; i < 16; i++) { v1[i] = (c_){rnd(1000) / 1000.0 - .5, rnd(1000) / 1000.0 - .5}; v2[i] = v1[i]; }
            double nn = 0;
            for (int i = 0; i < 16; i++) nn += v1[i].re * v1[i].re + v1[i].im * v1[i].im;
            apply(&c, v1, nq); apply(&d, v2, nq);
            double re = 0, im = 0;
            for (int i = 0; i < 16; i++) { re += v1[i].re * v2[i].re + v1[i].im * v2[i].im; im += v1[i].re * v2[i].im - v1[i].im * v2[i].re; }
            if (fabs(hypot(re, im) / nn - 1) > 1e-9) { bad++; printf("trial %d mismatch %g\n", trial, hypot(re, im) / nn); }
        }
        if (trial % 3 == 0 && after < 4) hist[after]++;
        qc_free(&c); qc_free(&d);
    }
    int pairs = 0;
    for (int t = 0; t < 400; t += 3) pairs++;
    if (hist[0] + hist[1] + hist[2] + hist[3] != pairs) bad++;
    printf("%d %d %d %d %d %d %d %d\n", bad, total_before, total_after, hist[0], hist[1], hist[2], hist[3], pairs);
    return bad != 0;
}
