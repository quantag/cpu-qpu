/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: the native Q-ARM runtime's VQE calls (qarm_rt.h). */
#ifndef QARM_RUNTIME
#define QARM_RUNTIME
#endif
#include <stdint.h>
const char *qarm_env(const char *name);
#define QARM_SV_GETENV qarm_env                  /* qarm_sv.h's QARM_SV_CACHE_MB: a setting (qarm_lib_set) too */
#include "qarm.h"
#include "qarm_internal.h"
#include "qarm_sv.h"
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { B_EXACT, B_SIMULATOR, B_IBM, B_QDMI, B_QRMI };
#define REMOTE(b) ((b) == B_IBM || (b) == B_QDMI || (b) == B_QRMI)   /* a device that takes jobs: IBM over REST, QDMI, QRMI */

/* a remote device: the same calls for every kind */
typedef struct { int kind; qibm *ibm; qqdmi *qdmi; qqrmi *qrmi; } qremote;
static const char *rq_kind(int kind) { return kind == B_QDMI ? "qdmi" : kind == B_QRMI ? "qrmi" : "ibm"; }
static qremote *rq_open(int kind, const qj *opts, int qubits, char *err, size_t errlen)
{
    qremote *q = calloc(1, sizeof *q);
    q->kind = kind;
    if (kind == B_QDMI) q->qdmi = qqdmi_open(opts, qubits, err, errlen);
    else if (kind == B_QRMI) q->qrmi = qqrmi_open(opts, qubits, err, errlen);
    else q->ibm = qibm_open(opts, qubits, err, errlen);
    if (!q->ibm && !q->qdmi && !q->qrmi) { free(q); return NULL; }
    return q;
}
static void rq_close(qremote *q)
{
    if (!q) return;
    if (q->qdmi) qqdmi_close(q->qdmi);
    else if (q->qrmi) qqrmi_close(q->qrmi);
    else qibm_close(q->ibm);
    free(q);
}
#define RQ(q, call, ...) ((q)->qdmi ? qqdmi_##call((q)->qdmi, __VA_ARGS__)                                           \
                          : (q)->qrmi ? qqrmi_##call((q)->qrmi, __VA_ARGS__) : qibm_##call((q)->ibm, __VA_ARGS__))
static const char *rq_device(const qremote *q)
{
    return q->qdmi ? qqdmi_device(q->qdmi) : q->qrmi ? qqrmi_device(q->qrmi) : qibm_device(q->ibm);
}
static char *rq_qasm(qremote *q, const qcirc *c, int *final, int *twoq) { return RQ(q, qasm, c, final, twoq); }
static char *rq_cal_qasm(const qremote *q, const int *phys, int count, int ones) { return RQ(q, cal_qasm, phys, count, ones); }
static int rq_submit(qremote *q, char **qasm, int count, int shots, char *id, size_t idlen, char *err, size_t errlen)
{
    return RQ(q, submit, qasm, count, shots, id, idlen, err, errlen);
}
static int rq_status(qremote *q, const char *id, char *err, size_t errlen) { return RQ(q, status, id, err, errlen); }
static int rq_results(qremote *q, const char *id, int count, uint64_t **samples, char *err, size_t errlen)
{
    return RQ(q, results, id, count, samples, err, errlen);
}
static int rq_session(qremote *q, int open, char *err, size_t errlen) { return RQ(q, session, open, err, errlen); }
#define MAX_QUBITS 24                  /* 6 vectors of 2^24 doubles: 768 MB */

typedef struct { uint64_t x, z; double c; } term;
typedef struct { uint64_t x, z; int nt; term *t; } group;          /* a measurement basis and its terms */

struct qarm_rt {
    int n, params, nops, ngroups, backend, mitigate;
    uint64_t init;
    double identity;
    qarm_op *ops;
    qarm_pauli *terms;
    qarm_hamiltonian h;                  /* copies of the program's tables */
    qarm_ansatz a;
    double *buf;                         /* exact, simulator: the state vector (qarm_sv.h) */
    qarm_sv sv;
    group *groups;
    qremote *rem;                        /* ibm or qdmi */
    char where[200];
    struct qarm_rt *next;
};

/* a job: k energies, each of a parameter vector with at most one rotation's angle shifted (for QGRAD) */
struct qarm_job {
    qarm_rt *r;
    int k, shots, state, ncirc;          /* state: 1 done, 0 on the QPU, -1 failed */
    double *thetas, *e, *err, t0;
    int *ent_theta, *ent_op;             /* per energy: its parameter vector; the shifted operation, or -1 */
    double *ent_delta;
    int *final;                          /* per circuit: the physical qubit measured into each bit */
    int cal_q[64], ncal;                 /* the physical qubits the readout calibrations measure */
    const char *what;
    char id[128];
};

/* ---------------------------------------------------------------- configuration */
static struct {
    int loaded, backend, shots, mitigate;
    double poll;
    qj *doc;
    const qj *opts;
    char path[512];
} cfg;
static int g_session;
static qarm_rt *g_live;

static void config(void)
{
    if (cfg.loaded) return;
    cfg.loaded = 1;
    cfg.backend = B_EXACT;
    cfg.shots = 1024;
    cfg.mitigate = 1;
    cfg.poll = 5;
    const char *path = qarm_env("QARM_CONFIG");            /* only when asked: no run spends QPU time by accident */
    snprintf(cfg.path, sizeof cfg.path, "%s", path && *path ? path : "");
    const char *backend = NULL;
    FILE *f = cfg.path[0] ? fopen(cfg.path, "rb") : NULL;
    if (f) {
        fseek(f, 0, SEEK_END);
        long len = ftell(f);
        fseek(f, 0, SEEK_SET);
        char *text = calloc((size_t)len + 1, 1);
        size_t got = fread(text, 1, (size_t)len, f);
        text[got] = 0;
        fclose(f);
        char err[200];
        cfg.doc = qj_parse(text, err, sizeof err);
        free(text);
        if (!cfg.doc)
            qarm_note("%s: not valid JSON (%s); using the exact simulator", cfg.path, err);
        else {
            backend = qj_str(qj_get(cfg.doc, "backend"), NULL);
            cfg.shots = (int)qj_num(qj_get(cfg.doc, "shots"), 1024);
        }
    } else if (path && *path)
        qarm_note("%s: not found; using the exact simulator", cfg.path);
    const char *env = qarm_env("QARM_BACKEND");
    if (env && *env) backend = env;
    if (backend) {
        if (!strcmp(backend, "exact")) cfg.backend = B_EXACT;
        else if (!strcmp(backend, "simulator")) cfg.backend = B_SIMULATOR;
        else if (!strcmp(backend, "ibm")) cfg.backend = B_IBM;
        else if (!strcmp(backend, "qdmi")) cfg.backend = B_QDMI;
        else if (!strcmp(backend, "qrmi")) cfg.backend = B_QRMI;
        else {
            qarm_note("backend \"%s\" needs Python (qarm_exec.py); libqarm has exact, simulator, ibm, qdmi and qrmi. "
                      "Using the exact simulator", backend);
            cfg.backend = B_EXACT;
        }
    }
    if (cfg.doc) {
        const char *name = REMOTE(cfg.backend) ? rq_kind(cfg.backend) : "simulator";
        cfg.opts = qj_get(cfg.doc, "options");
        if (!cfg.opts || (qj_get(cfg.doc, name) && !REMOTE(cfg.backend))) cfg.opts = qj_get(cfg.doc, name);
        const qj *m = qj_get(cfg.opts, "readout_mitigation");
        if (m) cfg.mitigate = (int)qj_num(m, 1);
        cfg.poll = qj_num(qj_get(cfg.opts, "poll_seconds"), 5);
    }
}

