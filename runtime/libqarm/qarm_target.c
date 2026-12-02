/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: a quantum device as a compilation target, for the backends that send circuits to hardware (ibm, qdmi).
 *
 * A target is the device's coupling graph with its errors (readout per qubit, two-qubit gate per coupler) and its
 * native gates: CZ or CX, and one-qubit rotations rz with sx, ry or rx. A circuit is placed on it, routed, its
 * two-qubit blocks rewritten with the fewest two-qubit gates (qarm_resynth.c), and written as OpenQASM 3 on physical
 * qubits ($k) or OpenQASM 2 on one register q[nq]. The backend fills the graph (qt_alloc, qt_couple,
 * qt_coupler_error, ro[]) and calls qt_finish. */
#include "qarm_internal.h"
#include "qarm_isa.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#define FAILED 0.5                                   /* a readout or gate error from which a qubit or coupler is unused */

typedef struct { double r, i; } cx;
static cx cmul(cx a, cx b) { return (cx){a.r * b.r - a.i * b.i, a.r * b.i + a.i * b.r}; }
static double cabs_(cx a) { return hypot(a.r, a.i); }
static double carg_(cx a) { return atan2(a.i, a.r); }
typedef struct { cx m[4]; } mat;                          /* [[m0, m1], [m2, m3]] */

static mat mmul(mat a, mat b)
{
    mat r;
    for (int i = 0; i < 2; i++)
        for (int j = 0; j < 2; j++) {
            cx s = cmul(a.m[2 * i], b.m[j]), t = cmul(a.m[2 * i + 1], b.m[2 + j]);
            r.m[2 * i + j] = (cx){s.r + t.r, s.i + t.i};
        }
    return r;
}

static mat gate_matrix(int kind, double a)
{
    const double h = 0.70710678118654752440;
    double c = cos(a / 2), s = sin(a / 2);
    switch (kind) {
    case G_X: return (mat){{{0, 0}, {1, 0}, {1, 0}, {0, 0}}};
    case G_H: return (mat){{{h, 0}, {h, 0}, {h, 0}, {-h, 0}}};
    case G_S: return (mat){{{1, 0}, {0, 0}, {0, 0}, {0, 1}}};
    case G_SDG: return (mat){{{1, 0}, {0, 0}, {0, 0}, {0, -1}}};
    case G_SX: return (mat){{{.5, .5}, {.5, -.5}, {.5, -.5}, {.5, .5}}};
    case G_RY: return (mat){{{c, 0}, {-s, 0}, {s, 0}, {c, 0}}};
    default: return (mat){{{c, -s}, {0, 0}, {0, 0}, {c, s}}};    /* G_RZ */
    }
}

static double wrap(double a)
{
    a = fmod(a, 2 * M_PI);
    if (a > M_PI) a -= 2 * M_PI;
    if (a <= -M_PI) a += 2 * M_PI;
    return a;
}


static void put_q(qbuf *o, const qtarget *t, int p)
{
    if (t->qasm2) qb_printf(o, "q[%d]", p);
    else qb_printf(o, "$%d", t->label ? t->label[p] : p);
}

static void rot(qbuf *o, const qtarget *t, const char *g, double a, int p)
{
    if (fabs(a) <= 1e-10) return;
    qb_printf(o, "%s(%.17g) ", g, a);
    put_q(o, t, p);
    qb_printf(o, ";\n");
}

static void emit_2q(qbuf *o, const qtarget *t, int a, int b)
{
    qb_printf(o, "%s ", t->twoq == G_CX ? "cx" : "cz");
    put_q(o, t, a);
    qb_printf(o, ", ");
    put_q(o, t, b);
    qb_printf(o, ";\n");
}

/* a one-qubit unitary in the target's rotations. U = U3(theta, phi, lambda) up to phase, that is
 *   rz(lambda) ry(theta) rz(phi)                    in time order (ZYZ);
 *   rz(lambda) sx rz(theta + pi) sx rz(phi + pi)    (ZSX, IBM);
 *   rz(lambda - pi/2) rx(theta) rz(phi + pi/2)      (ZXZ: ry(t) = rz(pi/2) rx(t) rz(-pi/2)) */
