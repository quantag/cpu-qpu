/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: two-qubit blocks resynthesized with the fewest CZ.
 *
 * A block is a run of gates on one pair of qubits that nothing else touches in between: its two-qubit gates (CX, CZ)
 * and the one-qubit gates that follow them. Its 4x4 unitary U needs 0, 1, 2 or 3 CZ, and the invariants of Shende,
 * Bullock and Markov (Phys. Rev. A 70, 012310, 2004) say which: with U in SU(4) and g = U (Y x Y) U^T (Y x Y),
 *   0 when g = +-I;   1 when tr g = 0 and g^2 = -I;   2 when tr g is real;   3 otherwise.
 * When that is fewer than the block has, the template "one-qubit rotations (rz ry rz on each qubit), CZ, rotations,
 * ..., CZ, rotations" with that many CZ is fitted to U (Levenberg-Marquardt, exact derivatives, a few starts), and
 * the block is replaced only when the fit matches U to 1e-9 (Frobenius norm, up to global phase). Otherwise the block
 * stays as it was. No complex.h: MSVC's C has none. */
#include "qarm_internal.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

typedef struct { double re, im; } cplx;
typedef struct { cplx m[16]; } m4;                       /* row major; index = bit of the first qubit + 2 x second */

static cplx cmul(cplx a, cplx b) { return (cplx){a.re * b.re - a.im * b.im, a.re * b.im + a.im * b.re}; }
static cplx cadd(cplx a, cplx b) { return (cplx){a.re + b.re, a.im + b.im}; }
static cplx csub(cplx a, cplx b) { return (cplx){a.re - b.re, a.im - b.im}; }
static cplx cconj(cplx a) { return (cplx){a.re, -a.im}; }

static m4 mul(const m4 *a, const m4 *b)
{
    m4 r;
    for (int i = 0; i < 4; i++)
        for (int j = 0; j < 4; j++) {
            cplx s = {0, 0};
            for (int k = 0; k < 4; k++) s = cadd(s, cmul(a->m[i * 4 + k], b->m[k * 4 + j]));
            r.m[i * 4 + j] = s;
        }
    return r;
}

static m4 eye(void)
{
    m4 r;
    memset(&r, 0, sizeof r);
    for (int i = 0; i < 4; i++) r.m[i * 5].re = 1;
    return r;
}

/* the 2x2 matrix of a one-qubit gate, [[a, b], [c, d]] */
static void one(int kind, double t, cplx u[4])
{
    const double h = 0.70710678118654752440;
    double c = cos(t / 2), s = sin(t / 2);
    switch (kind) {
    case G_X: u[0] = (cplx){0, 0}; u[1] = (cplx){1, 0}; u[2] = (cplx){1, 0}; u[3] = (cplx){0, 0}; break;
    case G_H: u[0] = (cplx){h, 0}; u[1] = (cplx){h, 0}; u[2] = (cplx){h, 0}; u[3] = (cplx){-h, 0}; break;
    case G_S: u[0] = (cplx){1, 0}; u[1] = (cplx){0, 0}; u[2] = (cplx){0, 0}; u[3] = (cplx){0, 1}; break;
    case G_SDG: u[0] = (cplx){1, 0}; u[1] = (cplx){0, 0}; u[2] = (cplx){0, 0}; u[3] = (cplx){0, -1}; break;
    case G_SX: u[0] = (cplx){.5, .5}; u[1] = (cplx){.5, -.5}; u[2] = (cplx){.5, -.5}; u[3] = (cplx){.5, .5}; break;
    case G_RY: u[0] = (cplx){c, 0}; u[1] = (cplx){-s, 0}; u[2] = (cplx){s, 0}; u[3] = (cplx){c, 0}; break;
    default: u[0] = (cplx){c, -s}; u[1] = (cplx){0, 0}; u[2] = (cplx){0, 0}; u[3] = (cplx){c, s}; break;   /* G_RZ */
    }
}

