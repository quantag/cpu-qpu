/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * The exact state vector of Q-ARM's VQE tables (include/qarm.h): the classical path of qarm.h and libqarm's exact
 * backend. Six arrays of 2^n doubles, given by the caller:
 *   qarm_sv_prepare(&s, a, theta)            |psi(theta)> from the ansatz
 *   qarm_sv_energy(&s, h)                    <psi|H|psi>
 *   qarm_sv_grad(&s, h, a, theta, grad)      the energy and its gradient, by adjoint differentiation: one forward and
 *                                            one backward pass, whatever the number of parameters
 *   qarm_sv_evolve(&s, e, &plan, out, &se)   QEVOLVE: <O(t)> for k times, by the plan of qarm_ev_plan (exact, a
 *                                            product formula of order 1, 2, 4 or 6, or qDRIFT) with its error bound
 * Every kernel works in place, one pass over the vector: a Pauli rotation pairs |b> with |b ^ x>; an energy term is
 * a sum over those pairs; the terms of H that share an X mask share one pass (H psi and <psi|H|psi> together).
 * Built with OpenMP (-fopenmp; libqarm does it when the compiler has it), the passes over 2^n amplitudes run on all
 * cores from QARM_SV_PAR_MIN amplitudes on; without it the pragmas are ignored and the code is the same, serial.
 * OMP_NUM_THREADS sets the threads. Included by qarm.h; the tables are qarm_isa.h's.
 * Link with -lm. */
#ifndef QARM_SV_H
#define QARM_SV_H
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "qarm_isa.h"

#ifndef QARM_SV_PAR_MIN
#define QARM_SV_PAR_MIN 32768                    /* smaller vectors stay on one thread: the overhead would dominate */
#endif

typedef struct { int n; double *re, *im, *tr, *ti, *lr, *li; } qarm_sv;

#if defined(__GNUC__) || defined(__clang__)
#define qarm_sv_odd(v) __builtin_parityll((unsigned long long)(v))
#else
static int qarm_sv_odd(uint64_t v) { v ^= v >> 32; v ^= v >> 16; v ^= v >> 8; v ^= v >> 4; v ^= v >> 2; v ^= v >> 1; return (int)(v & 1); }
#endif
static int qarm_sv_popcount(uint64_t v) { int n = 0; while (v) { v &= v - 1; n++; } return n; }
static int qarm_sv_top(uint64_t v) { int t = 63; while (!(v >> t & 1)) t--; return t; }   /* v != 0 */

#ifndef QARM_SV_GETENV
#define QARM_SV_GETENV getenv                    /* libqarm: its settings (qarm_lib_set), then the environment */
#endif

/* The loop variable of each parallel loop is declared before its pragma, in a block of its own: MSVC's OpenMP
 * (/openmp:llvm) takes no declaration in the for. */
#ifdef _OPENMP
#define QARM_SV_PAR(N) QARM_SV_STR(omp parallel for schedule(static) if((N) >= QARM_SV_PAR_MIN))
#define QARM_SV_PAR_SUM(N, v) QARM_SV_STR(omp parallel for schedule(static) reduction(+:v) if((N) >= QARM_SV_PAR_MIN))
#define QARM_SV_STR(x) _Pragma(#x)
#else
#define QARM_SV_PAR(N)
#define QARM_SV_PAR_SUM(N, v)
#endif

static int qarm_sv_rot(int kind) { return kind == QARM_RY || kind == QARM_RZ || kind == QARM_PAULI_ROT; }

/* the low set bit of x: the pairs (b, b ^ x) are visited once, from the b with that bit clear */
static long qarm_sv_low(uint64_t x) { return (long)(x & (~x + 1)); }

/* b with a 0 inserted at bit position of the single-bit mask m: the k-th index whose bit m is clear */
static long qarm_sv_ins(long k, long m) { return ((k & ~(m - 1)) << 1) | (k & (m - 1)); }

/* exp(-i ang P) in place, P = i^popcount(x & z) X^x Z^z: cos(ang) psi - i sin(ang) P psi */
static void qarm_sv_pauli_rot(const qarm_sv *s, double *re, double *im, uint64_t x, uint64_t z, double ang)
{
    long N = 1L << s->n;
    double c = cos(ang), sn = sin(ang);
    int k = qarm_sv_popcount(x & z) & 3;
    /* -i sin * i^k = sin * (-i)^(1 - k): as a complex factor (fr, fi) on s(b) psi[b^x] */
    double fr = (k == 1) ? sn : (k == 3) ? -sn : 0, fi = (k == 0) ? -sn : (k == 2) ? sn : 0;
    if (!x) {                                       /* diagonal: exp(-i ang s(b)), P = +-Z..Z (k = 0) */
        {   long b;
        QARM_SV_PAR(N)
        for (b = 0; b < N; b++) {
            double g = qarm_sv_odd((uint64_t)b & z) ? -sn : sn, r = re[b], i = im[b];
            re[b] = c * r + g * i;
            im[b] = c * i - g * r;
        }
        }
        return;
    }
    long m = qarm_sv_low(x), half = N >> 1;
    {   long j;
    QARM_SV_PAR(half)
    for (j = 0; j < half; j++) {
        long b = qarm_sv_ins(j, m), u = b ^ (long)x;
        double sb = qarm_sv_odd((uint64_t)b & z) ? -1 : 1, su = qarm_sv_odd((uint64_t)u & z) ? -1 : 1;
        double br = re[b], bi = im[b], ur = re[u], ui = im[u];
        /* (P psi)[u] = i^k s(b) psi[b], (P psi)[b] = i^k s(u) psi[u] */
        re[b] = c * br + su * (fr * ur - fi * ui);
        im[b] = c * bi + su * (fr * ui + fi * ur);
        re[u] = c * ur + sb * (fr * br - fi * bi);
        im[u] = c * ui + sb * (fr * bi + fi * br);
    }
    }
}

/* one operation on (re, im), at angle ang (the angle of RY, RZ: exp(-i ang G/2); of a Pauli rotation: exp(-i ang P)) */
static void qarm_sv_apply(qarm_sv *s, double *re, double *im, const qarm_op *op, double ang)
{
    long N = 1L << s->n, m0 = 1L << op->q0, m1 = 1L << op->q1, half = N >> 1;
    double c = cos(ang / 2), sn = sin(ang / 2);
    const double h = 0.70710678118654752440;
    switch (op->kind) {
    case QARM_PAULI_ROT:
        qarm_sv_pauli_rot(s, re, im, op->x, op->z, ang);
        return;
    case QARM_X:
        {   long j;
        QARM_SV_PAR(half)
        for (j = 0; j < half; j++) {
            long b = qarm_sv_ins(j, m0), u = b | m0;
            double t = re[b]; re[b] = re[u]; re[u] = t;
            t = im[b]; im[b] = im[u]; im[u] = t;
        }
        }
        return;
    case QARM_H:
        {   long j;
        QARM_SV_PAR(half)
        for (j = 0; j < half; j++) {
            long b = qarm_sv_ins(j, m0), u = b | m0;
            double t = re[b]; re[b] = h * (t + re[u]); re[u] = h * (t - re[u]);
            t = im[b]; im[b] = h * (t + im[u]); im[u] = h * (t - im[u]);
        }
        }
        return;
    case QARM_RY:
        {   long j;
        QARM_SV_PAR(half)
        for (j = 0; j < half; j++) {
            long b = qarm_sv_ins(j, m0), u = b | m0;
            double t = re[b]; re[b] = c * t - sn * re[u]; re[u] = sn * t + c * re[u];
            t = im[b]; im[b] = c * t - sn * im[u]; im[u] = sn * t + c * im[u];
        }
        }
        return;
    case QARM_RZ:
        {   long b;
        QARM_SV_PAR(N)
        for (b = 0; b < N; b++) {
            double s2 = (b & m0) ? sn : -sn, t = re[b];
            re[b] = c * t - s2 * im[b]; im[b] = s2 * t + c * im[b];
        }
        }
        return;
    case QARM_CX:                                   /* control q0, target q1: the pairs with q0 set */
        {   long j;
        QARM_SV_PAR(half)
        for (j = 0; j < half; j++) {
            long b = qarm_sv_ins(j, m1), u = b | m1;
            if (!(b & m0)) continue;
            double t = re[b]; re[b] = re[u]; re[u] = t;
            t = im[b]; im[b] = im[u]; im[u] = t;
        }
        }
        return;
    case QARM_CZ:
        {   long b;
        QARM_SV_PAR(N)
        for (b = 0; b < N; b++)
            if ((b & m0) && (b & m1)) { re[b] = -re[b]; im[b] = -im[b]; }
        }
        return;
    }
}

static double qarm_sv_angle(const qarm_op *op, const double *theta)
{
    return qarm_sv_rot(op->kind) ? op->scale * theta[op->param] : 0;
}

/* A UCC excitation is several Pauli rotations with one parameter and one X mask that commute (a double: 8): on each
 * pair (b, b ^ x) their sum A = sum scale_j P_j is the 2x2 block [[0, f(u)], [f(b), 0]], f(b) = sum scale_j i^k_j
 * s_j(b), and exp(-i t A) is exactly cos(t|f|) - i sin(t|f|) A / |f| there: one pass for the whole excitation.
 * f(b) depends only on the parities of b & z_j: a table of 2^ops entries, made once per pass (cos and sin
 * included), indexed by those parities; u's index is b's xor the parities of x & z_j.
 * qarm_sv_block: the end of the block that starts at op o (o + 1 when o is not such a rotation). */
#define QARM_SV_BLOCK 8
static uint32_t qarm_sv_block(const qarm_ansatz *a, uint32_t o)
{
    const qarm_op *p = &a->op[o];
    uint32_t e = o + 1;
    if (p->kind != QARM_PAULI_ROT || !p->x) return e;
    for (; e < a->ops && e - o < QARM_SV_BLOCK; e++) {
        const qarm_op *q = &a->op[e];
        if (q->kind != QARM_PAULI_ROT || q->param != p->param || q->x != p->x) break;
        int commute = 1;
        for (uint32_t k = o; k < e; k++)              /* X^x Z^z, X^x Z^z': they commute when x . (z ^ z') is even */
            if (qarm_sv_popcount(p->x & (a->op[k].z ^ q->z)) & 1) { commute = 0; break; }
        if (!commute) break;
    }
    return e;
}

typedef struct { uint64_t x, z[QARM_SV_BLOCK]; int n; unsigned flip; double fr[1 << QARM_SV_BLOCK],
                 fi[1 << QARM_SV_BLOCK], c[1 << QARM_SV_BLOCK], sn[1 << QARM_SV_BLOCK]; } qarm_sv_blk;

static void qarm_sv_blk_make(qarm_sv_blk *k, const qarm_ansatz *a, uint32_t o, uint32_t e, double t)
{
    k->x = a->op[o].x;
    k->n = (int)(e - o);
    k->flip = 0;
    for (int j = 0; j < k->n; j++) {
        k->z[j] = a->op[o + j].z;
        if (qarm_sv_odd(k->x & k->z[j])) k->flip |= 1u << j;   /* s_j(b ^ x) = s_j(b) (-1)^parity(x & z_j) */
    }
    for (unsigned idx = 0; idx < (1u << k->n); idx++) {
        double r = 0, i = 0;
        for (int j = 0; j < k->n; j++) {
            const qarm_op *q = &a->op[o + j];
            double c = (idx >> j & 1) ? -q->scale : q->scale;
            switch (qarm_sv_popcount(q->x & q->z) & 3) {
            case 0: r += c; break;
            case 1: i += c; break;
            case 2: r -= c; break;
            default: i -= c;
            }
        }
        double mag = sqrt(r * r + i * i);
        k->fr[idx] = r;
        k->fi[idx] = i;
        k->c[idx] = cos(t * mag);
        k->sn[idx] = mag > 0 ? sin(t * mag) / mag : 0;
    }
}