static void emit_1q(qbuf *o, const qtarget *t, mat u, int phys)
{
    double a00 = cabs_(u.m[0]), a10 = cabs_(u.m[2]);
    double theta = 2 * atan2(a10, a00), phi, lam;
    if (a10 < 1e-10) {                                        /* diagonal: one rz */
        rot(o, t, "rz", wrap(carg_(u.m[3]) - carg_(u.m[0])), phys);
        return;
    }
    if (a00 < 1e-10) { lam = 0; phi = carg_(u.m[2]) - carg_((cx){-u.m[1].r, -u.m[1].i}); }
    else {
        double g = carg_(u.m[0]);
        phi = carg_(u.m[2]) - g;
        lam = carg_((cx){-u.m[1].r, -u.m[1].i}) - g;
    }
    if (t->euler == QT_ZYZ) {
        rot(o, t, "rz", wrap(lam), phys);
        qb_printf(o, "ry(%.17g) ", theta); put_q(o, t, phys); qb_printf(o, ";\n");
        rot(o, t, "rz", wrap(phi), phys);
    } else if (t->euler == QT_ZXZ) {
        rot(o, t, "rz", wrap(lam - M_PI / 2), phys);
        qb_printf(o, "rx(%.17g) ", theta); put_q(o, t, phys); qb_printf(o, ";\n");
        rot(o, t, "rz", wrap(phi + M_PI / 2), phys);
    } else {
        rot(o, t, "rz", wrap(lam), phys);
        qb_printf(o, "sx "); put_q(o, t, phys); qb_printf(o, ";\n");
        rot(o, t, "rz", wrap(theta + M_PI), phys);
        qb_printf(o, "sx "); put_q(o, t, phys); qb_printf(o, ";\n");
        rot(o, t, "rz", wrap(phi + M_PI), phys);
    }
}

/* does the circuit measure, reset or condition anything before its end (a dynamic circuit) */
static int t_dynamic(const qcirc *c)
{
    if (c->clbits) return 1;
    for (int i = 0; i < c->n; i++)
        if (c->g[i].cond || c->g[i].kind == G_RESET || c->g[i].kind == G_PARITY) return 1;
    return 0;
}

/* ---- the graph ---- */
int qt_alloc(qtarget *t, int nq, int n)
{
    memset(t, 0, sizeof *t);
    t->nq = nq;
    t->n = n;
    t->twoq = G_CZ;
    t->deg = calloc((size_t)nq, sizeof *t->deg);
    t->cap = calloc((size_t)nq, sizeof *t->cap);
    t->adj = calloc((size_t)nq, sizeof *t->adj);
    t->edge = calloc((size_t)nq, sizeof *t->edge);
    t->ro = malloc(sizeof *t->ro * (size_t)nq);
    if (!t->deg || !t->cap || !t->adj || !t->edge || !t->ro) return 0;
    for (int q = 0; q < nq; q++) t->ro[q] = 0.05;           /* unknown */
    return 1;
}

static void half_edge(qtarget *t, int a, int c, double e)
{
    for (int k = 0; k < t->deg[a]; k++) if (t->adj[a][k] == c) return;
    if (t->deg[a] == t->cap[a]) {
        int cap = t->cap[a] ? 2 * t->cap[a] : 4;
        t->adj[a] = realloc(t->adj[a], sizeof(int) * (size_t)cap);
        t->edge[a] = realloc(t->edge[a], sizeof(double) * (size_t)cap);
        t->cap[a] = cap;
    }
    t->adj[a][t->deg[a]] = c;
    t->edge[a][t->deg[a]++] = e;
}

void qt_couple(qtarget *t, int a, int c)
{
    if (a < 0 || c < 0 || a >= t->nq || c >= t->nq || a == c) return;
    half_edge(t, a, c, 0.01);                                 /* until known */
    half_edge(t, c, a, 0.01);
}

void qt_coupler_error(qtarget *t, int a, int c, double e)
{
    for (int pass = 0; pass < 2 && a >= 0 && c >= 0 && a < t->nq && c < t->nq; pass++) {
        for (int k = 0; k < t->deg[a]; k++)
            if (t->adj[a][k] == c) t->edge[a][k] = e;
        int x = a; a = c; c = x;
    }
}

void qt_free(qtarget *t)
{
    if (!t) return;
    for (int q = 0; q < t->nq && t->adj; q++) { free(t->adj[q]); free(t->edge[q]); }
    free(t->adj); free(t->edge); free(t->deg); free(t->cap); free(t->ro); free(t->dist); free(t->chain);
    free(t->sig); free(t->label);
    memset(t, 0, sizeof *t);
}