/* is the configured remote device quantum hardware: IBM's always; a QRMI resource (IBM QPUs) unless config.json
 * says "hardware": 0; a QDMI device when config.json says so */
static int cfg_hardware(void)
{
    if (cfg.backend == B_IBM) return 1;
    if (cfg.backend == B_QRMI) return qj_num(qj_get(cfg.opts, "hardware"), 1) != 0;
    return cfg.backend == B_QDMI && qj_get(cfg.opts, "hardware") && qj_num(qj_get(cfg.opts, "hardware"), 0) != 0;
}

/* ---------------------------------------------------------------- problems */
static int popc(uint64_t v) { int n = 0; while (v) { v &= v - 1; n++; } return n; }

static void build_groups(qarm_rt *r, const qarm_hamiltonian *h)
{
    r->groups = calloc(h->terms ? h->terms : 1, sizeof *r->groups);
    r->identity = h->constant;
    for (uint32_t j = 0; j < h->terms; j++) {
        uint64_t x = h->t[j].x, z = h->t[j].z;
        if (!(x | z)) { r->identity += h->t[j].c; continue; }
        group *g = NULL;
        for (int i = 0; i < r->ngroups && !g; i++) {
            uint64_t both = (x | z) & (r->groups[i].x | r->groups[i].z);
            if ((((x ^ r->groups[i].x) | (z ^ r->groups[i].z)) & both) == 0) g = &r->groups[i];
        }
        if (!g) { g = &r->groups[r->ngroups++]; g->t = calloc(h->terms, sizeof *g->t); }
        g->x |= x;
        g->z |= z;
        g->t[g->nt++] = (term){x, z, h->t[j].c};
    }
}

static const char *check(const qarm_hamiltonian *h, const qarm_ansatz *a, char *why, size_t len)
{
    uint64_t full = h->qubits >= 64 ? ~0ULL : (1ULL << h->qubits) - 1;
    if (h->qubits < 1 || h->qubits > MAX_QUBITS) { snprintf(why, len, "%u qubits: libqarm takes 1 to %d", h->qubits, MAX_QUBITS); return why; }
    if (a->qubits != h->qubits) { snprintf(why, len, "the ansatz has %u qubits, the Hamiltonian %u", a->qubits, h->qubits); return why; }
    if (a->params > 255) { snprintf(why, len, "%u parameters: up to 255", a->params); return why; }
    if (a->init & ~full) { snprintf(why, len, "the initial state has bits beyond %u qubits", h->qubits); return why; }
    for (uint32_t j = 0; j < h->terms; j++)
        if ((h->t[j].x | h->t[j].z) & ~full) { snprintf(why, len, "Pauli term %u acts on a qubit beyond %u", j, h->qubits); return why; }
    for (uint32_t i = 0; i < a->ops; i++) {
        const qarm_op *o = &a->op[i];
        int two = o->kind == QARM_CX || o->kind == QARM_CZ, rot = o->kind >= QARM_RY;
        if (o->kind < QARM_X || o->kind > QARM_PAULI_ROT) { snprintf(why, len, "ansatz operation %u: unknown kind %u", i, o->kind); return why; }
        if (o->kind == QARM_PAULI_ROT ? (!(o->x | o->z) || ((o->x | o->z) & ~full))
                                      : (o->q0 >= h->qubits || (two && (o->q1 >= h->qubits || o->q1 == o->q0)))) {
            snprintf(why, len, "ansatz operation %u: qubits %u, %u of %u", i, o->q0, o->q1, h->qubits);
            return why;
        }
        if (rot && o->param >= a->params) { snprintf(why, len, "ansatz operation %u: parameter %u of %u", i, o->param, a->params); return why; }
    }
    return NULL;
}

/* the ansatz at theta, then the basis change of group g; every qubit measured */
static void circuit(const qarm_rt *r, const double *theta, int shift_op, double delta, const group *g, qcirc *c)
{
    c->qubits = r->n;
    for (int q = 0; q < r->n; q++)
        if (r->init >> q & 1) qc_add(c, G_X, q, 0, 0);
    for (int i = 0; i < r->nops; i++) {
        const qarm_op *o = &r->ops[i];
        double a = (o->kind >= QARM_RY ? o->scale * theta[o->param] : 0) + (i == shift_op ? delta : 0);
        switch (o->kind) {
        case QARM_X: qc_add(c, G_X, o->q0, 0, 0); break;
        case QARM_H: qc_add(c, G_H, o->q0, 0, 0); break;
        case QARM_CX: qc_add(c, G_CX, o->q0, o->q1, 0); break;
        case QARM_CZ: qc_add(c, G_CZ, o->q0, o->q1, 0); break;
        case QARM_RY: qc_add(c, G_RY, o->q0, 0, a); break;
        case QARM_RZ: qc_add(c, G_RZ, o->q0, 0, a); break;
        case QARM_PAULI_ROT: {                         /* exp(-i a P): to Z, a CX ladder, RZ(2a), back */
            int s[64], m = 0;
            for (int q = 0; q < r->n; q++)
                if ((o->x | o->z) >> q & 1) s[m++] = q;
            for (int j = 0; j < m; j++) {
                int xb = o->x >> s[j] & 1, zb = o->z >> s[j] & 1;
                if (xb && zb) { qc_add(c, G_SDG, s[j], 0, 0); qc_add(c, G_H, s[j], 0, 0); }
                else if (xb) qc_add(c, G_H, s[j], 0, 0);
            }
            for (int j = 0; j + 1 < m; j++) qc_add(c, G_CX, s[j], s[j + 1], 0);
            qc_add(c, G_RZ, s[m - 1], 0, 2 * a);
            for (int j = m - 2; j >= 0; j--) qc_add(c, G_CX, s[j], s[j + 1], 0);
            for (int j = 0; j < m; j++) {
                int xb = o->x >> s[j] & 1, zb = o->z >> s[j] & 1;
                if (xb && zb) { qc_add(c, G_H, s[j], 0, 0); qc_add(c, G_S, s[j], 0, 0); }
                else if (xb) qc_add(c, G_H, s[j], 0, 0);
            }
            break;
        }
        }
    }
    if (g)
        for (int q = 0; q < r->n; q++) {
            int xb = g->x >> q & 1, zb = g->z >> q & 1;
            if (xb && zb) { qc_add(c, G_SDG, q, 0, 0); qc_add(c, G_H, q, 0, 0); }
            else if (xb) qc_add(c, G_H, q, 0, 0);
        }
}

/* the group's mean and variance per shot over a distribution p of 2^n outcomes */
static void moments(const qarm_rt *r, const group *g, const double *p, double *mean, double *var)
{
    long N = 1L << r->n;
    double m = 0, m2 = 0;
    for (long b = 0; b < N; b++) {
        if (p[b] == 0) continue;
        double v = 0;
        for (int j = 0; j < g->nt; j++)
            v += g->t[j].c * ((popc((uint64_t)b & (g->t[j].x | g->t[j].z)) & 1) ? -1 : 1);
        m += p[b] * v;
        m2 += p[b] * v * v;
    }
    *mean = m;
    *var = m2 - m * m > 0 ? m2 - m * m : 0;
}