/* a one-qubit gate u on qubit w (0 or 1) of the pair, as 4x4 */
static m4 lift(const cplx u[4], int w)
{
    m4 r;
    memset(&r, 0, sizeof r);
    for (int i = 0; i < 4; i++)
        for (int j = 0; j < 4; j++) {
            int bi = w ? i >> 1 : i & 1, bj = w ? j >> 1 : j & 1, oi = w ? i & 1 : i >> 1, oj = w ? j & 1 : j >> 1;
            if (oi == oj) r.m[i * 4 + j] = u[bi * 2 + bj];
        }
    return r;
}

static m4 two(int kind, int control_first)
{
    m4 r = eye();
    if (kind == G_CZ) { r.m[15].re = -1; return r; }
    /* CX: flips the target when the control is 1 */
    memset(&r, 0, sizeof r);
    for (int i = 0; i < 4; i++) {
        int c = control_first ? i & 1 : i >> 1, j = c ? i ^ (control_first ? 2 : 1) : i;
        r.m[j * 4 + i].re = 1;
    }
    return r;
}

/* det of a 4x4 by elimination with pivoting */
static cplx det4(m4 a)
{
    cplx d = {1, 0};
    for (int c = 0; c < 4; c++) {
        int p = c;
        for (int r = c + 1; r < 4; r++)
            if (hypot(a.m[r * 4 + c].re, a.m[r * 4 + c].im) > hypot(a.m[p * 4 + c].re, a.m[p * 4 + c].im)) p = r;
        if (p != c) { for (int k = 0; k < 4; k++) { cplx t = a.m[c * 4 + k]; a.m[c * 4 + k] = a.m[p * 4 + k]; a.m[p * 4 + k] = t; } d.re = -d.re; d.im = -d.im; }
        cplx piv = a.m[c * 4 + c];
        double n = piv.re * piv.re + piv.im * piv.im;
        if (n == 0) return (cplx){0, 0};
        d = cmul(d, piv);
        cplx inv = {piv.re / n, -piv.im / n};
        for (int r = c + 1; r < 4; r++) {
            cplx f = cmul(a.m[r * 4 + c], inv);
            for (int k = c; k < 4; k++) a.m[r * 4 + k] = csub(a.m[r * 4 + k], cmul(f, a.m[c * 4 + k]));
        }
    }
    return d;
}

/* the fewest CZ that make U (Shende, Bullock, Markov) */
static int min_cz(const m4 *u)
{
    cplx d = det4(*u);
    double r = pow(hypot(d.re, d.im), -0.25), ph = -atan2(d.im, d.re) / 4;
    cplx f = {r * cos(ph), r * sin(ph)};
    m4 v, vt, yy, g;
    for (int i = 0; i < 16; i++) v.m[i] = cmul(u->m[i], f);
    for (int i = 0; i < 4; i++) for (int j = 0; j < 4; j++) vt.m[i * 4 + j] = v.m[j * 4 + i];
    memset(&yy, 0, sizeof yy);                              /* Y x Y */
    yy.m[0 * 4 + 3].re = -1; yy.m[1 * 4 + 2].re = 1; yy.m[2 * 4 + 1].re = 1; yy.m[3 * 4 + 0].re = -1;
    g = mul(&v, &yy);
    g = mul(&g, &vt);
    g = mul(&g, &yy);
    const double tol = 1e-8;
    cplx tr = {0, 0};
    for (int i = 0; i < 4; i++) tr = cadd(tr, g.m[i * 5]);
    for (int sgn = -1; sgn <= 1; sgn += 2) {
        double e = 0;
        for (int i = 0; i < 16; i++) e += hypot(g.m[i].re - (i % 5 == 0 ? sgn : 0), g.m[i].im);
        if (e < tol) return 0;
    }
    m4 g2 = mul(&g, &g);
    double e = 0;
    for (int i = 0; i < 16; i++) e += hypot(g2.m[i].re + (i % 5 == 0 ? 1 : 0), g2.m[i].im);
    if (e < tol && hypot(tr.re, tr.im) < tol) return 1;
    if (fabs(tr.im) < tol) return 2;
    return 3;
}