static unsigned qarm_sv_blk_idx(const qarm_sv_blk *k, long b)
{
    unsigned idx = 0;
    for (int j = 0; j < k->n; j++) idx |= (unsigned)qarm_sv_odd((uint64_t)b & k->z[j]) << j;
    return idx;
}

/* exp(-i t A) of the block on (re, im) */
static void qarm_sv_block_rot(const qarm_sv *s, const qarm_ansatz *a, uint32_t o, uint32_t e, double *re, double *im,
                              double t)
{
    static qarm_sv_blk k;                             /* 8 KB: not on the stack (macOS probes large frames) */
    qarm_sv_blk_make(&k, a, o, e, t);
    uint64_t x = k.x;
    long half = (1L << s->n) >> 1, m = qarm_sv_low(x);
    {   long j;
    QARM_SV_PAR(half)
    for (j = 0; j < half; j++) {
        long b = qarm_sv_ins(j, m), u = b ^ (long)x;
        unsigned ib = qarm_sv_blk_idx(&k, b), iu = ib ^ k.flip;
        double c = k.c[ib], sn = k.sn[ib];           /* |f(b)| = |f(u)| (A is Hermitian) */
        double fr = k.fr[ib], fi = k.fi[ib], gr = k.fr[iu], gi = k.fi[iu];
        double br = re[b], bi = im[b], ur = re[u], ui = im[u];
        /* new[b] = c psi[b] - i sn f(u) psi[u]; new[u] = c psi[u] - i sn f(b) psi[b] */
        double ar = gr * ur - gi * ui, ai = gr * ui + gi * ur;    /* f(u) psi[u] */
        double cr = fr * br - fi * bi, ci = fr * bi + fi * br;    /* f(b) psi[b] */
        re[b] = c * br + sn * ai; im[b] = c * bi - sn * ar;
        re[u] = c * ur + sn * ci; im[u] = c * ui - sn * cr;
    }
    }
}

/* 2 Re <l| -i A |p> of the block */
static double qarm_sv_block_d(const qarm_sv *s, const qarm_ansatz *a, uint32_t o, uint32_t e)
{
    static qarm_sv_blk k;
    qarm_sv_blk_make(&k, a, o, e, 0);
    uint64_t x = k.x;
    long N = 1L << s->n;
    double d = 0;
    {   long b;
    QARM_SV_PAR_SUM(N, d)
    for (b = 0; b < N; b++) {
        unsigned ib = qarm_sv_blk_idx(&k, b);
        double fr = k.fr[ib], fi = k.fi[ib];
        long u = b ^ (long)x;
        double pr = fr * s->re[b] - fi * s->im[b], pi = fr * s->im[b] + fi * s->re[b];   /* (A p)[u] */
        d += s->lr[u] * pi - s->li[u] * pr;                       /* Re conj(l) (-i) (A p) */
    }
    }
    return 2 * d;
}

static void qarm_sv_prepare(qarm_sv *s, const qarm_ansatz *a, const double *theta)
{
    long N = 1L << s->n;
    {   long b;
    QARM_SV_PAR(N)
    for (b = 0; b < N; b++) s->re[b] = s->im[b] = 0;
    }
    s->re[a->init] = 1;
    for (uint32_t o = 0, e; o < a->ops; o = e) {
        e = qarm_sv_block(a, o);
        if (e - o > 1) qarm_sv_block_rot(s, a, o, e, s->re, s->im, theta[a->op[o].param]);
        else qarm_sv_apply(s, s->re, s->im, &a->op[o], qarm_sv_angle(&a->op[o], theta));
    }
}

/* H's terms in groups of equal X mask: an index array sorted by x (malloc'd), and the groups' bounds */
typedef struct { uint32_t *idx, *start, groups; } qarm_sv_groups;

static int qarm_sv_cmp_x(const void *a, const void *b, const qarm_hamiltonian *h)
{
    uint64_t p = h->t[*(const uint32_t *)a].x, q = h->t[*(const uint32_t *)b].x;
    return p < q ? -1 : p > q;
}

static qarm_sv_groups qarm_sv_group(const qarm_hamiltonian *h)
{
    qarm_sv_groups g = {(uint32_t *)malloc(sizeof(uint32_t) * (h->terms + 1)),
                        (uint32_t *)malloc(sizeof(uint32_t) * (h->terms + 2)), 0};
    for (uint32_t j = 0; j < h->terms; j++) g.idx[j] = j;
    for (uint32_t j = 1; j < h->terms; j++) {      /* insertion sort: stable, and tables come mostly in order */
        uint32_t v = g.idx[j], k = j;
        while (k > 0 && qarm_sv_cmp_x(&g.idx[k - 1], &v, h) > 0) { g.idx[k] = g.idx[k - 1]; k--; }
        g.idx[k] = v;
    }
    for (uint32_t j = 0; j < h->terms; j++)
        if (j == 0 || h->t[g.idx[j]].x != h->t[g.idx[j - 1]].x) g.start[g.groups++] = j;
    g.start[g.groups] = h->terms;
    return g;
}

/* f_g(b) = sum over the terms of group g of c i^k s(b), with s(b) = (-1)^popcount(b & z): H = sum_g X^x_g F_g, F_g
 * diagonal. f_g does not depend on the state, so it is computed once per Hamiltonian and kept (the largest groups
 * first, within QARM_SV_CACHE_MB): then a group's pass is one multiply-add per amplitude. A real Hamiltonian
 * (an even number of Y in every term, as molecular ones) needs only the real part. */
#ifndef QARM_SV_CACHE_MB
#define QARM_SV_CACHE_MB 1024
#endif
/* A group whose z masks span r <= QARM_SV_RANK dimensions over GF(2) needs no stored f: with a basis v_1..v_r of
 * that span, s_j(b) depends only on the r parities of b & v_i, so f(b) is a table of 2^r entries indexed by them. */
#ifndef QARM_SV_RANK
#define QARM_SV_RANK 10
#endif
typedef struct { int r; uint64_t v[QARM_SV_RANK]; double *tr, *ti; } qarm_sv_rank_t;
/* the cache of one Hamiltonian's tables, known by a copy of its terms (tc): a Hamiltonian at the same address with
 * other terms, such as one built again in a reused buffer, is another Hamiltonian */
typedef struct { const qarm_hamiltonian *h; const qarm_pauli *t; qarm_pauli *tc; uint32_t terms; int n; qarm_sv_groups g;
                 double **fr, **fi; qarm_sv_rank_t *rk; } qarm_sv_cache;

/* the basis of the group's z masks, and each term's coordinates in it; 0 when the rank is above QARM_SV_RANK */
static int qarm_sv_rank_make(const qarm_hamiltonian *h, const qarm_sv_groups *g, uint32_t gi, qarm_sv_rank_t *rk)
{
    uint64_t piv[64] = {0}, comb[64] = {0};       /* echelon rows by top bit, and which basis vectors they hold */
    int r = 0;
    rk->r = 0; rk->tr = rk->ti = NULL;
    for (uint32_t j = g->start[gi]; j < g->start[gi + 1]; j++) {
        uint64_t z = h->t[g->idx[j]].z, c = 0;
        while (z) {
            int top = qarm_sv_top(z);
            if (!piv[top]) {
                if (r == QARM_SV_RANK) return 0;
                rk->v[r] = h->t[g->idx[j]].z;     /* a new basis vector: this term's own z */
                piv[top] = z;
                comb[top] = c ^ (1ULL << r);
                r++;
                z = 0;
                break;
            }
            z ^= piv[top];
            c ^= comb[top];
        }
    }
    rk->r = r;
    unsigned T = 1u << r;
    rk->tr = (double *)calloc(T, sizeof(double));
    rk->ti = (double *)calloc(T, sizeof(double));
    uint64_t x = h->t[g->idx[g->start[gi]]].x;
    for (uint32_t j = g->start[gi]; j < g->start[gi + 1]; j++) {
        uint64_t z = h->t[g->idx[j]].z, c = 0;     /* the coordinates of z in the basis v */
        while (z) {
            int top = qarm_sv_top(z);
            z ^= piv[top];
            c ^= comb[top];
        }
        double cf = h->t[g->idx[j]].c;
        int k = qarm_sv_popcount(x & h->t[g->idx[j]].z) & 3;
        for (unsigned pat = 0; pat < T; pat++) {   /* s_j = (-1)^(the parities of the basis vectors in c) */
            double v = qarm_sv_popcount(pat & c) & 1 ? -cf : cf;
            if (k == 0) rk->tr[pat] += v; else if (k == 1) rk->ti[pat] += v;
            else if (k == 2) rk->tr[pat] -= v; else rk->ti[pat] -= v;
        }
    }
    return 1;
}
static qarm_sv_cache qarm_sv_hc;                      /* one Hamiltonian at a time (libqarm: under its lock) */

static void qarm_sv_factor(const qarm_hamiltonian *h, const qarm_sv_groups *g, uint32_t gi, long b, double *fr,
                           double *fi)
{
    uint64_t x = h->t[g->idx[g->start[gi]]].x;
    double r = 0, i = 0;
    for (uint32_t j = g->start[gi]; j < g->start[gi + 1]; j++) {
        const qarm_pauli *t = &h->t[g->idx[j]];
        double c = qarm_sv_odd((uint64_t)b & t->z) ? -t->c : t->c;
        switch (qarm_sv_popcount(x & t->z) & 3) {
        case 0: r += c; break;
        case 1: i += c; break;
        case 2: r -= c; break;
        default: i -= c;
        }
    }
    *fr = r;
    *fi = i;
}

static qarm_sv_cache *qarm_sv_cached(const qarm_sv *s, const qarm_hamiltonian *h)
{
    qarm_sv_cache *c = &qarm_sv_hc;
    if (c->tc && c->terms == h->terms && c->n == s->n &&
        (!h->terms || !memcmp(c->tc, h->t, sizeof(qarm_pauli) * h->terms))) return c;
    if (c->fr) {
        for (uint32_t gi = 0; gi < c->g.groups; gi++) {
            free(c->fr[gi]); free(c->fi[gi]); free(c->rk[gi].tr); free(c->rk[gi].ti);
        }
        free(c->fr); free(c->fi); free(c->rk); free(c->g.idx); free(c->g.start);
    }
    long N = 1L << s->n;
    free(c->tc);
    c->tc = (qarm_pauli *)malloc(sizeof(qarm_pauli) * (h->terms ? h->terms : 1));
    if (c->tc && h->terms) memcpy(c->tc, h->t, sizeof(qarm_pauli) * h->terms);
    c->h = h; c->t = h->t; c->terms = h->terms; c->n = s->n;
    c->g = qarm_sv_group(h);
    c->fr = (double **)calloc(c->g.groups, sizeof(double *));
    c->fi = (double **)calloc(c->g.groups, sizeof(double *));
    c->rk = (qarm_sv_rank_t *)calloc(c->g.groups, sizeof(qarm_sv_rank_t));
    for (uint32_t gi = 0; gi < c->g.groups; gi++) qarm_sv_rank_make(h, &c->g, gi, &c->rk[gi]);
    uint32_t *order = (uint32_t *)malloc(sizeof(uint32_t) * (c->g.groups + 1));
    for (uint32_t gi = 0; gi < c->g.groups; gi++) order[gi] = gi;
    for (uint32_t a = 1; a < c->g.groups; a++) {      /* the largest groups first: they save the most */
        uint32_t v = order[a], k = a, sz = c->g.start[v + 1] - c->g.start[v];
        while (k > 0 && c->g.start[order[k - 1] + 1] - c->g.start[order[k - 1]] < sz) { order[k] = order[k - 1]; k--; }
        order[k] = v;
    }
    double budget = (double)QARM_SV_CACHE_MB * 1048576, used = 0;
    const char *env = QARM_SV_GETENV("QARM_SV_CACHE_MB");
    if (env) budget = atof(env) * 1048576;
    for (uint32_t a = 0; a < c->g.groups; a++) {
        uint32_t gi = order[a];
        int imag = 0, real = 0;
        uint64_t x = h->t[c->g.idx[c->g.start[gi]]].x;
        for (uint32_t j = c->g.start[gi]; j < c->g.start[gi + 1]; j++) {
            if (qarm_sv_popcount(x & h->t[c->g.idx[j]].z) & 1) imag = 1; else real = 1;
        }
        double bytes = (double)N * sizeof(double) * (real + imag);
        if (c->rk[gi].tr || c->g.start[gi + 1] - c->g.start[gi] < 2 || used + bytes > budget) continue;
        used += bytes;
        double *fr = real ? (double *)malloc(sizeof(double) * N) : NULL;
        double *fi = imag ? (double *)malloc(sizeof(double) * N) : NULL;
        {   long b;
        QARM_SV_PAR(N)
        for (b = 0; b < N; b++) {
            double r, i;
            qarm_sv_factor(h, &c->g, gi, b, &r, &i);
            if (fr) fr[b] = r;
            if (fi) fi[b] = i;
        }
        }
        c->fr[gi] = fr ? fr : NULL;
        c->fi[gi] = fi;
        if (!fr && !fi) continue;
        if (!fr) c->fr[gi] = NULL;
    }
    free(order);
    return c;
}