static uint64_t rng_state;
static unsigned rng_generation;
static double uniform(void)
{
    if (!rng_state || rng_generation != qarm_seed_generation) {
        rng_generation = qarm_seed_generation;
        const char *s = qarm_env("QARM_SEED");
        rng_state = s && *s ? strtoull(s, NULL, 10) * 0x9E3779B97F4A7C15ULL + 1
                            : (uint64_t)(qarm_now() * 1e6) ^ (uint64_t)(uintptr_t)&rng_state;
    }
    uint64_t z = (rng_state += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return (double)((z ^ (z >> 31)) >> 11) / 9007199254740992.0;
}

int qarm_rt_load(const qarm_hamiltonian *h, const qarm_ansatz *a, qarm_rt **out)
{
    char why[200], err[300];
    config();
    *out = NULL;
    if (check(h, a, why, sizeof why)) { qarm_note("QVLOAD refused: %s", why); return -1; }
    qarm_rt *r = calloc(1, sizeof *r);
    r->n = (int)h->qubits;
    r->params = (int)a->params;
    r->nops = (int)a->ops;
    r->init = a->init;
    r->ops = malloc(sizeof *r->ops * (a->ops ? a->ops : 1));
    memcpy(r->ops, a->op, sizeof *r->ops * a->ops);
    build_groups(r, h);
    r->terms = malloc(sizeof *r->terms * (h->terms ? h->terms : 1));
    memcpy(r->terms, h->t, sizeof *r->terms * h->terms);
    r->h = (qarm_hamiltonian){h->qubits, h->terms, h->constant, r->terms};
    r->a = (qarm_ansatz){a->qubits, a->params, a->ops, 0, a->init, r->ops};
    r->backend = cfg.backend;
    if (!REMOTE(r->backend)) {
        long N = 1L << r->n;
        r->buf = malloc(sizeof *r->buf * 6 * (size_t)N);
        if (!r->buf) { qarm_note("QVLOAD refused: no memory for %d qubits", r->n); qarm_rt_free(r); return -1; }
        r->sv = (qarm_sv){r->n, r->buf, r->buf + N, r->buf + 2 * N, r->buf + 3 * N, r->buf + 4 * N, r->buf + 5 * N};
    }
    int twoq = 0, two_ansatz = 0;
    for (int i = 0; i < r->nops; i++) two_ansatz += r->ops[i].kind == QARM_CX || r->ops[i].kind == QARM_CZ;
    if (REMOTE(r->backend)) {
        r->rem = rq_open(cfg.backend, cfg.opts, r->n, err, sizeof err);
        if (!r->rem) { qarm_note("QVLOAD refused: %s: %s", rq_kind(r->backend), err); qarm_rt_free(r); return -1; }
        r->mitigate = cfg.mitigate;
        double *zero = calloc((size_t)r->params + 1, sizeof *zero);
        for (int i = 0; i < r->ngroups; i++) {
            qcirc c = {0};
            int *final = malloc(sizeof *final * (size_t)r->n), t;
            circuit(r, zero, -1, 0, &r->groups[i], &c);
            free(rq_qasm(r->rem, &c, final, &t));
            if (t > twoq) twoq = t;
            free(final);
            qc_free(&c);
        }
        free(zero);
        snprintf(r->where, sizeof r->where, "%s: %s", rq_kind(r->backend), rq_device(r->rem));
        if (g_session) { rq_session(r->rem, 1, err, sizeof err); qarm_note("QSESSION: %s", err); }
    } else
        snprintf(r->where, sizeof r->where, "%s", r->backend == B_EXACT ? "exact" : "simulator");
    r->next = g_live;
    g_live = r;
    *out = r;
    char extra[200] = "";
    if (REMOTE(r->backend))
        snprintf(extra, sizeof extra, ", %s, up to %d two-qubit gates after transpiling",
                 r->mitigate ? "readout correction" : "no readout correction", twoq);
    qarm_note("QVLOAD: %d qubits, %u Pauli terms, an ansatz of %d operations (%d two-qubit) with %d parameter%s; "
              "libqarm on %s: %d measurement bases%s", r->n, h->terms, r->nops, two_ansatz, r->params,
              r->params == 1 ? "" : "s", r->where, r->ngroups, extra);
    return r->backend == B_EXACT ? 0 : 1;
}

void qarm_rt_free(qarm_rt *r)
{
    if (!r) return;
    for (qarm_rt **p = &g_live; *p; p = &(*p)->next)
        if (*p == r) { *p = r->next; break; }
    if (r->rem) { char e[200]; rq_session(r->rem, 0, e, sizeof e); rq_close(r->rem); }
    for (int i = 0; i < r->ngroups; i++) free(r->groups[i].t);
    free(r->groups);
    free(r->ops);
    free(r->terms);
    free(r->buf);
    free(r);
}

const char *qarm_rt_where(const qarm_rt *r) { return r ? r->where : "none"; }

int qarm_rt_session(int open)
{
    config();
    g_session = open != 0;
    char err[300];
    for (qarm_rt *r = g_live; r; r = r->next)
        if (r->rem) {
            rq_session(r->rem, g_session, err, sizeof err);
            qarm_note("QSESSION: %s", err);
        }
    return 1;
}

/* ---------------------------------------------------------------- jobs */
static void prepare(qarm_rt *r, const double *theta, int shift_op, double delta)
{
    qarm_sv *sv = &r->sv;
    for (long b = 0; b < (1L << r->n); b++) sv->re[b] = sv->im[b] = 0;
    sv->re[r->init] = 1;
    for (int o = 0; o < r->nops; o++)
        qarm_sv_apply(sv, sv->re, sv->im, &r->ops[o], qarm_sv_angle(&r->ops[o], theta) + (o == shift_op ? delta : 0));
}

static void finish_local(qarm_job *j)
{
    qarm_rt *r = j->r;
    long N = 1L << r->n;
    qarm_sv *sv = &r->sv;
    double *p = malloc(sizeof *p * (size_t)N), *q = malloc(sizeof *q * (size_t)N);
    for (int i = 0; i < j->k; i++) {
        prepare(r, j->thetas + (long)j->ent_theta[i] * r->params, j->ent_op[i], j->ent_delta[i]);
        if (r->backend == B_EXACT) { j->e[i] = qarm_sv_energy(sv, &r->h); j->err[i] = 0; continue; }
        double e = r->identity, var = 0;
        for (int g = 0; g < r->ngroups; g++) {            /* simulator: each basis measured on a copy */
            memcpy(sv->lr, sv->re, sizeof *p * (size_t)N);
            memcpy(sv->li, sv->im, sizeof *p * (size_t)N);
            for (int qb = 0; qb < r->n; qb++) {
                int xb = r->groups[g].x >> qb & 1, zb = r->groups[g].z >> qb & 1;
                qarm_op h = {QARM_H, (uint8_t)qb, 0, 0, 0, 0, 0, 0}, sdg = {QARM_RZ, (uint8_t)qb, 0, 0, 0, 0, 0, 0};
                if (xb && zb) qarm_sv_apply(sv, sv->lr, sv->li, &sdg, -M_PI / 2);   /* S^dagger, up to a phase */
                if (xb) qarm_sv_apply(sv, sv->lr, sv->li, &h, 0);
            }
            for (long b = 0; b < N; b++) p[b] = sv->lr[b] * sv->lr[b] + sv->li[b] * sv->li[b];
            for (long b = 0; b < N; b++) q[b] = 0;
            for (long b = 1; b < N; b++) p[b] += p[b - 1];          /* the cumulative distribution */
            for (int s = 0; s < j->shots; s++) {                      /* each shot by binary search */
                double u = uniform() * p[N - 1];
                long lo = 0, hi = N - 1;
                while (lo < hi) { long mid = (lo + hi) / 2; if (u < p[mid]) hi = mid; else lo = mid + 1; }
                q[lo] += 1.0 / j->shots;
            }
            double m, v;
            moments(r, &r->groups[g], q, &m, &v);
            e += m;
            var += v / j->shots;
        }
        j->e[i] = e;
        j->err[i] = sqrt(var);
    }
    j->state = 1;
    free(p);
    free(q);
}

static void job_free(qarm_job *j)
{
    if (!j) return;
    free(j->thetas); free(j->e); free(j->err); free(j->ent_theta); free(j->ent_op); free(j->ent_delta); free(j->final);
    free(j);
}

/* k energies: of parameter vector ent_theta[i] (of ntheta in thetas), with operation ent_op[i] shifted by ent_delta[i] */
static qarm_job *submit(qarm_rt *r, const double *thetas, int ntheta, int k, const int *ent_theta, const int *ent_op,
                        const double *ent_delta, int shots, const char *what)
{
    qarm_job *j = calloc(1, sizeof *j);
    j->r = r;
    j->k = k;
    j->what = what;
    j->shots = shots > 0 ? shots : cfg.shots;
    j->thetas = malloc(sizeof *j->thetas * (size_t)(ntheta * r->params + 1));
    memcpy(j->thetas, thetas, sizeof *j->thetas * (size_t)(ntheta * r->params));
    j->e = calloc((size_t)k, sizeof *j->e);
    j->err = calloc((size_t)k, sizeof *j->err);
    j->ent_theta = malloc(sizeof(int) * (size_t)k);
    j->ent_op = malloc(sizeof(int) * (size_t)k);
    j->ent_delta = malloc(sizeof(double) * (size_t)k);
    memcpy(j->ent_theta, ent_theta, sizeof(int) * (size_t)k);
    memcpy(j->ent_op, ent_op, sizeof(int) * (size_t)k);
    memcpy(j->ent_delta, ent_delta, sizeof(double) * (size_t)k);
    j->t0 = qarm_now();
    if (!REMOTE(r->backend)) { finish_local(j); return j; }

    int cal = r->mitigate ? 2 : 0;
    j->ncirc = k * r->ngroups + cal;
    char **qasm = calloc((size_t)j->ncirc, sizeof *qasm);
    j->final = calloc((size_t)j->ncirc * (size_t)r->n, sizeof *j->final);
    int t, ci = 0;
    for (int i = 0; i < k; i++)
        for (int g = 0; g < r->ngroups; g++, ci++) {
            qcirc c = {0};
            circuit(r, j->thetas + (long)ent_theta[i] * r->params, ent_op[i], ent_delta[i], &r->groups[g], &c);
            qasm[ci] = rq_qasm(r->rem, &c, j->final + (long)ci * r->n, &t);
            qc_free(&c);
        }
    j->ncal = 0;                                              /* every physical qubit the circuits are measured on */
    for (long i = 0; cal && i < (long)(j->ncirc - cal) * r->n; i++) {
        int p = j->final[i], seen = 0;
        for (int c = 0; c < j->ncal; c++) seen |= j->cal_q[c] == p;
        if (!seen && j->ncal < 64) j->cal_q[j->ncal++] = p;
    }
    for (int ones = 0; ones < cal; ones++, ci++)              /* all 0 and all 1 on those qubits */
        qasm[ci] = rq_cal_qasm(r->rem, j->cal_q, j->ncal, ones);
    char err[400];
    int ok = rq_submit(r->rem, qasm, j->ncirc, j->shots, j->id, sizeof j->id, err, sizeof err);
    for (int i = 0; i < j->ncirc; i++) free(qasm[i]);
    free(qasm);
    if (!ok) { qarm_note("%s: the job was not accepted: %s", what, err); job_free(j); return NULL; }
    qarm_note("%s: job %s sent to %s (%d energies x %d measurement bases%s); asynchronous", what, j->id,
              rq_device(r->rem), k, r->ngroups, cal ? " + 2 readout calibrations" : "");
    return j;
}

qarm_job *qarm_rt_submit(qarm_rt *r, const double *thetas, int k, int shots)
{
    if (!r || k < 1) { qarm_note("QEXPECTN: %s", r ? "k < 1" : "no problem loaded"); return NULL; }
    int *et = malloc(sizeof(int) * (size_t)k), *eo = malloc(sizeof(int) * (size_t)k);
    double *ed = calloc((size_t)k, sizeof *ed);
    for (int i = 0; i < k; i++) { et[i] = i; eo[i] = -1; }
    qarm_job *j = submit(r, thetas, k, k, et, eo, ed, shots, "QEXPECTN");
    free(et); free(eo); free(ed);
    return j;
}

/* the energies from the samples, with readout correction from the two calibration circuits */
static int collect(qarm_job *j)
{
    qarm_rt *r = j->r;
    char err[400];
    uint64_t **samples = calloc((size_t)j->ncirc, sizeof *samples);
    int shots = rq_results(r->rem, j->id, j->ncirc, samples, err, sizeof err);
    if (shots <= 0) { qarm_note("%s: job %s: %s", j->what, j->id, shots == 0 ? "no shots" : err); goto fail; }
    int n = r->n, cal = r->mitigate ? 2 : 0;
    long N = 1L << n;
    double inv[64][4];                                        /* per calibrated physical qubit, j->cal_q */
    for (int q = 0; q < 64; q++) { inv[q][0] = inv[q][3] = 1; inv[q][1] = inv[q][2] = 0; }
    if (cal) {
        const uint64_t *zero = samples[j->ncirc - 2], *one = samples[j->ncirc - 1];
        for (int q = 0; q < j->ncal; q++) {
            double e0 = 0, e1 = 0;
            for (int s = 0; s < shots; s++) { e0 += zero[s] >> q & 1; e1 += !(one[s] >> q & 1); }
            e0 /= shots;
            e1 /= shots;
            double a = 1 - e0, b = e1, c = e0, d = 1 - e1, det = a * d - b * c;   /* columns: prepared 0, 1 */
            if (fabs(det) > 0.2) { inv[q][0] = d / det; inv[q][1] = -b / det; inv[q][2] = -c / det; inv[q][3] = a / det; }
        }
    }
    double *p = malloc(sizeof *p * (size_t)N);
    for (int i = 0; i < j->k; i++) {
        double e = r->identity, var = 0;
        for (int g = 0; g < r->ngroups; g++) {
            int ci = i * r->ngroups + g;
            for (long b = 0; b < N; b++) p[b] = 0;
            for (int s = 0; s < shots; s++) p[samples[ci][s] & (uint64_t)(N - 1)] += 1.0 / shots;
            if (cal)
                for (int q = 0; q < n; q++) {
                    int k = 0;
                    while (k < j->ncal - 1 && j->cal_q[k] != j->final[(long)ci * n + q]) k++;
                    const double *m = inv[k];
                    long bit = 1L << q;
                    for (long b = 0; b < N; b++) {
                        if (b & bit) continue;
                        double p0 = p[b], p1 = p[b | bit];
                        p[b] = m[0] * p0 + m[1] * p1;
                        p[b | bit] = m[2] * p0 + m[3] * p1;
                    }
                }
            double mean, v;
            moments(r, &r->groups[g], p, &mean, &v);
            e += mean;
            var += v / shots;
        }
        j->e[i] = e;
        j->err[i] = sqrt(var);
    }
    free(p);
    for (int i = 0; i < j->ncirc; i++) free(samples[i]);
    free(samples);
    j->state = 1;
    return 1;
fail:
    for (int i = 0; i < j->ncirc; i++) free(samples[i]);
    free(samples);
    j->state = -1;
    return -1;
}

int qarm_rt_poll(qarm_job *j)
{
    if (!j) return -1;
    if (j->state) return j->state;
    char err[400];
    int s = rq_status(j->r->rem, j->id, err, sizeof err);
    if (s < 0) { qarm_note("%s: job %s: %s", j->what, j->id, err); j->state = -1; return -1; }
    if (s == 0) return 0;
    return collect(j);
}

static int wait_job(qarm_job *j)
{
    int s, waited = 0;
    while ((s = qarm_rt_poll(j)) == 0) {
        if (!waited++) qarm_note("%s: waiting for job %s on %s (it may be queued)", j->what, j->id, rq_device(j->r->rem));
        qarm_sleep(cfg.poll);
    }
    return s;
}

static void how(const qarm_job *j, char *buf, size_t len)
{
    if (REMOTE(j->r->backend)) snprintf(buf, len, "job %s, %.1f s", j->id, qarm_now() - j->t0);
    else snprintf(buf, len, "%s", j->r->where);
}

int qarm_rt_wait(qarm_job *j, double *e, double *err)
{
    if (!j) return -1;
    int s = wait_job(j);
    if (s > 0) {
        int m = 0;
        for (int i = 0; i < j->k; i++) {
            e[i] = j->e[i];
            if (err) err[i] = j->err[i];
            if (j->e[i] < j->e[m]) m = i;
        }
        char h[200];
        how(j, h, sizeof h);
        if (j->k == 1 && j->err[0] > 0)
            qarm_note("QEXPECT: E = %.6f +- %.6f Ha (%s)", j->e[0], j->err[0], h);
        else if (j->k == 1)
            qarm_note("QEXPECT: E = %.6f Ha (%s)", j->e[0], h);
        else
            qarm_note("QEXPECTN: %d energies (%s); lowest %.6f Ha", j->k, h, j->e[m]);
    }
    job_free(j);
    return s > 0 ? 1 : -1;
}

int qarm_rt_expect_n(qarm_rt *r, const double *thetas, int k, int shots, double *e, double *err)
{
    double *tmp = err ? NULL : malloc(sizeof *tmp * (size_t)(k > 0 ? k : 1));
    int s = qarm_rt_wait(qarm_rt_submit(r, thetas, k, shots), e, err ? err : tmp);
    free(tmp);
    return s;
}

/* QGRAD: exact by adjoint differentiation; measured by the parameter-shift rule, every shifted energy in one job:
 * dE/d(angle) = E(angle + pi/4) - E(angle - pi/4) for a Pauli rotation, (E(+pi/2) - E(-pi/2)) / 2 for RY and RZ */
int qarm_rt_grad(qarm_rt *r, const double *theta, int shots, double *e, double *grad)
{
    if (!r) { qarm_note("QGRAD: no problem loaded"); return -1; }
    if (r->backend == B_EXACT) {
        *e = qarm_sv_grad(&r->sv, &r->h, &r->a, theta, grad);
        double gn = 0;
        for (int p = 0; p < r->params; p++) gn += grad[p] * grad[p];
        qarm_note("QGRAD: E = %.9f Ha, |gradient| = %.3g (exact, adjoint)", *e, sqrt(gn));
        return 1;
    }
    int k = 1;
    for (int o = 0; o < r->nops; o++) k += 2 * qarm_sv_rot(r->ops[o].kind);
    int *et = calloc((size_t)k, sizeof(int)), *eo = malloc(sizeof(int) * (size_t)k);
    double *ed = calloc((size_t)k, sizeof *ed);
    eo[0] = -1;
    for (int o = 0, i = 1; o < r->nops; o++)
        if (qarm_sv_rot(r->ops[o].kind)) {
            double d = r->ops[o].kind == QARM_PAULI_ROT ? M_PI / 4 : M_PI / 2;
            eo[i] = o; ed[i++] = d;
            eo[i] = o; ed[i++] = -d;
        }
    qarm_job *j = submit(r, theta, 1, k, et, eo, ed, shots, "QGRAD");
    int s = j ? wait_job(j) : -1;
    if (s > 0) {
        *e = j->e[0];
        for (int p = 0; p < r->params; p++) grad[p] = 0;
        for (int o = 0, i = 1; o < r->nops; o++)
            if (qarm_sv_rot(r->ops[o].kind)) {
                double f = r->ops[o].kind == QARM_PAULI_ROT ? 1 : 0.5;
                grad[r->ops[o].param] += r->ops[o].scale * f * (j->e[i] - j->e[i + 1]);
                i += 2;
            }
        char h[200];
        how(j, h, sizeof h);
        qarm_note("QGRAD: E = %.6f Ha, %d shifted energies, parameter-shift rule (%s)", *e, k - 1, h);
    }
    job_free(j);
    free(et); free(eo); free(ed);
    return s > 0 ? 1 : -1;
}

/* ---------------------------------------------------------------- QCIRC, QRAND, QCAPS */
/* a qarm_circuit lowered (qarm_sv_lower) to libqarm's gate list */
static int lower_circuit(const qarm_circuit *c, qcirc *out, char *err, size_t len)
{
    if (!c || c->qubits < 1 || c->qubits > 64 || (c->gates && !c->g)) {
        snprintf(err, len, "not a circuit");
        return -1;
    }
    out->qubits = (int)c->qubits;
    qarm_op ops[16];
    for (uint32_t i = 0; i < c->gates; i++) {
        if (qarm_sv_is_table(c->g[i].kind)) {   /* 1.5: ORACLE, PHASE */
            const char *why = qarm_sv_table_check(&c->g[i], c->qubits);
            if (why) { snprintf(err, len, "gate %u (%s): %s", i, c->g[i].kind == QARM_G_ORACLE ? "ORACLE" : "PHASE", why); return -1; }
            const qarm_table *t = qarm_gate_table(&c->g[i]);
            qc_add_table(out, c->g[i].kind == QARM_G_ORACLE ? G_ORACLE : G_PHASE, c->g[i].q0, c->g[i].q1, (int)t->in_bits,
                         (int)t->out_bits, t->f, 0);
            continue;
        }
        if (!qarm_sv_gate_ok(&c->g[i], c->qubits)) {
            snprintf(err, len, "gate %u: kind %u on qubits %u %u %u of %u", i, c->g[i].kind, c->g[i].q0, c->g[i].q1,
                     c->g[i].q2, c->qubits);
            return -1;
        }
        int k = qarm_sv_lower(&c->g[i], ops);
        for (int j = 0; j < k; j++) {
            static const int map[] = {[QARM_X] = G_X, [QARM_H] = G_H, [QARM_CX] = G_CX, [QARM_CZ] = G_CZ,
                                      [QARM_RY] = G_RY, [QARM_RZ] = G_RZ};
            qc_add(out, map[ops[j].kind], ops[j].q0, ops[j].q1, ops[j].scale);
        }
    }
    return 0;
}

static int sample_local(const qcirc *c, int shots, uint64_t *samples, char *err, size_t len)
{
    long N = 1L << c->qubits;
    double *p = malloc(sizeof *p * (size_t)N);
    if (!p || qsv_probabilities(c, p, err, len) < 0) { free(p); if (!p) snprintf(err, len, "out of memory"); return -1; }
    for (long b = 1; b < N; b++) p[b] += p[b - 1];
    for (int s = 0; s < shots; s++) {
        double u = uniform() * p[N - 1];
        long lo = 0, hi = N - 1;
        while (lo < hi) { long mid = (lo + hi) / 2; if (u < p[mid]) hi = mid; else lo = mid + 1; }
        samples[s] = (uint64_t)lo;
    }
    free(p);
    return 0;
}

/* one circuit on the configured device, waited for; samples in logical bits */
static int sample_remote(qremote *open, const qcirc *c, int shots, uint64_t *samples, const char *what, char *where,
                      size_t wlen)
{
    char err[400], id[128];
    qremote *b = open ? open : rq_open(cfg.backend, cfg.opts, c->qubits, err, sizeof err);
    if (!b) { qarm_note("%s refused: %s: %s", what, rq_kind(cfg.backend), err); return -1; }
    int *final = malloc(sizeof *final * (size_t)c->qubits), twoq = 0, rc = -1;
    char *qasm = rq_qasm(b, c, final, &twoq);
    double t0 = qarm_now();
    if (!rq_submit(b, &qasm, 1, shots, id, sizeof id, err, sizeof err)) {      /* 1 sent, 0 not */
        qarm_note("%s: %s: %s", what, rq_kind(b->kind), err);
        goto done;
    }
    int s, waited = 0;
    while ((s = rq_status(b, id, err, sizeof err)) == 0) {
        if (!waited++) qarm_note("%s: waiting for job %s on %s (it may be queued)", what, id, rq_device(b));
        qarm_sleep(cfg.poll);
    }
    if (s < 0) { qarm_note("%s: job %s: %s", what, id, err); goto done; }
    uint64_t *got = NULL;
    int n = rq_results(b, id, 1, &got, err, sizeof err);
    if (n <= 0) { qarm_note("%s: job %s: %s", what, id, n == 0 ? "no shots" : err); free(got); goto done; }
    for (int i = 0; i < shots; i++) samples[i] = got[i % n];
    free(got);
    snprintf(where, wlen, "%s (job %s, %d two-qubit gates after transpiling, %.1f s)", rq_device(b), id, twoq,
             qarm_now() - t0);
    rc = 1;
done:
    free(qasm);
    free(final);
    if (!open) rq_close(b);
    return rc;
}

int qarm_rt_circuit(const qarm_circuit *c, int shots, uint64_t *samples)
{
    config();
    char err[300], where[300];
    qcirc q = {0};
    int rc = -1;
    if (shots < 1 || !samples) { qarm_note("QCIRC refused: %d shots", shots); return -1; }
    if (lower_circuit(c, &q, err, sizeof err) < 0) { qarm_note("QCIRC refused: %s", err); goto done; }
    int twoq = 0, tables = qc_tables(&q);
    for (uint32_t i = 0; i < c->gates; i++) twoq += c->g[i].kind >= QARM_G_CX && !qarm_sv_is_table(c->g[i].kind);
    if (REMOTE(cfg.backend) && tables) {
        qarm_note("QCIRC refused: %d table %s (ORACLE, PHASE): the %s backend does not take them yet; exact and simulator "
                  "do", tables, tables == 1 ? "oracle" : "oracles", rq_kind(cfg.backend));
        goto done;
    }
    if (REMOTE(cfg.backend)) {
        rc = sample_remote(NULL, &q, shots, samples, "QCIRC", where, sizeof where);
    } else {
        if (sample_local(&q, shots, samples, err, sizeof err) < 0) { qarm_note("QCIRC refused: %s", err); goto done; }
        snprintf(where, sizeof where, "the state vector");
        rc = 1;
    }
    if (rc >= 0) {
        char tab[48] = "";
        if (tables) snprintf(tab, sizeof tab, ", %d table %s", tables, tables == 1 ? "oracle" : "oracles");
        qarm_note("QCIRC: %u qubits, %u gates (%d multi-qubit%s), %d shots on %s", c->qubits, c->gates, twoq, tab, shots,
                  where);
    }
done:
    qc_free(&q);
    return rc;
}

/* ---------------------------------------------------------------- QDCIRC (1.3) */
static double uniform_ctx(void *ctx) { (void)ctx; return uniform(); }

int qarm_rt_dcircuit(const qarm_dcircuit *c, int shots, uint64_t *out)
{
    config();
    uint32_t bad;
    const char *why = qarm_sv_dcheck(c, &bad);
    if (shots < 1 || !out) { qarm_note("QDCIRC refused: %d shots", shots); return -1; }
    if (why) {
        if (c && c->gates && c->g && bad < c->gates) qarm_note("QDCIRC refused: gate %u: %s", bad, why);
        else qarm_note("QDCIRC refused: %s", why);
        return -1;
    }
    int meas = 0, resets = 0, parities = 0, conds = 0, tables = 0, rc = -1;
    for (uint32_t i = 0; i < c->gates; i++) {
        tables += qarm_sv_is_table(c->g[i].kind);
        meas += c->g[i].kind == QARM_G_MEASURE;
        resets += c->g[i].kind == QARM_G_RESET;
        parities += c->g[i].kind == QARM_G_PARITY;
        conds += c->g[i].reserved != 0;
    }
    char where[300];
    if (REMOTE(cfg.backend) && tables) {
        qarm_note("QDCIRC refused: %d table %s (ORACLE, PHASE): the %s backend does not take them yet; exact and simulator "
                  "do", tables, tables == 1 ? "oracle" : "oracles", rq_kind(cfg.backend));
        return -1;
    }
    if (REMOTE(cfg.backend)) {
        qcirc q = {0};
        q.qubits = (int)c->qubits;
        q.clbits = (int)c->clbits;
        qarm_op ops[16];
        for (uint32_t i = 0; i < c->gates; i++) {
            const qarm_gate *g = &c->g[i];
            if (g->kind == QARM_G_MEASURE) { qc_add_if(&q, G_MEASURE, g->q0, g->q1, 0, g->reserved); continue; }
            if (g->kind == QARM_G_RESET) { qc_add_if(&q, G_RESET, g->q0, 0, 0, g->reserved); continue; }
            if (g->kind == QARM_G_PARITY) {
                qc_add_parity(&q, g->q0, qarm_sv_parity_mask(g, c->clbits), g->reserved);
                continue;
            }
            int k = qarm_sv_lower(g, ops);
            for (int j = 0; j < k; j++) {
                static const int map[] = {[QARM_X] = G_X, [QARM_H] = G_H, [QARM_CX] = G_CX, [QARM_CZ] = G_CZ,
                                          [QARM_RY] = G_RY, [QARM_RZ] = G_RZ};
                qc_add_if(&q, map[ops[j].kind], ops[j].q0, ops[j].q1, ops[j].scale, g->reserved);
            }
        }
        rc = sample_remote(NULL, &q, shots, out, "QDCIRC", where, sizeof where);
        qc_free(&q);
    } else {
        if (c->qubits > MAX_QUBITS || qarm_sv_dwork(c, shots) > QARM_SV_D_WORK) {
            qarm_note("QDCIRC refused: %u qubits and %d shots: more than the simulator takes (%d qubits, %.0e amplitude "
                      "updates)", c->qubits, shots, MAX_QUBITS, QARM_SV_D_WORK);
            return -1;
        }
        long N = 1L << c->qubits;
        double *buf = malloc(sizeof *buf * 4 * (size_t)N);
        if (!buf) { qarm_note("QDCIRC refused: out of memory"); return -1; }
        qarm_sv s = {(int)c->qubits, buf, buf + N, buf + 2 * N, buf + 3 * N, NULL, NULL};
        qarm_sv_dynamic(&s, c, shots, out, uniform_ctx, NULL);
        free(buf);
        snprintf(where, sizeof where, "the state vector (one trajectory per shot)");
        rc = 1;
    }
    char par[40] = "";
    if (parities) snprintf(par, sizeof par, "%d %s, ", parities, parities == 1 ? "parity" : "parities");
    if (rc > 0)
        qarm_note("QDCIRC: %u qubits, %u classical bits, %u gates (%d measurements, %d resets, %s%d conditional), %d "
                  "shots on %s", c->qubits, c->clbits, c->gates, meas, resets, par, conds, shots, where);
    return rc;
}

int qarm_rt_rand(void *buf, int n)
{
    config();
    if (n < 1 || !buf) return -1;
    uint8_t *out = buf;
    if (REMOTE(cfg.backend)) {
        qcirc q = {0};
        q.qubits = 8;
        for (int i = 0; i < 8; i++) qc_add(&q, G_H, i, 0, 0);
        uint64_t *s = malloc(sizeof *s * (size_t)n);
        char where[300];
        int rc = sample_remote(NULL, &q, n, s, "QRAND", where, sizeof where);
        qc_free(&q);
        if (rc > 0) {
            for (int i = 0; i < n; i++) out[i] = (uint8_t)s[i];
            free(s);
            int hw = cfg_hardware();
            qarm_note("QRAND: %d bytes from H on 8 qubits, measured on %s%s", n, where,
                      hw ? "" : " (not declared quantum hardware: \"hardware\": true in config.json's options)");
            return hw;
        }
        free(s);
        return -1;
    }
    for (int i = 0; i < n; i++) out[i] = (uint8_t)(uniform() * 256);
    qarm_note("QRAND: %d bytes, pseudo-random (the %s backend has no quantum randomness)", n,
              cfg.backend == B_EXACT ? "exact" : "simulator");
    return 0;
}

int qarm_rt_caps(qarm_capabilities *caps)
{
    config();
    if (!caps) return -1;
    memset(caps, 0, sizeof *caps);
    caps->version = 1;
    caps->features = QARM_F_VQE | QARM_F_CIRC | QARM_F_RAND | QARM_F_CAPS | QARM_F_VSAMPLE | QARM_F_ASYNC
                     | QARM_F_EVOLVE | QARM_F_LINDBLAD | QARM_F_DCIRC | QARM_F_PARITY;   /* natively */
    if (!REMOTE(cfg.backend)) caps->features |= QARM_F_TABLE;                     /* 1.5: on the state vector */
    caps->qubits = MAX_QUBITS;
    const char *name = cfg.backend == B_EXACT ? "exact" : cfg.backend == B_SIMULATOR ? "simulator" : rq_kind(cfg.backend);
    if (REMOTE(cfg.backend)) {
        caps->flags = (cfg_hardware() ? QARM_CAPS_HARDWARE : 0) | QARM_CAPS_MEASURED | QARM_CAPS_ASYNC;
        const char *dev = qj_str(qj_get(cfg.opts, "device"), NULL);
        if (!dev) dev = qj_str(qj_get(cfg.opts, "backend"), NULL);
        if (!dev) dev = qj_str(qj_get(cfg.opts, "resource"), NULL);
        snprintf(caps->backend, sizeof caps->backend, "libqarm: %s %s", name,
                 dev ? dev : cfg.backend == B_QDMI ? "(the session's device)" : cfg.backend == B_QRMI ? "(the job's QPU)" : "(least busy)");
    } else {
        caps->flags = cfg.backend == B_SIMULATOR ? QARM_CAPS_MEASURED : 0;
        snprintf(caps->backend, sizeof caps->backend, "libqarm: %s", name);
    }
    return 1;
}

int qarm_rt_vsample(qarm_rt *r, const double *theta, int shots, uint64_t *samples)
{
    if (!r || shots < 1 || !samples) { qarm_note("QVSAMPLE refused: %d shots", shots); return -1; }
    char where[300];
    if (REMOTE(r->backend)) {
        qcirc c = {0};
        circuit(r, theta, -1, 0, NULL, &c);
        int rc = sample_remote(r->rem, &c, shots, samples, "QVSAMPLE", where, sizeof where);
        qc_free(&c);
        if (rc < 0) return -1;
    } else {
        prepare(r, theta, -1, 0);
        long N = 1L << r->n;
        double *p = r->sv.tr;
        for (long b = 0; b < N; b++) p[b] = (b ? p[b - 1] : 0) + r->sv.re[b] * r->sv.re[b] + r->sv.im[b] * r->sv.im[b];
        for (int s = 0; s < shots; s++) {
            double u = uniform() * p[N - 1];
            long lo = 0, hi = N - 1;
            while (lo < hi) { long mid = (lo + hi) / 2; if (u < p[mid]) hi = mid; else lo = mid + 1; }
            samples[s] = (uint64_t)lo;
        }
        snprintf(where, sizeof where, "the state vector");
    }
    qarm_note("QVSAMPLE: %d qubits, %d shots of the ansatz state on %s", r->n, shots, where);
    return 1;
}

/* ---------------------------------------------------------------- QEVOLVE (docs/qarm_isa.md 6.6)
 * exact: the plan on the state vector (exact by default, any product formula, qDRIFT). simulator and ibm: the plan's
 * product formula as one ansatz table of r steps with theta[0] = t / r, so that every time is one QEXPECTN batch
 * (one job on a QPU); the observable's measurement bases as for QEXPECT */
#define EVOLVE_MAX_OPS 1000000
#define EVOLVE_MEASURED_SEQUENCES 16             /* qDRIFT's circuits on a measured backend when shots = 0 */
static const char *method_name(uint32_t m)
{
    return m == QARM_EV_EXACT ? "exact (Taylor series)" : m == QARM_EV_PRODUCT ? "product formula" : "qDRIFT";
}

int qarm_rt_evolve(const qarm_evolution *e, double *out, double *bound, double *err, uint32_t *how, uint64_t *steps)
{
    config();
    const char *why = qarm_ev_check(e);
    if (why) { qarm_note("QEVOLVE refused: %s", why); return -1; }
    if (e->h->qubits > MAX_QUBITS) { qarm_note("QEVOLVE refused: %u qubits, at most %d", e->h->qubits, MAX_QUBITS); return -1; }
    int exact = cfg.backend == B_EXACT;
    qarm_ev_plan_t p;
    if (qarm_ev_plan(e, exact, exact ? 0 : 1e300, &p) < 0) { qarm_note("QEVOLVE refused: %s", p.why); return -1; }
    double se = 0;
    int rc;
    uint32_t k = e->k;
    if (exact) {
        long N = 1L << e->h->qubits;
        double *buf = malloc(sizeof *buf * 6 * (size_t)N);
        if (!buf) { qarm_note("QEVOLVE refused: no memory for %u qubits", e->h->qubits); return -1; }
        qarm_sv s = {(int)e->h->qubits, buf, buf + N, buf + 2 * N, buf + 3 * N, buf + 4 * N, buf + 5 * N};
        const char *seed = qarm_env("QCPU_SEED");
        p.seed = seed ? strtoull(seed, NULL, 10) : (uint64_t)(qarm_now() * 1e6);
        rc = qarm_sv_evolve(&s, e, &p, out, &se) < 0 ? -1 : 0;
        free(buf);
        if (rc < 0) { qarm_note("QEVOLVE refused: no memory"); return -1; }
    } else if (p.method == QARM_EV_QDRIFT) {
        /* R random sequences, each one circuit with theta[0] = t / N for every time: one QEXPECTN batch each. The
         * mean over the sequences estimates the qDRIFT channel's <O>; their spread, with the shot noise in it,
         * gives the standard error */
        uint32_t R = e->shots ? e->shots : EVOLVE_MEASURED_SEQUENCES;
        if (p.steps > EVOLVE_MAX_OPS || R > 1000) {
            qarm_note("QEVOLVE refused: qDRIFT with %llu samples and %u sequences: more than %d operations or 1000 circuits",
                      (unsigned long long)p.steps, R, EVOLVE_MAX_OPS);
            return -1;
        }
        const char *seed = qarm_env("QCPU_SEED");
        uint64_t st = seed ? strtoull(seed, NULL, 10) : (uint64_t)(qarm_now() * 1e6);
        qarm_op *ops = malloc(sizeof *ops * (p.steps + 1));
        double *th = malloc(sizeof *th * k), *errs = malloc(sizeof *errs * k), *v = malloc(sizeof *v * k),
               *sum = calloc(k, sizeof *sum), *sum2 = calloc(k, sizeof *sum2);
        rc = ops && th && errs && v && sum && sum2 ? 1 : -1;
        for (uint32_t i = 0; rc > 0 && i < k; i++) th[i] = e->t[i] / (double)p.steps;   /* read before out is written */
        for (uint32_t q = 0; rc > 0 && q < R; q++) {
            long n = qarm_ev_qdrift_table(e->h, p.steps, &st, ops, (uint32_t)p.steps + 1);
            qarm_ansatz a = {e->h->qubits, 1, (uint32_t)(n > 0 ? n : 0), 0, e->init, ops};
            qarm_rt *r = NULL;
            if (n < 0 || qarm_rt_load(e->o, &a, &r) < 0 || qarm_rt_expect_n(r, th, (int)k, 0, v, errs) <= 0) rc = -1;
            for (uint32_t i = 0; rc > 0 && i < k; i++) { sum[i] += v[i]; sum2[i] += v[i] * v[i]; if (R == 1 && errs[i] > se) se = errs[i]; }
            qarm_rt_free(r);
        }
        for (uint32_t i = 0; rc > 0 && i < k; i++) {
            out[i] = sum[i] / R;
            if (R > 1) {
                double var = (sum2[i] - sum[i] * sum[i] / R) / (R - 1), s1 = var > 0 ? sqrt(var / R) : 0;
                if (s1 > se) se = s1;
            }
        }
        free(ops); free(th); free(errs); free(v); free(sum); free(sum2);
        if (rc < 0) { qarm_note("QEVOLVE refused: the backend did not run the evolution"); return -1; }
        p.sequences = R;
    } else {
        if ((double)p.steps * p.ops > EVOLVE_MAX_OPS) {
            qarm_note("QEVOLVE refused: %llu steps of %.0f rotations: deeper than %d operations",
                      (unsigned long long)p.steps, p.ops, EVOLVE_MAX_OPS);
            return -1;
        }
        uint32_t cap = (uint32_t)((double)p.steps * p.ops) + 1;
        qarm_op *ops = malloc(sizeof *ops * cap);
        double *th = malloc(sizeof *th * k), *errs = malloc(sizeof *errs * k);
        long n = ops && th && errs ? qarm_ev_steps_table(e->h, (int)p.order, p.steps, ops, cap) : -1;
        qarm_rt *r = NULL;
        rc = -1;
        if (n >= 0) {
            qarm_ansatz a = {e->h->qubits, 1, (uint32_t)n, 0, e->init, ops};
            for (uint32_t i = 0; i < k; i++) th[i] = e->t[i] / (double)p.steps;   /* read before out is written */
            if (qarm_rt_load(e->o, &a, &r) >= 0 && qarm_rt_expect_n(r, th, (int)k, (int)e->shots, out, errs) > 0) {
                rc = 1;
                for (uint32_t i = 0; i < k; i++) if (errs[i] > se) se = errs[i];
            }
        }
        qarm_rt_free(r);
        free(ops); free(th); free(errs);
        if (rc < 0) { qarm_note("QEVOLVE refused: the backend did not run the evolution"); return -1; }
    }
    char ord[32] = "";
    if (p.method == QARM_EV_PRODUCT) snprintf(ord, sizeof ord, " of order %u", p.order);
    qarm_note("QEVOLVE: %u qubits, %u terms, %u time%s: %s%s, %llu %s; error bound %.3g%s", e->h->qubits, e->h->terms,
              k, k == 1 ? "" : "s", method_name(p.method), ord, (unsigned long long)p.steps,
              p.method == QARM_EV_EXACT ? "segments" : p.method == QARM_EV_PRODUCT ? "steps" : "samples per sequence",
              p.bound, exact ? "" : " (on a measured backend, plus shot noise)");
    if (p.method == QARM_EV_QDRIFT)
        qarm_note("QEVOLVE: qDRIFT's %u random sequences%s; standard error %.3g", p.sequences,
                  exact ? "" : ", one circuit each, every time in its batch", se);
    *bound = p.bound;
    *err = se;
    *how = p.method | p.order << 8;
    *steps = p.steps;
    return rc;
}

/* ---------------------------------------------------------------- QLINDBLAD (docs/qarm_isa.md 6.7)
 * on the exact backend: the density matrix (exact, or a product formula) up to 10 qubits, trajectories above */
int qarm_rt_lindblad(const qarm_lindblad *l, double *out, double *bound, double *err, uint32_t *how, uint64_t *steps)
{
    config();
    const char *why = qarm_lb_check(l);
    if (why) { qarm_note("QLINDBLAD refused: %s", why); return -1; }
    if (l->e.h->qubits > MAX_QUBITS) { qarm_note("QLINDBLAD refused: %u qubits, at most %d", l->e.h->qubits, MAX_QUBITS); return -1; }
    qarm_lb_plan_t p;
    if (qarm_lb_plan(l, cfg.backend == B_EXACT, 0, &p) < 0) { qarm_note("QLINDBLAD refused: %s", p.why); return -1; }
    const char *seed = qarm_env("QCPU_SEED");
    p.seed = seed ? strtoull(seed, NULL, 10) : (uint64_t)(qarm_now() * 1e6);
    qarm_dm dm;
    qarm_sv s;
    double *mem = NULL, se = 0;
    if (qarm_lb_alloc(l, &p, &dm, &s, &mem) < 0 || qarm_lb_run(&dm, &s, l, &p, out, &se) < 0) {
        free(mem);
        qarm_note("QLINDBLAD refused: no memory for %u qubits", l->e.h->qubits);
        return -1;
    }
    free(mem);
    char ord[48] = "";
    if (p.method == QARM_EV_PRODUCT)
        snprintf(ord, sizeof ord, " %s, %llu steps", p.order == 1 ? "Lie-Trotter" : "Strang", (unsigned long long)p.steps);
    qarm_note("QLINDBLAD: %u qubits, %u terms, %u jump operators, %u time%s: %s%s%s; error bound %.3g", l->e.h->qubits,
              l->e.h->terms, l->jumps->terms, l->e.k, l->e.k == 1 ? "" : "s",
              p.method == QARM_EV_EXACT ? "exact (the density matrix)" : p.dm ? "on the density matrix," : "by trajectories,", ord,
              p.dm ? "" : "", p.bound);
    if (!p.dm) qarm_note("QLINDBLAD: %u trajectories; standard error %.3g", p.trajectories, se);
    *bound = p.bound;
    *err = se;
    *how = p.method | p.order << 8;
    *steps = p.steps;
    return 0;
}

/* ---------------------------------------------------------------- the library itself (qarm_lib_*) */
uint32_t qarm_lib_version(void) { return QARM_LIB_VERSION; }
uint32_t qarm_lib_isa(void) { return (uint32_t)QARM_ISA_VERSION_MAJOR << 8 | QARM_ISA_VERSION_MINOR; }

int qarm_lib_set(const char *name, const char *value)
{
    if (!name || !*name) { qarm_note("qarm_lib_set: no name"); return -1; }
    int conf = !strcmp(name, "QARM_CONFIG") || !strcmp(name, "QARM_BACKEND");
    if (conf && g_live) {
        qarm_note("qarm_lib_set(%s): a problem is loaded; free it first (qarm_rt_free)", name);
        return -1;
    }
    if (qarm_env_set(name, value) < 0) { qarm_note("qarm_lib_set(%s): too many settings, or too long a name", name); return -1; }
    if (conf && cfg.loaded) {                        /* read again at the next call */
        qj_free(cfg.doc);
        memset(&cfg, 0, sizeof cfg);
    }
    return 0;
}

const char *qarm_lib_get(const char *name) { return name ? qarm_env(name) : NULL; }

const char *qarm_lib_backend(void)
{
    config();
    switch (cfg.backend) {
    case B_SIMULATOR: return "simulator";
    case B_IBM: return "ibm";
    case B_QDMI: return "qdmi";
    default: return "exact";
    }
}

void qarm_lib_on_message(qarm_lib_message_fn fn, void *user) { qarm_note_to(fn, user); }
const char *qarm_lib_last_message(void) { return qarm_note_last(); }