/* the chain of n connected qubits with the lowest sum of readout and two-qubit gate errors */
typedef struct { int nq, *deg, **adj; double *ro, **edge; long visits; double best; int *path, *bestp; } search;
#define VISITS_PER_START 20000

static void dfs(search *s, int depth, int n, double score, char *used)
{
    if (score >= s->best || ++s->visits > VISITS_PER_START) return;
    if (depth == n) { s->best = score; memcpy(s->bestp, s->path, sizeof(int) * (size_t)n); return; }
    int last = s->path[depth - 1];
    for (int i = 0; i < s->deg[last]; i++) {
        int q = s->adj[last][i];
        if (used[q]) continue;
        used[q] = 1;
        s->path[depth] = q;
        dfs(s, depth + 1, n, score + s->ro[q] + s->edge[last][i], used);
        used[q] = 0;
    }
}

/* drop failed couplers and qubits, the distances, and the chain for t->n qubits */
int qt_finish(qtarget *t, const char *dev, char *err, size_t errlen)
{
    int nq = t->nq;
    for (int q = 0; q < nq; q++) {
        int k = 0;
        for (int i = 0; i < t->deg[q]; i++) {
            int x = t->adj[q][i];
            if (t->edge[q][i] >= FAILED || t->ro[q] >= FAILED || t->ro[x] >= FAILED) continue;
            t->adj[q][k] = x; t->edge[q][k] = t->edge[q][i]; k++;
        }
        t->deg[q] = k;
    }
    t->dist = malloc((size_t)nq * (size_t)nq);
    int *queue = malloc(sizeof(int) * (size_t)nq);
    if (!t->dist || !queue) { free(queue); snprintf(err, errlen, "out of memory"); return 0; }
    memset(t->dist, 255, (size_t)nq * (size_t)nq);
    for (int q = 0; q < nq; q++) {                             /* breadth first from every qubit */
        unsigned char *d = t->dist + (size_t)q * (size_t)nq;
        int h = 0, tl = 0;
        d[q] = 0;
        queue[tl++] = q;
        while (h < tl) {
            int u = queue[h++];
            for (int i = 0; i < t->deg[u]; i++)
                if (d[t->adj[u][i]] == 255 && d[u] < 254) { d[t->adj[u][i]] = (unsigned char)(d[u] + 1); queue[tl++] = t->adj[u][i]; }
        }
    }
    free(queue);
    search s = {0};
    s.nq = nq; s.deg = t->deg; s.adj = t->adj; s.ro = t->ro; s.edge = t->edge;
    s.best = 1e300;
    s.path = calloc((size_t)t->n, sizeof *s.path);
    s.bestp = calloc((size_t)t->n, sizeof *s.bestp);
    char *used = calloc((size_t)nq, 1);
    for (int q = 0; q < nq; q++) {
        if (s.ro[q] >= FAILED) continue;
        s.path[0] = q;
        used[q] = 1;
        if (t->n == 1) { if (s.ro[q] < s.best) { s.best = s.ro[q]; s.bestp[0] = q; } }
        else { s.visits = 0; dfs(&s, 1, t->n, s.ro[q], used); }
        used[q] = 0;
    }
    int ok = s.best < 1e299;
    if (ok) { t->chain = s.bestp; s.bestp = NULL; }
    else snprintf(err, errlen, "%s has no chain of %d connected qubits", dev, t->n);
    free(used); free(s.path); free(s.bestp);
    return ok;
}

/* ---- placement and routing on the device ----
 * A circuit is placed (which physical qubit each of its qubits starts on) and routed: SWAPs along couplers for a
 * two-qubit gate between qubits that are not neighbours, chosen by the cost of the gates that follow. A SWAP with a
 * qubit no circuit qubit is on (still |0>) is a move: two CX. Then pairs of equal two-qubit gates with nothing
 * between them on their qubits are removed, and each run of gates on one pair is rewritten with the fewest CZ it
 * needs (qarm_resynth.c; so a SWAP next to a gate on the same pair costs at most 3 CZ together). Two families of placements are routed and the best kept (fewest
 * two-qubit gates, then the lowest sum of their two-qubit gate errors and the readout errors measured):
 *  - on the chain (n connected qubits with the lowest errors): the order given, then every order for up to 6
 *    qubits, else orders grown from the interactions and improved by exchanging two qubits;
 *  - on the lattice: grown from good qubits, each next qubit (the one with the most gates with those placed) on the
 *    free qubit nearest its partners, then improved by exchanges and by moves to free qubits.
 * A circuit without two-qubit gates stays on the chain in the order given. The placement found is kept for the next
 * circuit with the same two-qubit gates (a batch's circuits differ only in one-qubit gates). */