/* ---- the template: layer 0, CZ, layer 1, ..., CZ, layer m; a layer is rz ry rz on each qubit ---- */
#define MAXP 24                                            /* (3 + 1) layers x 2 qubits x 3 angles */
#define MAXG (MAXP + 3)

typedef struct { int m, np, ng, axis[MAXG], wire[MAXG], par[MAXG]; } tmpl;   /* axis: 0 rz, 1 ry, 2 CZ */

static void make_tmpl(tmpl *t, int m)
{
    t->m = m; t->np = 0; t->ng = 0;
    for (int l = 0; l <= m; l++) {
        for (int w = 0; w < 2; w++)
            for (int k = 0; k < 3; k++) { t->axis[t->ng] = k == 1; t->wire[t->ng] = w; t->par[t->ng++] = t->np++; }
        if (l < m) { t->axis[t->ng] = 2; t->par[t->ng++] = -1; }
    }
}

static m4 gate4(const tmpl *t, int i, const double *th)
{
    if (t->axis[i] == 2) return two(G_CZ, 1);
    cplx u[4];
    one(t->axis[i] ? G_RY : G_RZ, th[t->par[i]], u);
    return lift(u, t->wire[i]);
}

/* T(th); and with jac != NULL, dT/dth_p for every parameter */
static m4 eval(const tmpl *t, const double *th, m4 *jac)
{
    m4 g[MAXG], pre[MAXG + 1], suf[MAXG + 1];
    for (int i = 0; i < t->ng; i++) g[i] = gate4(t, i, th);
    pre[0] = eye();                                        /* pre[i] = g[i-1] ... g[0] */
    for (int i = 0; i < t->ng; i++) pre[i + 1] = mul(&g[i], &pre[i]);
    if (!jac) return pre[t->ng];
    suf[t->ng] = eye();                                    /* suf[i] = g[ng-1] ... g[i] */
    for (int i = t->ng - 1; i >= 0; i--) suf[i] = mul(&suf[i + 1], &g[i]);
    for (int i = 0; i < t->ng; i++) {
        if (t->axis[i] == 2) continue;
        /* d/dth exp(-i th P / 2) = (-i/2) P exp(...) */
        cplx p[4];
        if (t->axis[i]) { p[0] = (cplx){0, 0}; p[1] = (cplx){0, -1}; p[2] = (cplx){0, 1}; p[3] = (cplx){0, 0}; }
        else { p[0] = (cplx){1, 0}; p[1] = (cplx){0, 0}; p[2] = (cplx){0, 0}; p[3] = (cplx){-1, 0}; }
        for (int k = 0; k < 4; k++) p[k] = cmul(p[k], (cplx){0, -0.5});
        m4 dp = lift(p, t->wire[i]), d = mul(&dp, &g[i]);
        d = mul(&suf[i + 1], &d);
        jac[t->par[i]] = mul(&d, &pre[i]);
    }
    return pre[t->ng];
}

/* || T - e^{i phi} U ||^2 at the best phi: 8 - 2 |tr(U^dagger T)|; and that phase */
static double cost(const m4 *tm, const m4 *u, cplx *phase)
{
    cplx s = {0, 0};
    for (int i = 0; i < 16; i++) s = cadd(s, cmul(cconj(u->m[i]), tm->m[i]));
    double a = hypot(s.re, s.im);
    if (phase) *phase = a > 0 ? (cplx){s.re / a, s.im / a} : (cplx){1, 0};
    double c = 8 - 2 * a;
    return c < 0 ? 0 : c;
}

/* solve the n x n system a x = b (Gaussian elimination, partial pivoting); 0 when singular */
static int solve(double *a, double *b, int n)
{
    for (int c = 0; c < n; c++) {
        int p = c;
        for (int r = c + 1; r < n; r++) if (fabs(a[r * n + c]) > fabs(a[p * n + c])) p = r;
        if (fabs(a[p * n + c]) < 1e-300) return 0;
        if (p != c) { for (int k = 0; k < n; k++) { double t = a[c * n + k]; a[c * n + k] = a[p * n + k]; a[p * n + k] = t; } double t = b[c]; b[c] = b[p]; b[p] = t; }
        for (int r = c + 1; r < n; r++) {
            double f = a[r * n + c] / a[c * n + c];
            for (int k = c; k < n; k++) a[r * n + k] -= f * a[c * n + k];
            b[r] -= f * b[c];
        }
    }
    for (int c = n - 1; c >= 0; c--) {
        for (int k = c + 1; k < n; k++) b[c] -= a[c * n + k] * b[k];
        b[c] /= a[c * n + c];
    }
    return 1;
}