/* <psi|H|psi>; with hr, hi also (hr, hi) = (H - constant) psi. One pass per X group: for each b the group's
 * factor f(b) multiplies psi[b] into (H psi)[b ^ x]. */
static double qarm_sv_hamiltonian(const qarm_sv *s, const qarm_hamiltonian *h, double *hr, double *hi)
{
    long N = 1L << s->n;
    const double *re = s->re, *im = s->im;
    double e = h->constant;
    if (hr) {
        {   long b;
        QARM_SV_PAR(N)
        for (b = 0; b < N; b++) hr[b] = hi[b] = 0;
        }
    }
    qarm_sv_cache *c = qarm_sv_cached(s, h);
    const qarm_sv_groups *g = &c->g;
    for (uint32_t gi = 0; gi < g->groups; gi++) {
        uint64_t x = h->t[g->idx[g->start[gi]]].x;
        const double *Fr = c->fr[gi], *Fi = c->fi[gi];
        const qarm_sv_rank_t *rk = &c->rk[gi];
        int cached = Fr || Fi;
        double v = 0;
        {   long b;
        QARM_SV_PAR_SUM(N, v)
        for (b = 0; b < N; b++) {
            double fr, fi;
            if (rk->tr) {
                unsigned pat = 0;
                for (int i = 0; i < rk->r; i++) pat |= (unsigned)qarm_sv_odd((uint64_t)b & rk->v[i]) << i;
                fr = rk->tr[pat]; fi = rk->ti[pat];
            } else if (cached) { fr = Fr ? Fr[b] : 0; fi = Fi ? Fi[b] : 0; }
            else qarm_sv_factor(h, g, gi, b, &fr, &fi);
            long u = b ^ (long)x;
            double pr = fr * re[b] - fi * im[b], pi = fr * im[b] + fi * re[b];
            v += re[u] * pr + im[u] * pi;           /* Re <psi[u] | (P psi)[u]> */
            if (hr) { hr[u] += pr; hi[u] += pi; }   /* b -> u is a bijection: no two b write one u */
        }
        }
        e += v;
    }
    return e;
}

static double qarm_sv_energy(qarm_sv *s, const qarm_hamiltonian *h) { return qarm_sv_hamiltonian(s, h, NULL, NULL); }

/* (lr, li) = H (re, im) - constant (re, im); returns <psi|H|psi> */
static double qarm_sv_hpsi(qarm_sv *s, const qarm_hamiltonian *h) { return qarm_sv_hamiltonian(s, h, s->lr, s->li); }

/* 2 Re <l| -i P |p>, P = i^k X^x Z^z: the derivative of a Pauli rotation's energy, in one pass */
static double qarm_sv_dpauli(const qarm_sv *s, uint64_t x, uint64_t z)
{
    long N = 1L << s->n;
    int k = qarm_sv_popcount(x & z) & 3;
    double fr = (k == 1) ? 1 : (k == 3) ? -1 : 0, fi = (k == 0) ? -1 : (k == 2) ? 1 : 0;   /* -i * i^k */
    double d = 0;
    {   long b;
    QARM_SV_PAR_SUM(N, d)
    for (b = 0; b < N; b++) {
        double sg = qarm_sv_odd((uint64_t)b & z) ? -1 : 1, pr = s->re[b], pi = s->im[b];
        long u = b ^ (long)x;                       /* (-iP p)[u] = sg (fr + i fi) p[b] */
        d += sg * (s->lr[u] * (fr * pr - fi * pi) + s->li[u] * (fr * pi + fi * pr));
    }
    }
    return 2 * d;
}

/* E(theta) and dE/dtheta: with |phi_k> the state after operation k and <lambda_k| = <psi| H U_n .. U_k+1,
 * dE/d(angle_k) = 2 Re <lambda_k| dU_k/d(angle) U_k^-1 |phi_k>; both are stepped back by U_k^-1 */
static double qarm_sv_grad(qarm_sv *s, const qarm_hamiltonian *h, const qarm_ansatz *a, const double *theta,
                           double *grad)
{
    long N = 1L << s->n;
    for (uint32_t p = 0; p < a->params; p++) grad[p] = 0;
    qarm_sv_prepare(s, a, theta);
    double e = qarm_sv_hpsi(s, h);
    uint32_t *ends = (uint32_t *)malloc(sizeof(uint32_t) * (a->ops + 1)), nb = 0;   /* the blocks, walked back */
    for (uint32_t o = 0; o < a->ops; o = ends[nb++]) ends[nb] = qarm_sv_block(a, o);
    for (long bi = (long)nb - 1; bi >= 0; bi--) {
        uint32_t o0 = bi ? ends[bi - 1] : 0, o1 = ends[bi];
        if (o1 - o0 > 1) {
            double t = theta[a->op[o0].param];
            grad[a->op[o0].param] += qarm_sv_block_d(s, a, o0, o1);
            qarm_sv_block_rot(s, a, o0, o1, s->re, s->im, -t);
            qarm_sv_block_rot(s, a, o0, o1, s->lr, s->li, -t);
            continue;
        }
        long o = o0;
        const qarm_op *op = &a->op[o];
        double ang = qarm_sv_angle(op, theta);
        if (qarm_sv_rot(op->kind)) {
            double d = 0;                                 /* 2 Re <lambda| -i G |phi>, G = Y/2, Z/2 or P */
            if (op->kind == QARM_PAULI_ROT) {
                d = qarm_sv_dpauli(s, op->x, op->z);
            } else if (op->kind == QARM_RY) {            /* -iY: |0> -> |1>, |1> -> -|0> */
                long m0 = 1L << op->q0, half = N >> 1;
                {   long j;
                QARM_SV_PAR_SUM(half, d)
                for (j = 0; j < half; j++) {
                    long b = qarm_sv_ins(j, m0), u = b | m0;
                    d += s->lr[b] * -s->re[u] + s->li[b] * -s->im[u] + s->lr[u] * s->re[b] + s->li[u] * s->im[b];
                }
                }
            } else {                                      /* -iZ: (r + i m) -> (m - i r) on |0>, (-m + i r) on |1> */
                long m0 = 1L << op->q0;
                {   long b;
                QARM_SV_PAR_SUM(N, d)
                for (b = 0; b < N; b++) {
                    double sg = (b & m0) ? -1 : 1;
                    d += sg * (s->lr[b] * s->im[b] - s->li[b] * s->re[b]);
                }
                }
            }
            grad[op->param] += op->scale * d;
        }
        qarm_sv_apply(s, s->re, s->im, op, -ang);       /* the inverse: X, H, CX, CZ are their own */
        qarm_sv_apply(s, s->lr, s->li, op, -ang);
    }
    free(ends);
    return e;
}

/* QCIRC: a qarm_gate as up to 15 operations of the VQE engine (X, H, CX, CZ, RY, RZ; angles in scale, param 0), equal
 * up to a global phase: Y = RY(pi), Z = RZ(pi), S = RZ(pi/2), T = RZ(pi/4), SX = H RZ(pi/2) H, RX = H RZ H, SWAP =
 * three CX, CCX the standard Clifford+T circuit. Returns the number of operations, 0 for an unknown kind. */
static int qarm_sv_lower(const qarm_gate *g, qarm_op *out)
{
    const double pi = 3.14159265358979323846;
    int n = 0;
#define OP(k, a, b, ang) (out[n++] = (qarm_op){(uint8_t)(k), (uint8_t)(a), (uint8_t)(b), 0, 0, (ang), 0, 0})
    switch (g->kind) {
    case QARM_G_X: OP(QARM_X, g->q0, 0, 0); break;
    case QARM_G_Y: OP(QARM_RY, g->q0, 0, pi); break;
    case QARM_G_Z: OP(QARM_RZ, g->q0, 0, pi); break;
    case QARM_G_H: OP(QARM_H, g->q0, 0, 0); break;
    case QARM_G_S: OP(QARM_RZ, g->q0, 0, pi / 2); break;
    case QARM_G_SDG: OP(QARM_RZ, g->q0, 0, -pi / 2); break;
    case QARM_G_T: OP(QARM_RZ, g->q0, 0, pi / 4); break;
    case QARM_G_TDG: OP(QARM_RZ, g->q0, 0, -pi / 4); break;
    case QARM_G_SX: OP(QARM_H, g->q0, 0, 0); OP(QARM_RZ, g->q0, 0, pi / 2); OP(QARM_H, g->q0, 0, 0); break;
    case QARM_G_RX: OP(QARM_H, g->q0, 0, 0); OP(QARM_RZ, g->q0, 0, g->angle); OP(QARM_H, g->q0, 0, 0); break;
    case QARM_G_RY: OP(QARM_RY, g->q0, 0, g->angle); break;
    case QARM_G_RZ: OP(QARM_RZ, g->q0, 0, g->angle); break;
    case QARM_G_CX: OP(QARM_CX, g->q0, g->q1, 0); break;
    case QARM_G_CZ: OP(QARM_CZ, g->q0, g->q1, 0); break;
    case QARM_G_SWAP: OP(QARM_CX, g->q0, g->q1, 0); OP(QARM_CX, g->q1, g->q0, 0); OP(QARM_CX, g->q0, g->q1, 0); break;
    case QARM_G_CCX: {
        int a = g->q0, b = g->q1, c = g->q2;
        OP(QARM_H, c, 0, 0); OP(QARM_CX, b, c, 0); OP(QARM_RZ, c, 0, -pi / 4); OP(QARM_CX, a, c, 0);
        OP(QARM_RZ, c, 0, pi / 4); OP(QARM_CX, b, c, 0); OP(QARM_RZ, c, 0, -pi / 4); OP(QARM_CX, a, c, 0);
        OP(QARM_RZ, b, 0, pi / 4); OP(QARM_RZ, c, 0, pi / 4); OP(QARM_H, c, 0, 0); OP(QARM_CX, a, b, 0);
        OP(QARM_RZ, a, 0, pi / 4); OP(QARM_RZ, b, 0, -pi / 4); OP(QARM_CX, a, b, 0);
        break;
    }
    }
#undef OP
    return n;
}