#define LOOKAHEAD 12
#define EXHAUSTIVE_PLACEMENT 6
#define SEEDS 16
#define FORWARD_BACK 3

static int two_q(const qgate *g) { return (g->kind == G_CX || g->kind == G_CZ) && g->q0 != g->q1; }
static int dist(const qtarget *b, int p, int q) { return b->dist[(size_t)p * (size_t)b->nq + (size_t)q]; }
static double edge_err(const qtarget *b, int p, int q)
{
    for (int i = 0; i < b->deg[p]; i++) if (b->adj[p][i] == q) return b->edge[p][i];
    return FAILED;
}

/* the cost of the next LOOKAHEAD two-qubit gates after gate i with qubit -> physical qubit pos: the SWAPs they
 * would need, nearer gates weighted more */
static double ahead(const qtarget *b, const qcirc *c, int i, const int *pos)
{
    double cost = 0, w = 1;
    for (int j = i + 1, k = 0; j < c->n && k < LOOKAHEAD; j++) {
        if (!two_q(&c->g[j])) continue;
        cost += w * (dist(b, pos[c->g[j].q0], pos[c->g[j].q1]) - 1);
        w *= 0.8;
        k++;
    }
    return cost;
}

/* does gate g act on qubit q */
static int touches(const qgate *g, int q)
{
    if (g->kind == G_PARITY) return 0;
    return g->q0 == q || ((g->kind == G_CX || g->kind == G_CZ) && g->q1 == q);
}

/* remove pairs of equal unconditioned two-qubit gates with no gate on either qubit between them; returns the
 * number of two-qubit gates left */
static int cancel_pairs(qcirc *r)
{
    char *gone = calloc((size_t)r->n + 1, 1);
    for (int again = 1; again;) {
        again = 0;
        for (int i = 0; i < r->n; i++) {
            const qgate *a = &r->g[i];
            if (gone[i] || !two_q(a) || a->cond) continue;
            int j = i + 1;
            while (j < r->n && (gone[j] || !(touches(&r->g[j], a->q0) || touches(&r->g[j], a->q1)))) j++;
            if (j == r->n) continue;
            const qgate *b = &r->g[j];
            int same = b->kind == a->kind && !b->cond &&
                       ((b->q0 == a->q0 && b->q1 == a->q1) || (a->kind == G_CZ && b->q0 == a->q1 && b->q1 == a->q0));
            if (same) { gone[i] = gone[j] = 1; again = 1; }
        }
    }
    int k = 0, twoq = 0;
    for (int i = 0; i < r->n; i++)
        if (!gone[i]) { twoq += two_q(&r->g[i]); r->g[k++] = r->g[i]; }
    r->n = k;
    free(gone);
    return twoq;
}

/* c routed from the placement start (qubit -> physical qubit) into r (gates on physical qubits); final[q] = the
 * physical qubit of qubit q at the end; returns the two-qubit gates in r, and in *errs the sum of their CZ errors
 * and the readout errors of the qubits measured; -1 when a gate's qubits are not connected at all */