#define ACCEPT 1e-18                                       /* cost = || T - e^{i phi} U ||^2: 1e-9 in the norm */

/* fit the template with m CZ to U; 1 with th set when it matches */
static int fit(int m, const m4 *u, double *th)
{
    tmpl t;
    make_tmpl(&t, m);
    unsigned seed = 2654435761u * (unsigned)(m + 1);
    for (int start = 0; start < 12; start++) {
        for (int p = 0; p < t.np; p++) { seed = seed * 1103515245u + 12345u; th[p] = ((seed >> 8) % 100000) / 100000.0 * 2 * M_PI; }
        double lambda = 1e-3;
        m4 jac[MAXP];
        cplx ph;
        m4 tm = eval(&t, th, jac);
        double c = cost(&tm, u, &ph);
        for (int it = 0; it < 400 && c > ACCEPT; it++) {
            /* residual r = T - ph U (32 reals), J = dT (the phase held) */
            double r[32], J[32][MAXP], A[MAXP * MAXP], g[MAXP], step[MAXP], trial[MAXP];
            for (int i = 0; i < 16; i++) {
                cplx v = csub(tm.m[i], cmul(ph, u->m[i]));
                r[2 * i] = v.re; r[2 * i + 1] = v.im;
                for (int p = 0; p < t.np; p++) { J[2 * i][p] = jac[p].m[i].re; J[2 * i + 1][p] = jac[p].m[i].im; }
            }
            for (int p = 0; p < t.np; p++) {
                g[p] = 0;
                for (int k = 0; k < 32; k++) g[p] += J[k][p] * r[k];
                for (int q = 0; q < t.np; q++) {
                    double s = 0;
                    for (int k = 0; k < 32; k++) s += J[k][p] * J[k][q];
                    A[p * t.np + q] = s;
                }
            }
            int moved = 0;
            for (int tries = 0; tries < 10 && !moved; tries++) {
                double B[MAXP * MAXP];
                memcpy(B, A, sizeof(double) * (size_t)(t.np * t.np));
                for (int p = 0; p < t.np; p++) { B[p * t.np + p] += lambda * (1 + A[p * t.np + p]); step[p] = -g[p]; }
                if (!solve(B, step, t.np)) { lambda *= 10; continue; }
                for (int p = 0; p < t.np; p++) trial[p] = th[p] + step[p];
                m4 jt[MAXP];
                cplx pt;
                m4 tt = eval(&t, trial, jt);
                double ct = cost(&tt, u, &pt);
                if (ct < c) {
                    memcpy(th, trial, sizeof(double) * (size_t)t.np);
                    memcpy(jac, jt, sizeof jt);
                    tm = tt; c = ct; ph = pt;
                    lambda = lambda / 3 > 1e-15 ? lambda / 3 : 1e-15;
                    moved = 1;
                } else lambda *= 4;
            }
            if (!moved) break;
        }
        if (c <= ACCEPT) return 1;
    }
    return 0;
}

/* ---- blocks ---- */
static int is2(const qgate *g) { return (g->kind == G_CX || g->kind == G_CZ) && g->q0 != g->q1; }
static int unitary1(const qgate *g)
{
    return g->kind == G_X || g->kind == G_H || g->kind == G_S || g->kind == G_SDG || g->kind == G_SX || g->kind == G_RY ||
           g->kind == G_RZ;
}