/* ORACLE and PHASE (1.5, docs/qarm_isa.md 5.10): NULL, or why the gate is refused on n qubits */
static int qarm_sv_is_table(int kind) { return kind == QARM_G_ORACLE || kind == QARM_G_PHASE; }
static const char *qarm_sv_table_check(const qarm_gate *g, uint32_t n)
{
    const qarm_table *t = qarm_gate_table(g);
    if (!t) return "no table";
    uint32_t in = t->in_bits, out = t->out_bits;
    if (in < 1 || in > QARM_TABLE_MAX_IN) return "the table's in_bits must be 1 to 24";
    if (out < 1 || out > 64) return "the table's out_bits must be 1 to 64";
    if (!t->f) return "the table has no values";
    if (g->q2) return "q2 must be 0";
    if ((uint64_t)g->q0 + in > n) return "the input register goes past the circuit's qubits";
    if (g->kind == QARM_G_PHASE) {
        if (out != 1) return "a PHASE table has out_bits 1";
        if (g->q1) return "a PHASE gate's q1 must be 0";
    } else {
        if ((uint64_t)g->q1 + out > n) return "the output register goes past the circuit's qubits";
        if (g->q1 < g->q0 + in && g->q0 < g->q1 + out) return "the input and output registers overlap";
    }
    uint64_t over = out == 64 ? 0 : ~0ULL << out;
    for (uint64_t x = 0; x < 1ULL << in; x++)
        if (t->f[x] & over) return "a value of the table does not fit in out_bits";
    return 0;
}

/* apply an ORACLE or PHASE gate (checked) to (re, im) */
static void qarm_sv_table(const qarm_sv *s, double *re, double *im, const qarm_gate *g)
{
    const qarm_table *t = qarm_gate_table(g);
    const uint64_t *f = t->f;
    long N = 1L << s->n;
    uint64_t mx = (1ULL << t->in_bits) - 1;
    int q0 = g->q0, q1 = g->q1;
    if (g->kind == QARM_G_PHASE) {
        QARM_SV_PAR(N)
        for (long b = 0; b < N; b++)
            if (f[((uint64_t)b >> q0) & mx] & 1) { re[b] = -re[b]; im[b] = -im[b]; }
        return;
    }
    QARM_SV_PAR(N)                               /* y XOR f(x): an involution, so a swap of each pair b < b' */
    for (long b = 0; b < N; b++) {
        uint64_t v = f[((uint64_t)b >> q0) & mx];
        long c = (long)((uint64_t)b ^ (v << q1));
        if (c > b) {
            double r = re[b], i = im[b];
            re[b] = re[c]; im[b] = im[c];
            re[c] = r; im[c] = i;
        }
    }
}

/* a gate's qubits inside 0 .. n - 1 and different from each other; a table gate as 5.10 says */
static int qarm_sv_gate_ok(const qarm_gate *g, uint32_t n)
{
    int k = g->kind, two = k == QARM_G_CX || k == QARM_G_CZ || k == QARM_G_SWAP, three = k == QARM_G_CCX;
    if (qarm_sv_is_table(k)) return !qarm_sv_table_check(g, n);
    if (k < 1 || k > QARM_G_LAST || g->q0 >= n) return 0;
    if ((two || three) && (g->q1 >= n || g->q1 == g->q0)) return 0;
    if (three && (g->q2 >= n || g->q2 == g->q0 || g->q2 == g->q1)) return 0;
    return 1;
}

/* the circuit on |0..0>: (re, im) */
static void qarm_sv_circuit(qarm_sv *s, const qarm_circuit *c)
{
    static const double one = 1;
    qarm_op ops[16];
    for (long b = 0; b < (1L << s->n); b++) s->re[b] = s->im[b] = 0;
    s->re[0] = 1;
    for (uint32_t i = 0; i < c->gates; i++) {
        if (qarm_sv_is_table(c->g[i].kind)) { qarm_sv_table(s, s->re, s->im, &c->g[i]); continue; }
        int k = qarm_sv_lower(&c->g[i], ops);
        for (int j = 0; j < k; j++) qarm_sv_apply(s, s->re, s->im, &ops[j], qarm_sv_angle(&ops[j], &one));
    }
}

/* ---------------------------------------------------------------- dynamic circuits (QDCIRC, docs/qarm_isa.md 5.9, 6.8)
 * Each shot a trajectory: the state vector collapses at every MEASURE and RESET (Born's rule, then renormalized),
 * and a gate whose condition does not hold is skipped. The gates before the first MEASURE, RESET or condition are
 * the same in every shot: they run once, and each shot starts from a copy (in tr, ti). */
#define QARM_SV_D_MAX_QUBITS 24
#ifndef QARM_SV_D_WORK
#define QARM_SV_D_WORK 4e10                       /* amplitude updates a QDCIRC may take on a simulator */
#endif

/* PARITY's source bits (m << q1), or 0 when the gate is malformed for clbits classical bits (5.9) */
static uint64_t qarm_sv_parity_mask(const qarm_gate *g, uint32_t clbits)
{
    double a = g->angle;
    if (g->q2 || g->q0 >= clbits || g->q1 >= clbits || !(a >= 1 && a <= QARM_PARITY_MAX_MASK) || a != floor(a)) return 0;
    uint64_t m = (uint64_t)a, s = m << g->q1;
    if (s >> g->q1 != m || (clbits < 64 && s >> clbits)) return 0;
    return s;
}

/* NULL, or why the table is refused (5.9); *bad: the gate */
static const char *qarm_sv_dcheck(const qarm_dcircuit *c, uint32_t *bad)
{
    *bad = 0;
    if (!c || c->qubits < 1 || c->qubits > 64) return "qubits must be 1 to 64";
    if (c->clbits < 1 || c->clbits > 64) return "clbits must be 1 to 64";
    if (c->flags) return "flags must be 0";
    if (c->gates && !c->g) return "no gate table";
    for (uint32_t i = 0; i < c->gates; i++) {
        const qarm_gate *g = &c->g[i];
        uint32_t cond = g->reserved;
        *bad = i;
        if (g->kind == QARM_G_MEASURE) {
            if (g->q0 >= c->qubits || g->q1 >= c->clbits) return "a MEASURE's qubit or classical bit is out of range";
        } else if (g->kind == QARM_G_RESET) {
            if (g->q0 >= c->qubits) return "a RESET's qubit is out of range";
        } else if (g->kind == QARM_G_PARITY) {
            if (!qarm_sv_parity_mask(g, c->clbits)) return "a PARITY's bits are out of range, or its mask is not an integer "
                                                         "from 1 to 2^53 - 1, or q2 is not 0";
        } else if (qarm_sv_is_table(g->kind)) {
            const char *why = qarm_sv_table_check(g, c->qubits);
            if (why) return why;
        } else if (!qarm_sv_gate_ok(g, c->qubits)) {
            return "a gate's kind or qubits";
        }
        if (!QARM_COND_VALID(cond)) return "a condition with bits QARM_IF does not set";
        if (cond && (QARM_COND_LO(cond) + QARM_COND_N(cond) > c->clbits || QARM_COND_V(cond) >> QARM_COND_N(cond)))
            return "a condition on classical bits out of range, or a value wider than its bits";
    }
    return 0;
}

static int qarm_sv_dtaken(uint32_t cond, uint64_t reg)
{
    if (!cond) return 1;
    uint64_t mask = (1ULL << QARM_COND_N(cond)) - 1;
    return ((reg >> QARM_COND_LO(cond)) & mask) == QARM_COND_V(cond);
}

/* the first gate that is not the same in every shot */
static uint32_t qarm_sv_dprefix(const qarm_dcircuit *c)
{
    uint32_t i = 0;
    while (i < c->gates && (c->g[i].kind <= QARM_G_LAST || qarm_sv_is_table(c->g[i].kind)) && !c->g[i].reserved) i++;
    return i;
}

/* measure qubit q: the outcome (u uniform in [0, 1)), the state collapsed onto it */
static int qarm_sv_measure(qarm_sv *s, int q, double u)
{
    long N = 1L << s->n, m = 1L << q;
    double p1 = 0;
    for (long b = 0; b < N; b++)
        if (b & m) p1 += s->re[b] * s->re[b] + s->im[b] * s->im[b];
    int one = u < p1;
    double p = one ? p1 : 1 - p1, f = p > 0 ? 1 / sqrt(p) : 0;
    for (long b = 0; b < N; b++) {
        if (!!(b & m) == one) { s->re[b] *= f; s->im[b] *= f; }
        else s->re[b] = s->im[b] = 0;
    }
    return one;
}

/* shots outcomes (the classical registers); s holds 2^qubits amplitudes and its tr, ti as many. The table checked. */
static void qarm_sv_dynamic(qarm_sv *s, const qarm_dcircuit *c, int shots, uint64_t *out, double (*uniform)(void *),
                            void *ctx)
{
    static const double one = 1;
    long N = 1L << s->n;
    qarm_op ops[16];
    uint32_t pre = qarm_sv_dprefix(c);
    for (long b = 0; b < N; b++) s->re[b] = s->im[b] = 0;
    s->re[0] = 1;
    for (uint32_t i = 0; i < pre; i++) {
        if (qarm_sv_is_table(c->g[i].kind)) { qarm_sv_table(s, s->re, s->im, &c->g[i]); continue; }
        int k = qarm_sv_lower(&c->g[i], ops);
        for (int j = 0; j < k; j++) qarm_sv_apply(s, s->re, s->im, &ops[j], qarm_sv_angle(&ops[j], &one));
    }
    for (long b = 0; b < N; b++) { s->tr[b] = s->re[b]; s->ti[b] = s->im[b]; }
    for (int shot = 0; shot < shots; shot++) {
        if (shot)
            for (long b = 0; b < N; b++) { s->re[b] = s->tr[b]; s->im[b] = s->ti[b]; }
        uint64_t reg = 0;
        for (uint32_t i = pre; i < c->gates; i++) {
            const qarm_gate *g = &c->g[i];
            if (!qarm_sv_dtaken(g->reserved, reg)) continue;
            if (g->kind == QARM_G_MEASURE) {
                int r = qarm_sv_measure(s, g->q0, uniform(ctx));
                reg = (reg & ~(1ULL << g->q1)) | (uint64_t)r << g->q1;
            } else if (g->kind == QARM_G_RESET) {
                if (qarm_sv_measure(s, g->q0, uniform(ctx))) {
                    qarm_op x = {QARM_X, g->q0, 0, 0, 0, 0, 0, 0};
                    qarm_sv_apply(s, s->re, s->im, &x, 0);
                }
            } else if (g->kind == QARM_G_PARITY) {
                uint64_t m = qarm_sv_parity_mask(g, c->clbits), x = reg & m;
                int p = 0;
                while (x) { p ^= 1; x &= x - 1; }
                reg = (reg & ~(1ULL << g->q0)) | (uint64_t)p << g->q0;
            } else if (qarm_sv_is_table(g->kind)) {
                qarm_sv_table(s, s->re, s->im, g);
            } else {
                int k = qarm_sv_lower(g, ops);
                for (int j = 0; j < k; j++) qarm_sv_apply(s, s->re, s->im, &ops[j], qarm_sv_angle(&ops[j], &one));
            }
        }
        out[shot] = reg;
    }
}

/* the amplitude updates qarm_sv_dynamic takes, about: for a refusal above QARM_SV_D_WORK */
static double qarm_sv_dwork(const qarm_dcircuit *c, int shots)
{
    uint32_t pre = qarm_sv_dprefix(c);
    return (double)(1L << (c->qubits < 40 ? c->qubits : 40)) * ((double)pre + (double)shots * (double)(c->gates - pre + 1));
}