static int route(const qtarget *b, const qcirc *c, const int *start, qcirc *r, int *final, double *errs)
{
    int n = c->qubits, pos[64], *occ = malloc(sizeof(int) * (size_t)b->nq);
    for (int p = 0; p < b->nq; p++) occ[p] = -1;
    for (int q = 0; q < n; q++) { pos[q] = start[q]; occ[start[q]] = q; }
    memset(r, 0, sizeof *r);
    r->qubits = b->nq;
    r->clbits = c->clbits;
    *errs = 0;
    for (int i = 0; i < c->n; i++) {
        const qgate *g = &c->g[i];
        if (g->kind == G_MEASURE) { qc_add_if(r, G_MEASURE, pos[g->q0], g->q1, 0, g->cond); *errs += b->ro[pos[g->q0]]; continue; }
        if (g->kind == G_PARITY) { qc_add_parity(r, g->q0, g->mask, g->cond); continue; }   /* no qubits */
        if (!two_q(g)) { qc_add_if(r, g->kind, pos[g->q0], 0, g->a, g->cond); continue; }
        if (dist(b, pos[g->q0], pos[g->q1]) == 255) { free(occ); return -1; }
        while (dist(b, pos[g->q0], pos[g->q1]) > 1) {
            /* one step along a coupler that brings one of the two qubits closer to the other, whichever leaves the
             * gates that follow closest (the SWAPs run in every shot, even for a conditioned gate) */
            int from = -1, to = -1, save[64];
            double bc = 0;
            for (int side = 0; side < 2; side++) {
                int mv = side ? g->q1 : g->q0, p = pos[mv], o = pos[side ? g->q0 : g->q1];
                for (int k = 0; k < b->deg[p]; k++) {
                    int x = b->adj[p][k], there = occ[x];
                    if (dist(b, x, o) >= dist(b, p, o)) continue;
                    memcpy(save, pos, sizeof(int) * (size_t)n);
                    save[mv] = x;
                    if (there >= 0) save[there] = p;
                    double cost = ahead(b, c, i, save) + (there < 0 ? 0 : 0.5) + b->edge[p][k];
                    if (from < 0 || cost < bc) { bc = cost; from = p; to = x; }
                }
            }
            int la = occ[from], lb = occ[to];
            if (lb < 0) {                                      /* a move into |0>: two CX */
                qc_add(r, G_CX, from, to, 0); qc_add(r, G_CX, to, from, 0);
            } else {
                /* a SWAP as three CX; the first in the direction of the last two-qubit gate on these qubits, so
                 * that the two cancel when that gate was a CX */
                int x = from, y = to;
                for (int j = r->n - 1; j >= 0; j--) {
                    const qgate *h = &r->g[j];
                    if (!(touches(h, from) || touches(h, to))) continue;
                    if (h->kind == G_CX && !h->cond && ((h->q0 == from && h->q1 == to) || (h->q0 == to && h->q1 == from))) {
                        x = h->q0;
                        y = h->q1;
                    }
                    break;
                }
                qc_add(r, G_CX, x, y, 0); qc_add(r, G_CX, y, x, 0); qc_add(r, G_CX, x, y, 0);
            }
            occ[from] = lb; occ[to] = la; pos[la] = to;
            if (lb >= 0) pos[lb] = from;
        }
        qc_add_if(r, g->kind, pos[g->q0], pos[g->q1], 0, g->cond);
    }
    for (int q = 0; q < n; q++) final[q] = pos[q];
    if (!c->clbits) for (int q = 0; q < n; q++) *errs += b->ro[pos[q]];
    free(occ);
    cancel_pairs(r);
    qc_resynth(r);                                             /* two-qubit blocks with the fewest CZ */
    int twoq = 0;
    for (int i = 0; i < r->n; i++) twoq += two_q(&r->g[i]);
    for (int i = 0; i < r->n; i++)
        if (two_q(&r->g[i])) *errs += edge_err(b, r->g[i].q0, r->g[i].q1);
    return twoq;
}

/* an order of the qubits along the chain that puts qubits which interact next to each other: grown from qubit s at
 * both ends, each time adding the qubit with the most two-qubit gates with an end qubit */
static void grow_order(int n, int (*w)[64], int s, int *start)
{
    int seq[128], lo = 64, hi = 64;
    char used[64] = {0};
    seq[lo] = s;
    used[s] = 1;
    for (int k = 1; k < n; k++) {
        int bu = -1, bend = 1, bw = -1;
        for (int end = 0; end < 2; end++) {
            int e = seq[end ? hi : lo];
            for (int u = 0; u < n; u++) {
                if (used[u]) continue;
                int wt = w[e][u] * 1000;
                for (int v = 0; v < n && wt == 0; v++) if (used[v]) wt += w[v][u];   /* else: ties to the rest */
                if (wt > bw) { bw = wt; bu = u; bend = end; }
            }
        }
        used[bu] = 1;
        if (bend) seq[++hi] = bu; else seq[--lo] = bu;
    }
    for (int i = lo; i <= hi; i++) start[seq[i]] = i - lo;
}

/* a placement on the lattice grown from physical qubit seed: the qubit with the most gates first, then each time the
 * unplaced qubit with the most gates with those placed, on the free qubit with the lowest sum of gates x distance
 * to them (then the lowest errors); 0 when there is no room */