int qc_resynth(qcirc *r)
{
    int n = r->n, nb = 0, saved = 0;
    int *block = malloc(sizeof(int) * (size_t)(n + 1)), *open = malloc(sizeof(int) * (size_t)(r->qubits + 1));
    int *ba = malloc(sizeof(int) * (size_t)(n + 1)), *bb = malloc(sizeof(int) * (size_t)(n + 1));
    for (int q = 0; q < r->qubits; q++) open[q] = -1;
    for (int i = 0; i < n; i++) {                         /* every gate's block, or -1 */
        const qgate *g = &r->g[i];
        block[i] = -1;
        if (g->kind == G_PARITY) continue;
        int q0 = g->q0, q1 = is2(g) ? g->q1 : -1;
        if (!g->cond && is2(g)) {
            int b0 = open[q0];
            if (b0 >= 0 && b0 == open[q1]) { block[i] = b0; continue; }
            if (open[q0] >= 0) { int o = ba[open[q0]] == q0 ? bb[open[q0]] : ba[open[q0]]; open[o] = -1; }
            if (open[q1] >= 0) { int o = ba[open[q1]] == q1 ? bb[open[q1]] : ba[open[q1]]; open[o] = -1; }
            ba[nb] = q0; bb[nb] = q1;
            open[q0] = open[q1] = nb;
            block[i] = nb++;
            continue;
        }
        if (!g->cond && unitary1(g) && open[q0] >= 0) { block[i] = open[q0]; continue; }
        /* a measurement, reset or conditioned gate ends the blocks on its qubits */
        for (int k = 0; k < 2; k++) {
            int q = k ? q1 : q0;
            if (q < 0 || open[q] < 0) continue;
            int o = ba[open[q]] == q ? bb[open[q]] : ba[open[q]];
            open[o] = -1;
            open[q] = -1;
        }
    }
    /* each block's unitary, its CZ, and its replacement */
    int *last = malloc(sizeof(int) * (size_t)(nb + 1)), *keep = malloc(sizeof(int) * (size_t)(nb + 1));
    double (*th)[MAXP] = malloc(sizeof *th * (size_t)(nb + 1));
    int *mcz = malloc(sizeof(int) * (size_t)(nb + 1));
    for (int b = 0; b < nb; b++) {
        m4 u = eye();
        int k = 0;
        for (int i = 0; i < n; i++) {
            if (block[i] != b) continue;
            const qgate *g = &r->g[i];
            m4 gm;
            if (is2(g)) { gm = two(g->kind, g->q0 == ba[b]); k++; }
            else { cplx v[4]; one(g->kind, g->a, v); gm = lift(v, g->q0 == bb[b]); }
            u = mul(&gm, &u);
            last[b] = i;
        }
        keep[b] = 1;
        if (k < 2) continue;
        int m = min_cz(&u);
        for (; m < k; m++)
            if (fit(m, &u, th[b])) { keep[b] = 0; mcz[b] = m; saved += k - m; break; }
    }
    qgate *out = malloc(sizeof(qgate) * (size_t)(n + 32 * (nb + 1)));
    int no = 0;
    for (int i = 0; i < n; i++) {
        int b = block[i];
        if (b < 0 || keep[b]) { out[no++] = r->g[i]; continue; }
        if (i != last[b]) continue;
        tmpl t;
        make_tmpl(&t, mcz[b]);
        for (int j = 0; j < t.ng; j++) {
            qgate g;
            memset(&g, 0, sizeof g);
            if (t.axis[j] == 2) { g.kind = G_CZ; g.q0 = ba[b]; g.q1 = bb[b]; out[no++] = g; continue; }
            double a = fmod(th[b][t.par[j]], 4 * M_PI);       /* period 4 pi; 2 pi is -1, a global phase here */
            if (a < 0) a += 4 * M_PI;
            if (fabs(a) < 1e-12 || fabs(a - 2 * M_PI) < 1e-12 || fabs(a - 4 * M_PI) < 1e-12) continue;
            g.kind = t.axis[j] ? G_RY : G_RZ;
            g.q0 = t.wire[j] ? bb[b] : ba[b];
            g.a = a;
            out[no++] = g;
        }
    }
    free(r->g);
    r->g = out;
    r->n = no;
    r->cap = n + 32 * (nb + 1);
    free(block); free(open); free(ba); free(bb); free(last); free(keep); free(th); free(mcz);
    return saved;
}