/* ---------------------------------------------------------------- time evolution (QEVOLVE, docs/qarm_isa.md 6.6)
 * <init| exp(iHt) O exp(-iHt) |init> for each t of a qarm_evolution, with a bound D0 that holds for every t:
 *   |result - exact| <= D0 (rounding aside); for qDRIFT, |E[result] - exact| <= D0 and se is the standard error.
 * lambda = sum |c_j| and omega = sum |o_j| over the terms that are not the identity: ||H - c|| <= lambda,
 * ||O - c|| <= omega. A state error ||phi~ - phi|| <= d moves <O> by at most omega (2 + d) d.
 *   exact        the Taylor series of exp(-iH dt), 40 terms, lambda dt <= 2: the truncation tau = tail_40(lambda dt)
 *                per segment, d_{j+1} <= (1 + tau) d_j + tau (about 1e-37 per segment)
 *   product      S_p, p = 1 (Lie-Trotter), 2 (Strang), 4, 6 (Suzuki), r steps of t / r:
 *                ||U - S_p(t/r)^r|| <= 2 r tail_p(Upsilon_p lambda |t| / r), tail_p(x) = sum_{n > p} x^n / n!: both
 *                expansions agree to order p, and the order-n coefficient of each is at most (Upsilon_p lambda)^n / n!,
 *                Upsilon_p the sum of the stages' |coefficients| (1, 1, 8u_2 - 1, (8u_2 - 1)(8u_3 - 1)). With
 *                commutator scaling (Childs, Su, Tran, Wiebe, Zhu 2021), for p = 1 also
 *                t^2 / (2r) sum_j ||[sum_{k>j} H_k, H_j]||, and for p = 2 also t^3 / r^2 times
 *                1/12 sum_j ||[sum_{l>j} H_l, [sum_{k>j} H_k, H_j]]|| + 1/24 sum_j ||[H_j, [H_j, sum_{k>j} H_k]]||,
 *                each nested commutator bounded term by term (Pauli terms: 2 |c c'| per anticommuting pair)
 *   qDRIFT       N terms drawn with probability |c_j| / lambda, each exp(-i sgn(c_j) lambda t/N P_j): the average
 *                channel is within 2 lambda^2 t^2 / N e^{2 lambda |t| / N} of U (Campbell 2019); D0 counts it twice,
 *                so that it holds for either normalization of the diamond norm. R sequences: se = their spread / sqrt R */
#define QARM_EV_MAX_K 4096
#define QARM_EV_MAX_TERMS 1000000u
#define QARM_EV_EPS 1e-3                          /* eps = 0 */
#define QARM_EV_SEQUENCES 100                     /* qDRIFT's R when shots = 0 */
#define QARM_EV_TAYLOR 40
#define QARM_EV_MAX_STEPS 1e12
#ifndef QARM_EV_WORK
#define QARM_EV_WORK 2e10                         /* amplitude updates a plan may take */
#endif

typedef struct {
    uint32_t method, order;                       /* QARM_EV_EXACT, _PRODUCT or _QDRIFT; the order of a product */
    uint64_t steps;                               /* r, qDRIFT's N, or the exact segments of the longest chain */
    uint32_t sequences, reserved;                 /* qDRIFT's R */
    double bound, work, ops;                      /* D0; amplitude updates; rotations per step (product) */
    uint64_t seed;                                /* qDRIFT's generator */
    const char *why;                              /* refused: the reason */
} qarm_ev_plan_t;

static int qarm_ev_mask_ok(uint64_t m, uint32_t n) { return n >= 64 || !(m >> n); }

static const char *qarm_ev_check_h(const qarm_hamiltonian *h, uint32_t n, const char *what)
{
    (void)what;
    if (h->terms > QARM_EV_MAX_TERMS) return "more than 1000000 terms";
    if (h->terms && !h->t) return "no terms";
    if (!isfinite(h->constant)) return "a coefficient is not finite";
    for (uint32_t i = 0; i < h->terms; i++) {
        if (!qarm_ev_mask_ok(h->t[i].x | h->t[i].z, n)) return "a Pauli term has a qubit at or above qubits";
        if (!isfinite(h->t[i].c)) return "a coefficient is not finite";
    }
    return 0;
}

/* NULL, or why the table is refused (docs/qarm_isa.md 5.7) */
static const char *qarm_ev_check(const qarm_evolution *e)
{
    const char *why;
    if (!e->h || !e->o) return "a Hamiltonian is missing";
    uint32_t n = e->h->qubits;
    if (n < 1 || n > 64) return "qubits: 1 to 64";
    if (e->o->qubits != n) return "the observable's qubits differ from the generator's";
    if ((why = qarm_ev_check_h(e->h, n, "H")) || (why = qarm_ev_check_h(e->o, n, "O"))) return why;
    if (!qarm_ev_mask_ok(e->init, n)) return "init has a bit at or above qubits";
    if (e->k < 1 || e->k > QARM_EV_MAX_K) return "k: 1 to 4096";
    if (!e->t) return "no times";
    for (uint32_t i = 0; i < e->k; i++)
        if (!isfinite(e->t[i])) return "a time is not finite";
    if (e->method > QARM_EV_QDRIFT) return "unknown method";
    if (e->method == QARM_EV_PRODUCT) {
        if (e->order != 0 && e->order != 1 && e->order != 2 && e->order != 4 && e->order != 6)
            return "order: 1, 2, 4, 6, or 0 for the runtime's choice";
    } else if (e->order) return "order is for product formulas only";
    if (!(e->eps >= 0) || !isfinite(e->eps)) return "eps: finite, 0 or more";
    if (e->reserved) return "reserved must be 0";
    return 0;
}

static double qarm_ev_tail(double x, int p)       /* sum over n > p of x^n / n!, x >= 0 */
{
    double term = 1, sum;
    int n;
    for (n = 1; n <= p + 1; n++) term *= x / n;
    sum = term;
    for (; n < 100000; n++) {
        term *= x / n;
        sum += term;
        if (n > x && term <= sum * 1e-17) break;
    }
    return sum * (1 + 1e-12);                     /* the sum's own rounding, upward */
}

static double qarm_ev_norm(const qarm_hamiltonian *h)
{
    double l = 0;
    for (uint32_t i = 0; i < h->terms; i++)
        if (h->t[i].x || h->t[i].z) l += fabs(h->t[i].c);
    return l;
}

static int qarm_ev_anti(uint64_t x1, uint64_t z1, uint64_t x2, uint64_t z2) { return qarm_sv_odd((x1 & z2) ^ (z1 & x2)); }

/* the second-order commutator sums: c[0] = sum_j ||[S_j, [S_j, H_j]]|| over l, k > j, c[1] = sum_j ||[H_j, [H_j, S_j]]||;
 * infinite above 400 terms (the first is cubic in them) */
static void qarm_ev_comm2(const qarm_hamiltonian *h, double c[2])
{
    c[0] = c[1] = 0;
    if (h->terms > 400) { c[0] = c[1] = INFINITY; return; }
    for (uint32_t j = 0; j < h->terms; j++) {
        const qarm_pauli *a = &h->t[j];
        if (!a->x && !a->z) continue;
        for (uint32_t k = j + 1; k < h->terms; k++) {
            const qarm_pauli *b = &h->t[k];
            if (!qarm_ev_anti(a->x, a->z, b->x, b->z)) continue;
            double ab = 2 * fabs(a->c * b->c);    /* ||[H_k, H_j]||; the product's masks: */
            uint64_t px = a->x ^ b->x, pz = a->z ^ b->z;
            c[1] += 2 * fabs(a->c) * ab;          /* [H_j, [H_j, H_k]]: H_j anticommutes with H_k H_j */
            for (uint32_t l = j + 1; l < h->terms; l++)
                if (qarm_ev_anti(h->t[l].x, h->t[l].z, px, pz)) c[0] += 2 * fabs(h->t[l].c) * ab;
        }
    }
}

static double qarm_ev_comm(const qarm_hamiltonian *h)     /* sum_{j<k} ||[H_j, H_k]||; infinite above 4096 terms */
{
    if (h->terms > 4096) return INFINITY;
    double c = 0;
    for (uint32_t j = 0; j < h->terms; j++)
        for (uint32_t k = j + 1; k < h->terms; k++) {
            const qarm_pauli *a = &h->t[j], *b = &h->t[k];
            if (qarm_sv_odd((a->x & b->z) ^ (a->z & b->x))) c += 2 * fabs(a->c * b->c);
        }
    return c;
}

static double qarm_ev_upsilon(int p)
{
    double u = 1;
    for (int q = 4; q <= p; q += 2) u *= 8 / (4 - pow(4, 1.0 / (q - 1))) - 1;
    return u;
}

static double qarm_ev_obs(double omega, double d)          /* d: the state's error */
{
    if (d >= 2) return 2 * omega;
    double b = omega * (2 + d) * d;
    return b > 2 * omega ? 2 * omega : b;
}

/* comm: p = 1, sum_{j<k} ||[H_j, H_k]||; p = 2, the weighted sum c[0] / 12 + c[1] / 24 */
static double qarm_ev_product_d(double lam, double comm, int p, double t, double r)
{
    t = fabs(t);
    if (lam == 0 || t == 0) return 0;
    double d = 2 * r * qarm_ev_tail(qarm_ev_upsilon(p) * lam * t / r, p);
    if (comm < INFINITY && (p == 1 || p == 2)) {
        double c = (p == 1 ? t * t / (2 * r) : t * t * t / (r * r)) * comm * (1 + 1e-12);
        if (c < d) d = c;
    }
    return d;
}

static double qarm_ev_qdrift_d(double lam, double t, double N)
{
    t = fabs(t);
    if (lam == 0 || t == 0) return 0;
    double x = lam * t / N;
    return 2 * 2 * x * x * N * exp(2 * x) * (1 + 1e-12);   /* twice Campbell's bound */
}

static double qarm_ev_exact_d(double lam, double t, uint64_t *segments)
{
    t = fabs(t);
    if (lam == 0 || t == 0) { *segments = 0; return 0; }
    /* at least one segment: lam * t can underflow to 0 although neither is (1e-300 * 1e-300) */
    double m = fmax(1, ceil(lam * t / 2)), tau = qarm_ev_tail(lam * t / m, QARM_EV_TAYLOR);
    if (m > QARM_EV_MAX_STEPS) { *segments = (uint64_t)QARM_EV_MAX_STEPS; return INFINITY; }
    *segments = (uint64_t)m;
    return expm1(m * log1p(tau)) * (1 + 1e-12);   /* d_m = (1 + tau)^m - 1 */
}

/* the least steps x (1 .. QARM_EV_MAX_STEPS) with bound(x) <= eps: 0 when there is none */
static uint64_t qarm_ev_least(double (*bound)(const double *, double), const double *arg, double eps)
{
    double hi = 1;
    while (bound(arg, hi) > eps) {
        if (hi >= QARM_EV_MAX_STEPS) return 0;
        hi *= 2;
    }
    double lo = hi / 2;                            /* bound(lo) > eps, or lo < 1 */
    if (lo < 1) return 1;
    while (hi - lo > 1) {
        double mid = floor((lo + hi) / 2);
        if (bound(arg, mid) <= eps) hi = mid; else lo = mid;
    }
    return (uint64_t)hi;
}
/* arg: omega, lambda, comm, p, tmax */
static double qarm_ev_pb(const double *a, double r) { return qarm_ev_obs(a[0], qarm_ev_product_d(a[1], a[2], (int)a[3], a[4], r)); }
static double qarm_ev_qb(const double *a, double N) { return qarm_ev_obs(a[0], qarm_ev_qdrift_d(a[1], a[4], N)); }