static int grow_lattice(const qtarget *b, int n, int (*w)[64], int seed, int *start)
{
    char placed[64] = {0}, *busy = calloc((size_t)b->nq, 1);
    int first = 0, tw[64] = {0};
    for (int u = 0; u < n; u++) { for (int v = 0; v < n; v++) tw[u] += w[u][v]; if (tw[u] > tw[first]) first = u; }
    start[first] = seed; placed[first] = 1; busy[seed] = 1;
    for (int k = 1; k < n; k++) {
        int u = -1, uw = -1;
        for (int x = 0; x < n; x++) {
            if (placed[x]) continue;
            int wt = 0;
            for (int v = 0; v < n; v++) if (placed[v]) wt += w[x][v];
            wt = wt * 1000 + tw[x];
            if (wt > uw) { uw = wt; u = x; }
        }
        int bp = -1;
        double bcost = 0;
        for (int p = 0; p < b->nq; p++) {
            if (busy[p] || !b->deg[p]) continue;
            double cost = 0;
            int reach = 1;
            for (int v = 0; v < n && reach; v++) {
                if (!placed[v]) continue;
                int d = dist(b, p, start[v]);
                if (d == 255) reach = 0;
                cost += (w[u][v] ? w[u][v] * 100.0 : 1.0) * d;       /* near its partners, then near the rest */
            }
            if (!reach) continue;
            cost += b->ro[p];
            if (bp < 0 || cost < bcost) { bcost = cost; bp = p; }
        }
        if (bp < 0) { free(busy); return 0; }
        start[u] = bp; placed[u] = 1; busy[bp] = 1;
    }
    free(busy);
    return 1;
}

char *qt_qasm(qtarget *b, const qcirc *c, int *final, int *twoq)
{
    int n = c->qubits, start[64] = {0}, (*w)[64] = calloc(64, sizeof *w), interacts = 0, nsig = 0;
    int *sig = malloc(sizeof(int) * (size_t)(c->n + 1) * 2);
    if (t_dynamic(c) && b->qasm2) { free(w); free(sig); return NULL; }   /* OpenQASM 2 has no per-bit ifs */
    for (int i = 0; i < c->n; i++)
        if (two_q(&c->g[i])) {
            w[c->g[i].q0][c->g[i].q1]++; w[c->g[i].q1][c->g[i].q0]++; interacts = 1;
            sig[nsig++] = c->g[i].q0 * 64 + c->g[i].q1;
        }
    sig[nsig++] = n;
    for (int q = 0; q < n; q++) start[q] = b->chain[q];      /* the chain, in the order given */
    qcirc r = {0};
    double berr = 0;
    int best = route(b, c, start, &r, final, &berr), best_start[64], improved = 0;
    memcpy(best_start, start, sizeof start);
#define TRY(st) do { qcirc t_; double e_; int f_[64], k_ = route(b, c, st, &t_, f_, &e_);                           \
        if (k_ >= 0 && (best < 0 || k_ < best || (k_ == best && e_ < berr - 1e-12))) {                              \
            best = k_; berr = e_; memcpy(best_start, st, sizeof(int) * 64); qc_free(&r); r = t_;                     \
            memcpy(final, f_, sizeof(int) * (size_t)n); improved = 1; }                                              \
        else qc_free(&t_); } while (0)
    int same = interacts && b->sig && b->nsig == nsig && !memcmp(b->sig, sig, sizeof(int) * (size_t)nsig);
    if (same) {                                                /* the placement found for these gates before */
        memcpy(start, b->cached, sizeof start);
        TRY(start);
    } else if (interacts) {
        int order[64];
        /* on the chain */
        if (n <= EXHAUSTIVE_PLACEMENT) {                       /* every order: at most 6! = 720 routings */
            int perm[64], cnt[64] = {0}, i = 1;
            for (int q = 0; q < n; q++) perm[q] = q;
            while (i < n) {                                    /* Heap's algorithm */
                if (cnt[i] < i) {
                    int j = i % 2 ? cnt[i] : 0, t = perm[j];
                    perm[j] = perm[i]; perm[i] = t;
                    for (int q = 0; q < n; q++) start[q] = b->chain[perm[q]];
                    TRY(start);
                    cnt[i]++;
                    i = 1;
                } else cnt[i++] = 0;
            }
        } else
            for (int s = 0; s < n; s++) {                      /* orders grown from each qubit */
                grow_order(n, w, s, order);
                for (int q = 0; q < n; q++) start[q] = b->chain[order[q]];
                TRY(start);
            }
        /* on the lattice, from the SEEDS qubits with the lowest readout and coupler errors; each placement then
         * routed forwards and back (SABRE's placement): the two-qubit gates in reverse from where the circuit ends
         * give a placement that suits the circuit's start */
        qcirc rev = {0};
        rev.qubits = n;
        for (int i = c->n - 1; i >= 0; i--)
            if (two_q(&c->g[i])) qc_add(&rev, G_CZ, c->g[i].q0, c->g[i].q1, 0);
        double *score = malloc(sizeof(double) * (size_t)b->nq);
        char *taken = calloc((size_t)b->nq, 1);
        for (int p = 0; p < b->nq; p++) {
            score[p] = b->ro[p];
            for (int k = 0; k < b->deg[p]; k++) score[p] += b->edge[p][k] / b->deg[p];
            if (!b->deg[p]) score[p] = 1e9;
        }
        for (int k = 0; k < SEEDS; k++) {
            int p = -1;
            for (int x = 0; x < b->nq; x++) if (!taken[x] && (p < 0 || score[x] < score[p])) p = x;
            if (p < 0 || score[p] >= 1e9) break;
            taken[p] = 1;
            if (!grow_lattice(b, n, w, p, start)) continue;
            TRY(start);
            for (int pass = 0; pass < FORWARD_BACK; pass++) {
                int mid[64];
                double e;
                qcirc t;
                if (route(b, c, start, &t, mid, &e) < 0) break;
                qc_free(&t);
                if (route(b, &rev, mid, &t, start, &e) < 0) break;
                qc_free(&t);
                TRY(start);
            }
        }
        free(score);
        qc_free(&rev);
        /* improve the best: exchange two qubits, or move one to a free neighbour of where it is */
        for (int round = 0, again = 1; again && best > 0 && round < 20; round++) {
            again = 0;
            for (int i = 0; i < n; i++) {
                for (int j = i + 1; j < n; j++) {
                    memcpy(start, best_start, sizeof start);
                    int t = start[i]; start[i] = start[j]; start[j] = t;
                    improved = 0;
                    TRY(start);
                    again |= improved;
                }
                memset(taken, 0, (size_t)b->nq);
                for (int q = 0; q < n; q++) taken[best_start[q]] = 1;
                int p = best_start[i];
                for (int k = 0; k < b->deg[p]; k++) {
                    if (taken[b->adj[p][k]]) continue;
                    memcpy(start, best_start, sizeof start);
                    start[i] = b->adj[p][k];
                    improved = 0;
                    TRY(start);
                    again |= improved;
                }
            }
        }
        free(taken);
        free(b->sig);
        b->sig = sig; sig = NULL;
        b->nsig = nsig;
        memcpy(b->cached, best_start, sizeof b->cached);
    }