/* what QEVOLVE runs: 0, or -1 with p->why. exact_ok: the backend evolves exactly (not on a measured backend);
 * limit: the amplitude updates allowed (0: QARM_EV_WORK) */
static int qarm_ev_plan(const qarm_evolution *e, int exact_ok, double limit, qarm_ev_plan_t *p)
{
    const qarm_hamiltonian *h = e->h;
    double N = ldexp(1, (int)h->qubits), lam = qarm_ev_norm(h), omega = qarm_ev_norm(e->o), tmax = 0, tpos = 0,
           tneg = 0, eps = e->eps > 0 ? e->eps : QARM_EV_EPS, L = 0;
    uint32_t method = e->method == QARM_EV_AUTO ? (exact_ok ? QARM_EV_EXACT : QARM_EV_PRODUCT) : e->method;
    memset(p, 0, sizeof *p);
    if (!limit) limit = QARM_EV_WORK;
    for (uint32_t i = 0; i < h->terms; i++) L += h->t[i].x || h->t[i].z;
    for (uint32_t i = 0; i < e->k; i++) {
        double t = e->t[i];
        if (fabs(t) > tmax) tmax = fabs(t);
        if (t > tpos) tpos = t;
        if (-t > tneg) tneg = -t;
    }
    p->method = method;
    if (method == QARM_EV_EXACT) {
        uint64_t m1, m2;
        if (!exact_ok) { p->why = "exact evolution is not available on this backend"; return -1; }
        double d1 = qarm_ev_exact_d(lam, tpos, &m1), d2 = qarm_ev_exact_d(lam, tneg, &m2);
        p->steps = m1 > m2 ? m1 : m2;
        p->bound = qarm_ev_obs(omega, d1 > d2 ? d1 : d2);
        p->work = ((double)(m1 + m2) * QARM_EV_TAYLOR * (L + 1) + e->k * (e->o->terms + 1.0)) * N;
    } else if (method == QARM_EV_PRODUCT) {
        static const int orders[4] = {1, 2, 4, 6};
        static const double mult[7] = {0, 1, 2, 0, 10, 0, 50};   /* rotations per step, per term */
        double comm = qarm_ev_comm(h), c2[2], best = INFINITY;
        qarm_ev_comm2(h, c2);
        for (int i = 0; i < 4; i++) {
            int q = orders[i];
            if (e->order && (int)e->order != q) continue;
            double arg[5] = {omega, lam, q == 1 ? comm : q == 2 ? c2[0] / 12 + c2[1] / 24 : INFINITY, q, tmax};
            uint64_t r = e->steps ? e->steps : qarm_ev_least(qarm_ev_pb, arg, eps);
            if (!r) continue;
            double cost = (double)r * mult[q] * (L > 0 ? L : 1);
            if (cost < best) {
                best = cost;
                p->order = (uint32_t)q;
                p->steps = r;
                p->ops = mult[q] * L;
                p->bound = qarm_ev_pb(arg, (double)r);
            }
        }
        if (!p->steps) { p->why = "no product formula meets eps within 10^12 steps"; return -1; }
        p->work = best * e->k * N;
    } else {
        double arg[5] = {omega, lam, 0, 0, tmax};
        uint64_t n = e->steps ? e->steps : qarm_ev_least(qarm_ev_qb, arg, eps);
        if (!n) { p->why = "qDRIFT cannot meet eps within 10^12 samples"; return -1; }
        p->steps = n;
        p->sequences = e->shots ? e->shots : QARM_EV_SEQUENCES;
        p->bound = qarm_ev_qb(arg, (double)n);
        p->work = (double)n * p->sequences * e->k * N;
    }
    if (p->work > limit) { p->why = "the evolution would take more work than this runtime allows"; return -1; }
    return 0;
}

/* the rotations of S_p(f dt) in order, adjacent equal terms merged: emit(ctx, x, z, angle / dt) */
typedef void (*qarm_ev_emit_fn)(void *ctx, uint64_t x, uint64_t z, double a);
static void qarm_ev_formula(const qarm_hamiltonian *h, int p, double f, qarm_ev_emit_fn emit, void *ctx)
{
    if (p <= 2) {
        for (int half = 0; half < (p == 2 ? 2 : 1); half++)
            for (uint32_t i = 0; i < h->terms; i++) {
                const qarm_pauli *t = &h->t[half ? h->terms - 1 - i : i];
                if (t->x || t->z) emit(ctx, t->x, t->z, (p == 2 ? f / 2 : f) * t->c);
            }
        return;
    }
    double u = 1 / (4 - pow(4, 1.0 / (p - 1))), c[5] = {u, u, 1 - 4 * u, u, u};
    for (int i = 0; i < 5; i++) qarm_ev_formula(h, p - 2, f * c[i], emit, ctx);
}

/* one step of S_p as an ansatz table: Pauli rotations with scale = angle per unit dt, param 0 (theta[0] = dt) */
typedef struct { qarm_op *ops; uint32_t n, cap; int full; } qarm_ev_table;
static inline void qarm_ev_table_add(void *ctx, uint64_t x, uint64_t z, double a)
{
    qarm_ev_table *t = (qarm_ev_table *)ctx;
    if (t->n && t->ops[t->n - 1].x == x && t->ops[t->n - 1].z == z) { t->ops[t->n - 1].scale += a; return; }
    if (t->n == t->cap) { t->full = 1; return; }
    qarm_op o = {QARM_PAULI_ROT, 0, 0, 0, 0, a, x, z};
    t->ops[t->n++] = o;
}
/* r steps of S_p into ops; the number of operations, -1 when cap is too small */
static inline long qarm_ev_steps_table(const qarm_hamiltonian *h, int p, uint64_t r, qarm_op *ops, uint32_t cap)
{
    qarm_ev_table t = {ops, 0, cap, 0};
    for (uint64_t i = 0; i < r && !t.full; i++) qarm_ev_formula(h, p, 1, qarm_ev_table_add, &t);
    return t.full ? -1 : (long)t.n;
}

static uint64_t qarm_ev_next(uint64_t *st);
/* one qDRIFT sequence as an ansatz table: n terms drawn with probability |c_j| / lambda, each a Pauli rotation with
 * scale sgn(c_j) lambda, param 0 (theta[0] = t / n), adjacent equal terms merged; for a measured backend, where
 * each sequence is one circuit for all the times. The number of operations, or -1 when cap is too small */
static inline long qarm_ev_qdrift_table(const qarm_hamiltonian *h, uint64_t n, uint64_t *seed, qarm_op *ops, uint32_t cap)
{
    double lam = qarm_ev_norm(h), *cum = (double *)malloc(sizeof *cum * (h->terms + 1));
    uint32_t *idx = (uint32_t *)malloc(sizeof *idx * (h->terms + 1)), L = 0;
    qarm_ev_table t = {ops, 0, cap, 0};
    if (!cum || !idx) { free(cum); free(idx); return -1; }
    for (uint32_t i = 0; i < h->terms; i++)
        if ((h->t[i].x || h->t[i].z) && h->t[i].c != 0) {
            cum[L] = (L ? cum[L - 1] : 0) + fabs(h->t[i].c);
            idx[L++] = i;
        }
    for (uint64_t s = 0; L && s < n && !t.full; s++) {
        double u = (double)(qarm_ev_next(seed) >> 11) / 9007199254740992.0 * cum[L - 1];
        uint32_t lo = 0, hi = L - 1;
        while (lo < hi) { uint32_t mid = (lo + hi) / 2; if (u < cum[mid]) hi = mid; else lo = mid + 1; }
        const qarm_pauli *p = &h->t[idx[lo]];
        qarm_ev_table_add(&t, p->x, p->z, p->c > 0 ? lam : -lam);
    }
    free(cum);
    free(idx);
    return t.full ? -1 : (long)t.n;
}

/* on the state vector: one pending rotation, merged with an equal neighbour */
typedef struct { qarm_sv *s; uint64_t x, z; double a, dt; int have; } qarm_ev_run;
static void qarm_ev_flush(qarm_ev_run *w)
{
    if (w->have && w->a != 0) qarm_sv_pauli_rot(w->s, w->s->re, w->s->im, w->x, w->z, w->a);
    w->have = 0;
}
static void qarm_ev_run_add(void *ctx, uint64_t x, uint64_t z, double a)
{
    qarm_ev_run *w = (qarm_ev_run *)ctx;
    if (w->have && w->x == x && w->z == z) { w->a += a * w->dt; return; }
    qarm_ev_flush(w);
    w->x = x; w->z = z; w->a = a * w->dt; w->have = 1;
}

static void qarm_ev_basis(qarm_sv *s, uint64_t init)
{
    long N = 1L << s->n;
    for (long b = 0; b < N; b++) s->re[b] = s->im[b] = 0;
    s->re[init] = 1;
}

/* exp(-i (H - c) T) on (re, im): segments of the Taylor series; tr, ti, lr, li are scratch */
static void qarm_ev_taylor(qarm_sv *s, const qarm_hamiltonian *h, double lam, double T)
{
    long N = 1L << s->n;
    if (lam == 0 || T == 0) return;
    double m = fmax(1, ceil(lam * fabs(T) / 2)), dt = T / m;
    for (double seg = 0; seg < m; seg++) {
        for (long b = 0; b < N; b++) { s->tr[b] = s->re[b]; s->ti[b] = s->im[b]; }
        for (int n = 1; n <= QARM_EV_TAYLOR; n++) {
            qarm_sv_hpsi(s, h);                    /* (lr, li) = (H - c) term */
            double f = dt / n;
            {   long b;
            QARM_SV_PAR(N)
            for (b = 0; b < N; b++) {         /* term = -i f (lr + i li) */
                s->re[b] = f * s->li[b];
                s->im[b] = -f * s->lr[b];
                s->tr[b] += s->re[b];
                s->ti[b] += s->im[b];
            }
            }
        }
        for (long b = 0; b < N; b++) { s->re[b] = s->tr[b]; s->im[b] = s->ti[b]; }
    }
}

typedef struct { double t; uint32_t i; } qarm_ev_time;
static int qarm_ev_cmp_time(const void *a, const void *b)
{
    double x = ((const qarm_ev_time *)a)->t, y = ((const qarm_ev_time *)b)->t;
    return x < y ? -1 : x > y;
}

static uint64_t qarm_ev_next(uint64_t *st)       /* splitmix64 */
{
    uint64_t z = (*st += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}

/* runs the plan: out[i] = <O(t_i)>, *se = the largest standard error (qDRIFT), 0 otherwise. out may be e->t.
 * 0, or -1 (no memory) */
static int qarm_sv_evolve(qarm_sv *s, const qarm_evolution *e, const qarm_ev_plan_t *p, double *out, double *se)
{
    const qarm_hamiltonian *h = e->h, *o = e->o;
    uint32_t k = e->k;
    qarm_ev_time *ts = (qarm_ev_time *)malloc(sizeof *ts * k);
    if (!ts) return -1;
    for (uint32_t i = 0; i < k; i++) { ts[i].t = e->t[i]; ts[i].i = i; }   /* every input read before any output */
    *se = 0;
    if (p->method == QARM_EV_EXACT) {
        double lam = qarm_ev_norm(h);
        qsort(ts, k, sizeof *ts, qarm_ev_cmp_time);
        for (int dir = 0; dir < 2; dir++) {      /* t >= 0 upward from 0, then t < 0 downward */
            double cur = 0;
            qarm_ev_basis(s, e->init);
            for (uint32_t j = 0; j < k; j++) {
                const qarm_ev_time *x = &ts[dir ? k - 1 - j : j];
                if (dir ? x->t >= 0 : x->t < 0) continue;
                qarm_ev_taylor(s, h, lam, x->t - cur);
                cur = x->t;
                out[x->i] = qarm_sv_energy(s, o);
            }
        }
    } else if (p->method == QARM_EV_PRODUCT) {
        for (uint32_t j = 0; j < k; j++) {
            qarm_ev_run w = {s, 0, 0, 0, ts[j].t / (double)p->steps, 0};
            qarm_ev_basis(s, e->init);
            if (ts[j].t != 0)
                for (uint64_t r = 0; r < p->steps; r++) qarm_ev_formula(h, (int)p->order, 1, qarm_ev_run_add, &w);
            qarm_ev_flush(&w);
            out[ts[j].i] = qarm_sv_energy(s, o);
        }
    } else {
        double lam = qarm_ev_norm(h), *cum = (double *)malloc(sizeof *cum * (h->terms + 1));
        uint32_t *idx = (uint32_t *)malloc(sizeof *idx * (h->terms + 1)), L = 0;
        uint64_t st = p->seed;
        if (!cum || !idx) { free(cum); free(idx); free(ts); return -1; }
        for (uint32_t i = 0; i < h->terms; i++)
            if ((h->t[i].x || h->t[i].z) && h->t[i].c != 0) {
                cum[L] = (L ? cum[L - 1] : 0) + fabs(h->t[i].c);
                idx[L++] = i;
            }
        for (uint32_t j = 0; j < k; j++) {
            double mean = 0, m2 = 0, tau = lam * ts[j].t / (double)p->steps;
            for (uint32_t q = 0; q < p->sequences; q++) {
                qarm_ev_run w = {s, 0, 0, 0, 1, 0};
                qarm_ev_basis(s, e->init);
                for (uint64_t n = 0; L && ts[j].t != 0 && n < p->steps; n++) {
                    double u = (double)(qarm_ev_next(&st) >> 11) / 9007199254740992.0 * cum[L - 1];
                    uint32_t lo = 0, hi = L - 1;
                    while (lo < hi) { uint32_t mid = (lo + hi) / 2; if (u < cum[mid]) hi = mid; else lo = mid + 1; }
                    const qarm_pauli *t = &h->t[idx[lo]];
                    qarm_ev_run_add(&w, t->x, t->z, t->c > 0 ? tau : -tau);
                }
                qarm_ev_flush(&w);
                double v = qarm_sv_energy(s, o), d = v - mean;
                mean += d / (q + 1);
                m2 += d * (v - mean);
            }
            out[ts[j].i] = mean;
            if (p->sequences > 1) {
                double sd = sqrt(m2 / (p->sequences - 1) / p->sequences);
                if (sd > *se) *se = sd;
            }
        }
        free(cum);
        free(idx);
    }
    free(ts);
    return 0;
}

/* ---------------------------------------------------------------- open systems (QLINDBLAD, docs/qarm_isa.md 6.7)
 * d rho/dt = L rho = -i [H, rho] + sum_k gamma_k (P_k rho P_k - rho), Tr(O rho(t)) for times t >= 0.
 * In the diamond norm ||-i[cP, .]|| <= 2|c| and ||gamma (P . P - .)|| <= 2 gamma, so ||L|| <= Lambda = 2 lambda
 * + 2 Gamma (Gamma = sum gamma_k), and every e^{sL_j} with s >= 0 is a channel: a contraction. Then:
 *   exact       the Taylor series of e^{dt L} on the density matrix (at most QARM_LB_DM_QUBITS qubits), as for
 *               QEVOLVE: d_m = (1 + tau)^m - 1, tau = tail_40(Lambda dt)
 *   product     Lie-Trotter (1) or Strang (2) over the generators, the unitary ones first: r steps give
 *               ||e^{tL} - S_p(t/r)^r|| <= 2 r tail_p(Lambda t / r), and for p = 1 also t^2/(2r) sum over the
 *               pairs that do not commute of 2 ||A|| ||B|| (H terms that anticommute; an H term and a jump that
 *               anticommute; jumps always commute). Orders 4 and 6 have negative stages, which are not channels.
 *               On the density matrix, or, above QARM_LB_DM_QUBITS, by trajectories on the state vector: each jump
 *               factor e^{x D[P]} = (1 - q) id + q P . P, q = (1 - e^{-2x}) / 2, applies P with probability q, so
 *               the mean over R trajectories is unbiased for S_p's <O>, and se is its standard error.
 * |Tr(O' (rho~ - rho))| <= omega ||rho~ - rho||_1 <= omega d: D0 = omega d (at most 2 omega); every term of the
 * series and every factor keeps the trace, so O's identity part adds no error. */
#ifndef QARM_LB_DM_QUBITS
#define QARM_LB_DM_QUBITS 10                     /* the density matrix: 4^n complex entries, eight arrays */
#endif
#define QARM_LB_TRAJECTORIES 100                 /* R when shots = 0 */

static const char *qarm_lb_check(const qarm_lindblad *l)
{
    const qarm_evolution *e = &l->e;
    const char *why = qarm_ev_check(e);
    if (why) return why;
    if (!l->jumps) return "no jump operators";
    if (l->jumps->qubits != e->h->qubits) return "the jump operators' qubits differ from the generator's";
    if ((why = qarm_ev_check_h(l->jumps, e->h->qubits, "jumps"))) return why;
    if (l->jumps->constant != 0) return "the jump operators' constant must be 0";
    for (uint32_t i = 0; i < l->jumps->terms; i++)
        if (!(l->jumps->t[i].c >= 0)) return "a rate is negative";
    if (e->method == QARM_EV_QDRIFT) return "qDRIFT is for closed systems (QEVOLVE)";
    if (e->method == QARM_EV_PRODUCT && e->order > 2) return "orders 4 and 6 are not channels: order 1, 2 or 0";
    for (uint32_t i = 0; i < e->k; i++)
        if (e->t[i] < 0) return "a time is negative: open systems evolve forward";
    return 0;
}

static double qarm_lb_rates(const qarm_hamiltonian *j)
{
    double g = 0;
    for (uint32_t i = 0; i < j->terms; i++)
        if (j->t[i].x || j->t[i].z) g += j->t[i].c;
    return g;
}

/* sum over the generator pairs that do not commute of 2 ||A|| ||B||; infinite above 4096 generators */
static double qarm_lb_comm(const qarm_hamiltonian *h, const qarm_hamiltonian *j)
{
    if (h->terms + j->terms > 4096) return INFINITY;
    double c = 0;
    for (uint32_t a = 0; a < h->terms; a++) {
        const qarm_pauli *p = &h->t[a];
        for (uint32_t b = a + 1; b < h->terms; b++)
            if (qarm_ev_anti(p->x, p->z, h->t[b].x, h->t[b].z)) c += 2 * (2 * fabs(p->c)) * (2 * fabs(h->t[b].c));
        for (uint32_t b = 0; b < j->terms; b++)
            if (qarm_ev_anti(p->x, p->z, j->t[b].x, j->t[b].z)) c += 2 * (2 * fabs(p->c)) * (2 * j->t[b].c);
    }
    return c;
}

static double qarm_lb_product_d(double Lam, double comm, int p, double t, double r)
{
    if (Lam == 0 || t == 0) return 0;
    double d = 2 * r * qarm_ev_tail(Lam * t / r, p);
    if (p == 1 && comm < INFINITY) {
        double c = t * t / (2 * r) * comm * (1 + 1e-12);
        if (c < d) d = c;
    }
    return d;
}
/* arg: omega, Lambda, comm, p, tmax */
static double qarm_lb_pb(const double *a, double r)
{
    double d = qarm_lb_product_d(a[1], a[2], (int)a[3], a[4], r);
    return d >= 2 ? 2 * a[0] : a[0] * d;
}

typedef struct {
    uint32_t method, order;                       /* QARM_EV_EXACT or _PRODUCT; 1 or 2 */
    uint64_t steps;                               /* r, or the exact segments to the latest time */
    uint32_t trajectories, dm;                    /* R (0 on the density matrix); dm: on the density matrix */
    double bound, work;
    uint64_t seed;
    const char *why;
} qarm_lb_plan_t;

/* what QLINDBLAD runs: 0, or -1 with p->why. sim: a simulator (the density matrix, trajectories) */
static int qarm_lb_plan(const qarm_lindblad *l, int sim, double limit, qarm_lb_plan_t *p)
{
    const qarm_evolution *e = &l->e;
    const qarm_hamiltonian *h = e->h, *j = l->jumps;
    uint32_t n = h->qubits;
    double N = ldexp(1, (int)n), lam = qarm_ev_norm(h), gam = qarm_lb_rates(j), Lam = 2 * lam + 2 * gam,
           omega = qarm_ev_norm(e->o), tmax = 0, eps = e->eps > 0 ? e->eps : QARM_EV_EPS, G = 0;
    memset(p, 0, sizeof *p);
    if (!limit) limit = QARM_EV_WORK;
    if (!sim) { p->why = "QLINDBLAD runs on a simulator in this runtime"; return -1; }
    for (uint32_t i = 0; i < h->terms; i++) G += h->t[i].x || h->t[i].z;
    for (uint32_t i = 0; i < j->terms; i++) G += j->t[i].x || j->t[i].z;
    for (uint32_t i = 0; i < e->k; i++) if (e->t[i] > tmax) tmax = e->t[i];
    p->dm = n <= QARM_LB_DM_QUBITS;
    p->method = e->method == QARM_EV_AUTO ? (p->dm ? QARM_EV_EXACT : QARM_EV_PRODUCT) : e->method;
    if (p->method == QARM_EV_EXACT) {
        if (!p->dm) { p->why = "exact open-system evolution needs the density matrix: at most 10 qubits"; return -1; }
        double m = Lam * tmax > 0 ? ceil(Lam * tmax / 2) : 0;
        if (m > QARM_EV_MAX_STEPS) { p->why = "the evolution would take more work than this runtime allows"; return -1; }
        double d = m ? expm1(m * log1p(qarm_ev_tail(Lam * tmax / m, QARM_EV_TAYLOR))) * (1 + 1e-12) : 0;
        p->steps = (uint64_t)m;
        p->bound = d >= 2 ? 2 * omega : omega * d;
        p->work = (m * QARM_EV_TAYLOR * (G + 1) * 2 + e->k * (e->o->terms + 1.0)) * N * N;
    } else {
        double comm = qarm_lb_comm(h, j), best = INFINITY;
        for (int q = 1; q <= 2; q++) {
            if (e->order && (int)e->order != q) continue;
            double arg[5] = {omega, Lam, q == 1 ? comm : INFINITY, q, tmax};
            uint64_t r = e->steps ? e->steps : qarm_ev_least(qarm_lb_pb, arg, eps);
            if (!r) continue;
            double cost = (double)r * q * (G > 0 ? G : 1);
            if (cost < best) { best = cost; p->order = (uint32_t)q; p->steps = r; p->bound = qarm_lb_pb(arg, (double)r); }
        }
        if (!p->steps) { p->why = "no product formula meets eps within 10^12 steps"; return -1; }
        if (!p->dm) p->trajectories = e->shots ? e->shots : QARM_LB_TRAJECTORIES;
        p->work = best * e->k * (p->dm ? 4 * N * N : p->trajectories * N);
    }
    if (p->work > limit) { p->why = "the evolution would take more work than this runtime allows"; return -1; }
    return 0;
}

/* the density matrix: rho[u * N + v], and scratch */
typedef struct { int n; double *re, *im, *br, *bi, *ar, *ai, *tr, *ti; } qarm_dm;

static double qarm_lb_ik_re(int k) { return k == 0 ? 1 : k == 2 ? -1 : 0; }   /* i^k */
static double qarm_lb_ik_im(int k) { return k == 1 ? 1 : k == 3 ? -1 : 0; }

/* (br, bi) += f * (-i)(c P T - T c P) + g * (P T P - T), for T = (tr, ti) */
static void qarm_dm_gen(qarm_dm *m, const double *tr, const double *ti, double *br, double *bi, uint64_t x, uint64_t z,
                        double c, double g)
{
    long N = 1L << m->n;
    int k = qarm_sv_popcount(x & z) & 3;
    double kr = qarm_lb_ik_re(k), ki = qarm_lb_ik_im(k), pp = (k & 1) ? -1 : 1;    /* i^k, (i^k)^2 */
    {   long u;
    QARM_SV_PAR(N * N)
    for (u = 0; u < N; u++) {
        double su = qarm_sv_odd((uint64_t)(u ^ x) & z) ? -1 : 1;
        for (long v = 0; v < N; v++) {
            double sv = qarm_sv_odd((uint64_t)v & z) ? -1 : 1;
            long uv = u * N + v, a = (u ^ (long)x) * N + v, b = u * N + (v ^ (long)x), ab = (u ^ (long)x) * N + (v ^ (long)x);
            if (c != 0) {
                /* P T [u][v] = i^k su T[u^x][v]; T P [u][v] = i^k sv T[u][v^x]; d = P T - T P */
                double dr = su * tr[a] - sv * tr[b], di = su * ti[a] - sv * ti[b];
                double er = kr * dr - ki * di, ei = kr * di + ki * dr;          /* i^k d */
                br[uv] += c * ei;                                                /* -i c (er + i ei) */
                bi[uv] -= c * er;
            }
            if (g != 0) {
                double w = pp * su * sv;                                         /* P T P [u][v] = w T[u^x][v^x] */
                br[uv] += g * (w * tr[ab] - tr[uv]);
                bi[uv] += g * (w * ti[ab] - ti[uv]);
            }
        }
    }
    }
}

static void qarm_dm_basis(qarm_dm *m, uint64_t init)
{
    long N = 1L << m->n;
    memset(m->re, 0, sizeof(double) * N * N);
    memset(m->im, 0, sizeof(double) * N * N);
    m->re[init * N + init] = 1;
}

static double qarm_dm_expect(qarm_dm *m, const qarm_hamiltonian *o)
{
    long N = 1L << m->n;
    double v = 0, tr = 0;
    for (long u = 0; u < N; u++) tr += m->re[u * N + u];
    for (uint32_t i = 0; i < o->terms; i++) {
        const qarm_pauli *p = &o->t[i];
        int k = qarm_sv_popcount(p->x & p->z) & 3;
        double kr = qarm_lb_ik_re(k), ki = qarm_lb_ik_im(k), s = 0;
        for (long u = 0; u < N; u++) {                 /* Tr(P rho) = sum_u i^k s(u^x) rho[u^x][u] */
            long w = u ^ (long)p->x;
            double su = qarm_sv_odd((uint64_t)w & p->z) ? -1 : 1;
            s += su * (kr * m->re[w * N + u] - ki * m->im[w * N + u]);
        }
        v += p->c * s;
    }
    return v + o->constant * tr;
}

/* rho <- e^{-iaP} rho e^{iaP} (jump = 0), or (1 - q) rho + q P rho P with q = (1 - e^{-2a}) / 2 (jump = 1) */
static void qarm_dm_factor(qarm_dm *m, int jump, uint64_t x, uint64_t z, double a)
{
    long N = 1L << m->n, NN = N * N;
    if (a == 0) return;
    memset(m->br, 0, sizeof(double) * NN);
    memset(m->bi, 0, sizeof(double) * NN);
    if (jump) {
        double q = -expm1(-2 * a) / 2;                 /* B = q (P rho P - rho); rho += B */
        qarm_dm_gen(m, m->re, m->im, m->br, m->bi, x, z, 0, q);
    } else {
        /* U rho U^dag = rho + s c (-i)[P, rho] + s^2 (P rho P - rho) */
        double sn = sin(a), cs = cos(a);
        qarm_dm_gen(m, m->re, m->im, m->br, m->bi, x, z, sn * cs, sn * sn);
    }
    for (long i = 0; i < NN; i++) { m->re[i] += m->br[i]; m->im[i] += m->bi[i]; }
}

/* the generators of S_p(f dt) in order: H's terms then the jumps, Strang's halves palindromic */
typedef void (*qarm_lb_emit_fn)(void *ctx, int jump, uint64_t x, uint64_t z, double a);
static void qarm_lb_formula(const qarm_hamiltonian *h, const qarm_hamiltonian *j, int p, double dt, qarm_lb_emit_fn emit, void *ctx)
{
    double f = p == 2 ? dt / 2 : dt;
    for (uint32_t i = 0; i < h->terms; i++) if (h->t[i].x || h->t[i].z) emit(ctx, 0, h->t[i].x, h->t[i].z, f * h->t[i].c);
    for (uint32_t i = 0; i < j->terms; i++) if (j->t[i].x || j->t[i].z) emit(ctx, 1, j->t[i].x, j->t[i].z, f * j->t[i].c);
    if (p != 2) return;
    for (uint32_t i = j->terms; i-- > 0;) if (j->t[i].x || j->t[i].z) emit(ctx, 1, j->t[i].x, j->t[i].z, f * j->t[i].c);
    for (uint32_t i = h->terms; i-- > 0;) if (h->t[i].x || h->t[i].z) emit(ctx, 0, h->t[i].x, h->t[i].z, f * h->t[i].c);
}
static void qarm_lb_dm_emit(void *ctx, int jump, uint64_t x, uint64_t z, double a) { qarm_dm_factor((qarm_dm *)ctx, jump, x, z, a); }

typedef struct { qarm_sv *s; uint64_t *st; } qarm_lb_traj;
static void qarm_lb_sv_emit(void *ctx, int jump, uint64_t x, uint64_t z, double a)
{
    qarm_lb_traj *w = (qarm_lb_traj *)ctx;
    if (!jump) { if (a != 0) qarm_sv_pauli_rot(w->s, w->s->re, w->s->im, x, z, a); return; }
    double q = -expm1(-2 * a) / 2;
    if ((double)(qarm_ev_next(w->st) >> 11) / 9007199254740992.0 < q)
        qarm_sv_pauli_rot(w->s, w->s->re, w->s->im, x, z, 1.5707963267948966);   /* -i P: P up to a phase */
}

/* runs the plan: out[i] = Tr(O rho(t_i)); *se: the trajectories' largest standard error, else 0. dm (density
 * matrix) or s (trajectories) as the plan says. out may be the times. 0, or -1 (no memory) */
static int qarm_lb_run(qarm_dm *dm, qarm_sv *s, const qarm_lindblad *l, const qarm_lb_plan_t *p, double *out, double *se)
{
    const qarm_evolution *e = &l->e;
    const qarm_hamiltonian *h = e->h, *j = l->jumps;
    uint32_t k = e->k;
    qarm_ev_time *ts = (qarm_ev_time *)malloc(sizeof *ts * k);
    if (!ts) return -1;
    for (uint32_t i = 0; i < k; i++) { ts[i].t = e->t[i]; ts[i].i = i; }
    *se = 0;
    if (p->method == QARM_EV_EXACT) {
        long N = 1L << dm->n, NN = N * N;
        double Lam = 2 * qarm_ev_norm(h) + 2 * qarm_lb_rates(j), cur = 0;
        qsort(ts, k, sizeof *ts, qarm_ev_cmp_time);
        qarm_dm_basis(dm, e->init);
        for (uint32_t q = 0; q < k; q++) {
            double T = ts[q].t - cur;
            if (Lam > 0 && T > 0) {
                double m = fmax(1, ceil(Lam * T / 2)), dt = T / m;
                for (double seg = 0; seg < m; seg++) {
                    memcpy(dm->ar, dm->re, sizeof(double) * NN); memcpy(dm->ai, dm->im, sizeof(double) * NN);
                    memcpy(dm->tr, dm->re, sizeof(double) * NN); memcpy(dm->ti, dm->im, sizeof(double) * NN);
                    for (int n = 1; n <= QARM_EV_TAYLOR; n++) {
                        memset(dm->br, 0, sizeof(double) * NN); memset(dm->bi, 0, sizeof(double) * NN);
                        for (uint32_t i = 0; i < h->terms; i++)
                            if (h->t[i].x || h->t[i].z) qarm_dm_gen(dm, dm->tr, dm->ti, dm->br, dm->bi, h->t[i].x, h->t[i].z, h->t[i].c, 0);
                        for (uint32_t i = 0; i < j->terms; i++)
                            if (j->t[i].x || j->t[i].z) qarm_dm_gen(dm, dm->tr, dm->ti, dm->br, dm->bi, j->t[i].x, j->t[i].z, 0, j->t[i].c);
                        double f = dt / n;
                        for (long i = 0; i < NN; i++) {
                            dm->tr[i] = f * dm->br[i]; dm->ti[i] = f * dm->bi[i];
                            dm->ar[i] += dm->tr[i]; dm->ai[i] += dm->ti[i];
                        }
                    }
                    memcpy(dm->re, dm->ar, sizeof(double) * NN); memcpy(dm->im, dm->ai, sizeof(double) * NN);
                }
            }
            cur = ts[q].t;
            out[ts[q].i] = qarm_dm_expect(dm, e->o);
        }
    } else if (p->dm) {
        for (uint32_t q = 0; q < k; q++) {
            qarm_dm_basis(dm, e->init);
            if (ts[q].t > 0)
                for (uint64_t r = 0; r < p->steps; r++)
                    qarm_lb_formula(h, j, (int)p->order, ts[q].t / (double)p->steps, qarm_lb_dm_emit, dm);
            out[ts[q].i] = qarm_dm_expect(dm, e->o);
        }
    } else {
        uint64_t st = p->seed;
        qarm_lb_traj w = {s, &st};
        for (uint32_t q = 0; q < k; q++) {
            double mean = 0, m2 = 0;
            for (uint32_t c = 0; c < p->trajectories; c++) {
                qarm_ev_basis(s, e->init);
                if (ts[q].t > 0)
                    for (uint64_t r = 0; r < p->steps; r++)
                        qarm_lb_formula(h, j, (int)p->order, ts[q].t / (double)p->steps, qarm_lb_sv_emit, &w);
                double v = qarm_sv_energy(s, e->o), d = v - mean;
                mean += d / (c + 1);
                m2 += d * (v - mean);
            }
            out[ts[q].i] = mean;
            if (p->trajectories > 1) {
                double sd = sqrt(m2 / (p->trajectories - 1) / p->trajectories);
                if (sd > *se) *se = sd;
            }
        }
    }
    free(ts);
    return 0;
}

/* a density matrix or a state vector for the plan, in one allocation: free(*mem) after */
static int qarm_lb_alloc(const qarm_lindblad *l, const qarm_lb_plan_t *p, qarm_dm *dm, qarm_sv *s, double **mem)
{
    int n = (int)l->e.h->qubits;
    size_t N = (size_t)1 << n, cells = p->dm ? 8 * N * N : 6 * N;
    double *b = (double *)malloc(sizeof *b * cells);
    *mem = b;
    if (!b) return -1;
    if (p->dm) {
        size_t NN = N * N;
        qarm_dm d = {n, b, b + NN, b + 2 * NN, b + 3 * NN, b + 4 * NN, b + 5 * NN, b + 6 * NN, b + 7 * NN};
        *dm = d;
    } else {
        qarm_sv v = {n, b, b + N, b + 2 * N, b + 3 * N, b + 4 * N, b + 5 * N};
        *s = v;
    }
    return 0;
}
#endif