#undef TRY
    free(sig);
    free(w);
    qbuf o = {0};
    int nb_out = c->clbits ? c->clbits : n;
    if (b->qasm2) qb_printf(&o, "OPENQASM 2.0;\ninclude \"qelib1.inc\";\nqreg q[%d];\ncreg c[%d];\n", b->nq, nb_out);
    else qb_printf(&o, "OPENQASM 3.0;\ninclude \"stdgates.inc\";\nbit[%d] c;\n", nb_out);
    mat *m = malloc(sizeof *m * (size_t)b->nq);
    char *pending = calloc((size_t)b->nq, 1);
    const mat id = {{{1, 0}, {0, 0}, {0, 0}, {1, 0}}};
    for (int q = 0; q < b->nq; q++) m[q] = id;
    *twoq = 0;
#define APPLY(p, k, a) (m[p] = mmul(gate_matrix(k, a), m[p]), pending[p] = 1)
#define FLUSH(p) do { if (pending[p]) emit_1q(&o, b, m[p], p); m[p] = id; pending[p] = 0; } while (0)
    for (int i = 0; i < r.n; i++) {
        const qgate *g = &r.g[i];
        if (g->kind == G_PARITY) {                     /* classical, in the shot: OpenQASM 3's bit XOR */
            int nb = g->cond ? (int)QARM_COND_N(g->cond) : 0, lo = (int)QARM_COND_LO(g->cond), v = (int)QARM_COND_V(g->cond);
            for (int j = 0; j < nb; j++) qb_printf(&o, "if (c[%d] == %s) { ", lo + j, (v >> j) & 1 ? "true" : "false");
            qb_printf(&o, "c[%d] =", g->q0);
            const char *sep = " ";
            for (int k = 0; k < 64; k++)
                if (g->mask >> k & 1) { qb_printf(&o, "%sc[%d]", sep, k); sep = " ^ "; }
            qb_printf(&o, ";");
            for (int j = 0; j < nb; j++) qb_printf(&o, " }");
            qb_printf(&o, "\n");
            continue;
        }
        if (g->kind == G_MEASURE || g->kind == G_RESET || g->cond) {
            /* a dynamic operation (QDCIRC): the pending 1-qubit gates first, then the operation inside nested ifs on
             * its condition's bits (OpenQASM 3's if on single bits; IBM's dynamic circuits) */
            int two = g->kind == G_CX || g->kind == G_CZ;
            FLUSH(g->q0);
            if (two) FLUSH(g->q1);
            int nb = g->cond ? (int)QARM_COND_N(g->cond) : 0, lo = (int)QARM_COND_LO(g->cond), v = (int)QARM_COND_V(g->cond);
            for (int j = 0; j < nb; j++) qb_printf(&o, "if (c[%d] == %s) { ", lo + j, (v >> j) & 1 ? "true" : "false");
            if (g->kind == G_MEASURE) {
                if (b->qasm2) { qb_printf(&o, "measure "); put_q(&o, b, g->q0); qb_printf(&o, " -> c[%d];", g->q1); }
                else { qb_printf(&o, "c[%d] = measure ", g->q1); put_q(&o, b, g->q0); qb_printf(&o, ";"); }
            } else if (g->kind == G_RESET) { qb_printf(&o, "reset "); put_q(&o, b, g->q0); qb_printf(&o, ";"); }
            else if (two) {
                /* the native gate; the other one with H on the second qubit */
                int h = g->kind != b->twoq;
                if (h) emit_1q(&o, b, gate_matrix(G_H, 0), g->q1);
                emit_2q(&o, b, g->q0, g->q1);
                if (h) emit_1q(&o, b, gate_matrix(G_H, 0), g->q1);
                ++*twoq;
            } else
                emit_1q(&o, b, gate_matrix(g->kind, g->a), g->q0);
            for (int j = 0; j < nb; j++) qb_printf(&o, " }");
            qb_printf(&o, "\n");
            continue;
        }
        if (g->kind == G_CX || g->kind == G_CZ) {
            int h = g->kind != b->twoq;                /* CX on a CZ device, CZ on a CX device: H CZ H = CX */
            if (h) APPLY(g->q1, G_H, 0);
            FLUSH(g->q0);
            FLUSH(g->q1);
            emit_2q(&o, b, g->q0, g->q1);
            ++*twoq;
            if (h) APPLY(g->q1, G_H, 0);
        } else
            APPLY(g->q0, g->kind, g->a);
    }
    for (int p = 0; p < b->nq; p++) FLUSH(p);
    if (!c->clbits)
        for (int q = 0; q < n; q++) {
            if (b->qasm2) { qb_printf(&o, "measure "); put_q(&o, b, final[q]); qb_printf(&o, " -> c[%d];\n", q); }
            else { qb_printf(&o, "c[%d] = measure ", q); put_q(&o, b, final[q]); qb_printf(&o, ";\n"); }
        }
#undef APPLY
#undef FLUSH
    free(m);
    free(pending);
    qc_free(&r);
    return o.s;
}

char *qt_cal_qasm(const qtarget *b, const int *phys, int count, int ones)
{
    qbuf o = {0};
    if (b->qasm2) qb_printf(&o, "OPENQASM 2.0;\ninclude \"qelib1.inc\";\nqreg q[%d];\ncreg c[%d];\n", b->nq, count);
    else qb_printf(&o, "OPENQASM 3.0;\ninclude \"stdgates.inc\";\nbit[%d] c;\n", count);
    for (int i = 0; ones && i < count; i++) {
        if (b->euler == QT_ZSX && !b->qasm2 && !b->label) qb_printf(&o, "x $%d;\n", phys[i]);   /* as before, for IBM */
        else emit_1q(&o, b, gate_matrix(G_X, 0), phys[i]);
    }
    for (int i = 0; i < count; i++) {
        if (b->qasm2) { qb_printf(&o, "measure "); put_q(&o, b, phys[i]); qb_printf(&o, " -> c[%d];\n", i); }
        else { qb_printf(&o, "c[%d] = measure ", i); put_q(&o, b, phys[i]); qb_printf(&o, ";\n"); }
    }
    return o.s;
}
