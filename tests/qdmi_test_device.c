/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * A QDMI device for testing libqarm's qdmi backend (runtime/libqarm/qarm_qdmi.c): an ideal state-vector simulator
 * behind the QDMI device interface (prefix QARMTEST), loaded by a QDMI driver like any device library.
 *
 * It checks what a real device would refuse. A program must use only the device's operations, only physical qubits
 * that exist, and two-qubit gates only on coupled sites; and it must not use the one broken coupler, which the
 * device reports with fidelity 0.3. A refused program fails its job, and the reason goes to stderr. The device's
 * site indices start at 100 and step by 3, so a client that confuses positions with indices fails.
 *
 * Environment:
 *   QARMTEST_TOPOLOGY  grid:RxC (default grid:4x4), line:N, or all:N (every pair coupled, no coupling map)
 *   QARMTEST_GATES     its operations, comma-separated (default cz,rz,sx,measure)
 *   QARMTEST_FORMAT    qasm3 (default), qasm2, or both
 * Shots are strings with c[n-1] first, as OpenQASM prints a register. Static circuits (measurements only at the
 * end) are simulated once and sampled; dynamic ones (mid-circuit measurement, reset, if, XOR of bits) shot by shot.
 *
 * Build: cc -shared -fPIC -iquote runtime/libqarm/qdmi tests/qdmi_test_device.c -o libqarmtest_device.so -lm */
#include "qdmi/constants.h"
#include "qdmi/types.h"
#include <ctype.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif
#define MAXQ 64                                   /* sites */
#define MAXU 22                                   /* qubits a program may use */

struct QDMI_Site_impl_d { int pos; };
struct QDMI_Operation_impl_d { char name[16]; int qubits, params; };
typedef struct QDMI_Device_Session_impl_d *QDMI_Device_Session;
typedef struct QDMI_Device_Job_impl_d *QDMI_Device_Job;
struct QDMI_Device_Session_impl_d { int init; };

static struct QDMI_Site_impl_d SITES[MAXQ];
static struct QDMI_Operation_impl_d OPS[8];
static int nsites, nops, ncoupled, all_pairs, fmt_q3 = 1, fmt_q2;
static int coupled[MAXQ * 8][2];
static const int BROKEN[2] = {0, 1};             /* positions; fidelity 0.3 */

static int index_of(int pos) { return 100 + 3 * pos; }
static int pos_of_index(int idx) { return idx >= 100 && (idx - 100) % 3 == 0 && (idx - 100) / 3 < nsites ? (idx - 100) / 3 : -1; }
static int is_coupled(int a, int b)
{
    if (all_pairs) return a != b;
    for (int i = 0; i < ncoupled; i++)
        if ((coupled[i][0] == a && coupled[i][1] == b) || (coupled[i][0] == b && coupled[i][1] == a)) return 1;
    return 0;
}
static int is_broken(int a, int b) { return (a == BROKEN[0] && b == BROKEN[1]) || (a == BROKEN[1] && b == BROKEN[0]); }
static int have_op(const char *n) { for (int i = 0; i < nops; i++) if (!strcmp(OPS[i].name, n)) return 1; return 0; }

static void couple(int a, int b) { if (ncoupled < MAXQ * 8) { coupled[ncoupled][0] = a; coupled[ncoupled][1] = b; ncoupled++; } }

EXPORT int QARMTEST_QDMI_device_initialize(void)
{
    const char *top = getenv("QARMTEST_TOPOLOGY"), *gates = getenv("QARMTEST_GATES"), *fmt = getenv("QARMTEST_FORMAT");
    int r = 4, c = 4;
    nsites = 0; ncoupled = 0; all_pairs = 0; nops = 0;
    if (top && !strncmp(top, "line:", 5)) { nsites = atoi(top + 5); for (int i = 0; i + 1 < nsites; i++) couple(i, i + 1); }
    else if (top && !strncmp(top, "all:", 4)) { nsites = atoi(top + 4); all_pairs = 1; }
    else {
        if (top && !strncmp(top, "grid:", 5)) sscanf(top + 5, "%dx%d", &r, &c);
        nsites = r * c;
        for (int i = 0; i < r; i++)
            for (int j = 0; j < c; j++) {
                if (j + 1 < c) couple(i * c + j, i * c + j + 1);
                if (i + 1 < r) couple(i * c + j, (i + 1) * c + j);
            }
    }
    if (nsites < 2 || nsites > MAXQ) return QDMI_ERROR_FATAL;
    for (int p = 0; p < nsites; p++) SITES[p].pos = p;
    char list[200];
    snprintf(list, sizeof list, "%s", gates && *gates ? gates : "cz,rz,sx,measure");
    for (char *t = strtok(list, ","); t && nops < 8; t = strtok(NULL, ",")) {
        snprintf(OPS[nops].name, sizeof OPS[nops].name, "%s", t);
        OPS[nops].qubits = !strcmp(t, "cz") || !strcmp(t, "cx") ? 2 : 1;
        OPS[nops].params = t[0] == 'r' && t[1] && t[1] != 'e' ? 1 : 0;   /* rz, rx, ry; not reset */
        nops++;
    }
    fmt_q3 = !fmt || !strcmp(fmt, "qasm3") || !strcmp(fmt, "both");
    fmt_q2 = fmt && (!strcmp(fmt, "qasm2") || !strcmp(fmt, "both"));
    return QDMI_SUCCESS;
}
EXPORT int QARMTEST_QDMI_device_finalize(void) { return QDMI_SUCCESS; }

EXPORT int QARMTEST_QDMI_device_session_alloc(QDMI_Device_Session *s)
{
    if (!s) return QDMI_ERROR_INVALIDARGUMENT;
    *s = calloc(1, sizeof **s);
    return *s ? QDMI_SUCCESS : QDMI_ERROR_OUTOFMEM;
}
EXPORT int QARMTEST_QDMI_device_session_set_parameter(QDMI_Device_Session s, QDMI_Device_Session_Parameter p, size_t size,
                                                      const void *v)
{
    (void)size; (void)v;
    if (!s) return QDMI_ERROR_INVALIDARGUMENT;
    return p == QDMI_DEVICE_SESSION_PARAMETER_TOKEN ? QDMI_SUCCESS : QDMI_ERROR_NOTSUPPORTED;
}
EXPORT int QARMTEST_QDMI_device_session_init(QDMI_Device_Session s) { if (!s) return QDMI_ERROR_INVALIDARGUMENT; s->init = 1; return QDMI_SUCCESS; }
EXPORT void QARMTEST_QDMI_device_session_free(QDMI_Device_Session s) { free(s); }

static int put(const void *src, size_t n, size_t size, void *value, size_t *size_ret)
{
    if (value) { if (size < n) return QDMI_ERROR_INVALIDARGUMENT; memcpy(value, src, n); }
    if (size_ret) *size_ret = n;
    return QDMI_SUCCESS;
}
static int put_str(const char *s, size_t size, void *value, size_t *size_ret) { return put(s, strlen(s) + 1, size, value, size_ret); }

EXPORT int QARMTEST_QDMI_device_session_query_device_property(QDMI_Device_Session s, QDMI_Device_Property prop, size_t size,
                                                              void *value, size_t *size_ret)
{
    if (!s || !s->init) return QDMI_ERROR_BADSTATE;
    switch (prop) {
    case QDMI_DEVICE_PROPERTY_NAME: return put_str("qarm-test-device", size, value, size_ret);
    case QDMI_DEVICE_PROPERTY_VERSION: return put_str("1.0", size, value, size_ret);
    case QDMI_DEVICE_PROPERTY_LIBRARYVERSION: return put_str("1.4.0", size, value, size_ret);
    case QDMI_DEVICE_PROPERTY_STATUS: { QDMI_Device_Status st = QDMI_DEVICE_STATUS_IDLE; return put(&st, sizeof st, size, value, size_ret); }
    case QDMI_DEVICE_PROPERTY_QUBITSNUM: { size_t n = (size_t)nsites; return put(&n, sizeof n, size, value, size_ret); }
    case QDMI_DEVICE_PROPERTY_SITES: {
        QDMI_Site l[MAXQ];
        for (int p = 0; p < nsites; p++) l[p] = &SITES[p];
        return put(l, sizeof(QDMI_Site) * (size_t)nsites, size, value, size_ret);
    }
    case QDMI_DEVICE_PROPERTY_OPERATIONS: {
        QDMI_Operation l[8];
        for (int i = 0; i < nops; i++) l[i] = &OPS[i];
        return put(l, sizeof(QDMI_Operation) * (size_t)nops, size, value, size_ret);
    }
    case QDMI_DEVICE_PROPERTY_COUPLINGMAP: {
        if (all_pairs) return QDMI_ERROR_NOTSUPPORTED;
        QDMI_Site l[MAXQ * 16];
        for (int i = 0; i < ncoupled; i++) { l[2 * i] = &SITES[coupled[i][0]]; l[2 * i + 1] = &SITES[coupled[i][1]]; }
        return put(l, sizeof(QDMI_Site) * 2 * (size_t)ncoupled, size, value, size_ret);
    }
    case QDMI_DEVICE_PROPERTY_SUPPORTEDPROGRAMFORMATS: {
        QDMI_Program_Format f[2];
        int n = 0;
        if (fmt_q3) f[n++] = QDMI_PROGRAM_FORMAT_QASM3;
        if (fmt_q2) f[n++] = QDMI_PROGRAM_FORMAT_QASM2;
        return put(f, sizeof *f * (size_t)n, size, value, size_ret);
    }
    default: return QDMI_ERROR_NOTSUPPORTED;
    }
}

EXPORT int QARMTEST_QDMI_device_session_query_site_property(QDMI_Device_Session s, QDMI_Site site, QDMI_Site_Property prop,
                                                            size_t size, void *value, size_t *size_ret)
{
    if (!s || !site) return QDMI_ERROR_INVALIDARGUMENT;
    if (prop == QDMI_SITE_PROPERTY_INDEX) { size_t i = (size_t)index_of(site->pos); return put(&i, sizeof i, size, value, size_ret); }
    if (prop == QDMI_SITE_PROPERTY_ISZONE) { bool z = false; return put(&z, sizeof z, size, value, size_ret); }
    return QDMI_ERROR_NOTSUPPORTED;
}

EXPORT int QARMTEST_QDMI_device_session_query_operation_property(QDMI_Device_Session s, QDMI_Operation op, size_t ns,
                                                                 const QDMI_Site *sites, size_t np, const double *params,
                                                                 QDMI_Operation_Property prop, size_t size, void *value,
                                                                 size_t *size_ret)
{
    (void)np; (void)params;
    if (!s || !op) return QDMI_ERROR_INVALIDARGUMENT;
    switch (prop) {
    case QDMI_OPERATION_PROPERTY_NAME: return put_str(op->name, size, value, size_ret);
    case QDMI_OPERATION_PROPERTY_QUBITSNUM: { size_t n = (size_t)op->qubits; return put(&n, sizeof n, size, value, size_ret); }
    case QDMI_OPERATION_PROPERTY_PARAMETERSNUM: { size_t n = (size_t)op->params; return put(&n, sizeof n, size, value, size_ret); }
    case QDMI_OPERATION_PROPERTY_FIDELITY: {
        double f;
        if (op->qubits == 2) {
            if (ns != 2 || !sites) return QDMI_ERROR_NOTSUPPORTED;       /* per coupler only */
            int a = sites[0]->pos, b = sites[1]->pos;
            if (!is_coupled(a, b)) return QDMI_ERROR_INVALIDARGUMENT;
            f = is_broken(a, b) ? 0.3 : 0.995 - 0.001 * ((a * 7 + b * 3) % 10);
        } else if (!strcmp(op->name, "measure")) {
            if (ns != 1 || !sites) return QDMI_ERROR_NOTSUPPORTED;
            f = 0.985 - 0.002 * (sites[0]->pos % 7);
        } else
            f = 0.9995;
        return put(&f, sizeof f, size, value, size_ret);
    }
    default: return QDMI_ERROR_NOTSUPPORTED;
    }
}

/* ---- programs ---- */
enum { OP_GATE, OP_MEAS, OP_RESET, OP_XOR };
typedef struct { int kind, g, a, b, dst, n, cb[8], cv[8]; double angle; uint64_t mask; } op_t;
typedef struct { op_t *ops; int nops, cap, nbits, used[MAXU], nused, dynamic; char err[200]; } prog_t;

static void skip(const char **p) { while (**p && isspace((unsigned char)**p)) (*p)++; }
static int eat(const char **p, const char *s) { skip(p); size_t n = strlen(s); if (strncmp(*p, s, n)) return 0; *p += n; return 1; }

/* a qubit: $index (OpenQASM 3) or q[position]; returns its slot among the qubits used, or -1 */
static int qubit(prog_t *pr, const char **p, int q2)
{
    skip(p);
    int pos;
    if (!q2 && **p == '$') { (*p)++; pos = pos_of_index((int)strtol(*p, (char **)p, 10)); }
    else if (q2 && eat(p, "q[")) { pos = (int)strtol(*p, (char **)p, 10); if (!eat(p, "]") || pos >= nsites) pos = -1; }
    else { snprintf(pr->err, sizeof pr->err, "a qubit expected at \"%.20s\"", *p); return -1; }
    if (pos < 0) { snprintf(pr->err, sizeof pr->err, "no such site at \"%.20s\"", *p); return -1; }
    for (int i = 0; i < pr->nused; i++) if (pr->used[i] == pos) return i;
    if (pr->nused == MAXU) { snprintf(pr->err, sizeof pr->err, "more than %d qubits used", MAXU); return -1; }
    pr->used[pr->nused] = pos;
    return pr->nused++;
}

static op_t *add(prog_t *pr)
{
    if (pr->nops == pr->cap) { pr->cap = pr->cap ? 2 * pr->cap : 64; pr->ops = realloc(pr->ops, sizeof *pr->ops * (size_t)pr->cap); }
    op_t *o = &pr->ops[pr->nops++];
    memset(o, 0, sizeof *o);
    return o;
}

static int stmts(prog_t *pr, const char **p, int q2, int n, const int *cb, const int *cv, int closing);

static int stmt(prog_t *pr, const char **p, int q2, int n, const int *cb, const int *cv)
{
    skip(p);
    if (eat(p, "OPENQASM") || eat(p, "include") || eat(p, "qreg")) { while (**p && **p != ';') (*p)++; return eat(p, ";"); }
    if (eat(p, "bit[") || eat(p, "creg c[")) {
        pr->nbits = (int)strtol(*p, (char **)p, 10);
        while (**p && **p != ';') (*p)++;
        return eat(p, ";");
    }
    if (eat(p, "if")) {                               /* if (c[i] == true) { ... } */
        int b, v, ncb[8], ncv[8];
        if (n == 8 || !eat(p, "(") || !eat(p, "c[")) goto bad;
        b = (int)strtol(*p, (char **)p, 10);
        if (!eat(p, "]") || !eat(p, "==")) goto bad;
        if (eat(p, "true")) v = 1; else if (eat(p, "false")) v = 0; else goto bad;
        if (!eat(p, ")") || !eat(p, "{")) goto bad;
        memcpy(ncb, cb, sizeof(int) * (size_t)n); memcpy(ncv, cv, sizeof(int) * (size_t)n);
        ncb[n] = b; ncv[n] = v;
        pr->dynamic = 1;
        return stmts(pr, p, q2, n + 1, ncb, ncv, 1);
    }
    op_t *o = add(pr);
    o->n = n;
    memcpy(o->cb, cb, sizeof(int) * (size_t)n); memcpy(o->cv, cv, sizeof(int) * (size_t)n);
    if (eat(p, "measure")) {                          /* OpenQASM 2: measure q[k] -> c[i]; */
        o->kind = OP_MEAS;
        if ((o->a = qubit(pr, p, q2)) < 0 || !eat(p, "->") || !eat(p, "c[")) goto bad;
        o->dst = (int)strtol(*p, (char **)p, 10);
        return eat(p, "]") && eat(p, ";") ? 1 : 0;
    }
    if (eat(p, "c[")) {
        o->dst = (int)strtol(*p, (char **)p, 10);
        if (!eat(p, "]") || !eat(p, "=")) goto bad;
        if (eat(p, "measure")) {
            o->kind = OP_MEAS;
            if (!have_op("measure")) { snprintf(pr->err, sizeof pr->err, "no measure operation"); return 0; }
            if ((o->a = qubit(pr, p, q2)) < 0) return 0;
            return eat(p, ";");
        }
        o->kind = OP_XOR;
        pr->dynamic = 1;
        do {
            if (!eat(p, "c[")) goto bad;
            o->mask |= (uint64_t)1 << strtol(*p, (char **)p, 10);
            if (!eat(p, "]")) goto bad;
        } while (eat(p, "^"));
        return eat(p, ";");
    }
    if (eat(p, "reset")) { o->kind = OP_RESET; pr->dynamic = 1; return (o->a = qubit(pr, p, q2)) >= 0 && eat(p, ";"); }
    /* a gate */
    char name[16] = "";
    int k = 0;
    skip(p);
    while (isalnum((unsigned char)**p) && k < 15) name[k++] = *(*p)++;
    if (!have_op(name)) { snprintf(pr->err, sizeof pr->err, "not an operation of this device: \"%s\"", name); return 0; }
    o->kind = OP_GATE;
    o->g = !strcmp(name, "rz") ? 0 : !strcmp(name, "sx") ? 1 : !strcmp(name, "ry") ? 2 : !strcmp(name, "rx") ? 3
         : !strcmp(name, "x") ? 4 : !strcmp(name, "cz") ? 5 : !strcmp(name, "cx") ? 6 : -1;
    if (o->g < 0) { snprintf(pr->err, sizeof pr->err, "the simulator lacks \"%s\"", name); return 0; }
    if (eat(p, "(")) { o->angle = strtod(*p, (char **)p); if (!eat(p, ")")) goto bad; }
    if ((o->a = qubit(pr, p, q2)) < 0) return 0;
    if (o->g >= 5) {
        if (!eat(p, ",") || (o->b = qubit(pr, p, q2)) < 0) goto bad;
        int pa = pr->used[o->a], pb = pr->used[o->b];
        if (!is_coupled(pa, pb)) { snprintf(pr->err, sizeof pr->err, "%s on sites %d and %d, which are not coupled", name, index_of(pa), index_of(pb)); return 0; }
        if (is_broken(pa, pb)) { snprintf(pr->err, sizeof pr->err, "%s on the broken coupler %d-%d", name, index_of(pa), index_of(pb)); return 0; }
    }
    return eat(p, ";");
bad:
    if (!pr->err[0]) snprintf(pr->err, sizeof pr->err, "cannot parse at \"%.30s\"", *p);
    return 0;
}

static int stmts(prog_t *pr, const char **p, int q2, int n, const int *cb, const int *cv, int closing)
{
    for (;;) {
        skip(p);
        if (closing && eat(p, "}")) return 1;
        if (!**p) return !closing;
        if (!stmt(pr, p, q2, n, cb, cv)) return 0;
    }
}

/* ---- simulation ---- */
typedef struct { double re, im; } cplx;
static uint64_t rng = 88172645463325252ull;
static double uniform(void) { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; return (double)(rng >> 11) / 9007199254740992.0; }

static void one(cplx *v, int nq, int q, const cplx u[4])
{
    for (long i = 0; i < 1L << nq; i++) {
        if (i >> q & 1) continue;
        long j = i | 1L << q;
        cplx a = v[i], b = v[j];
        v[i] = (cplx){u[0].re * a.re - u[0].im * a.im + u[1].re * b.re - u[1].im * b.im, u[0].re * a.im + u[0].im * a.re + u[1].re * b.im + u[1].im * b.re};
        v[j] = (cplx){u[2].re * a.re - u[2].im * a.im + u[3].re * b.re - u[3].im * b.im, u[2].re * a.im + u[2].im * a.re + u[3].re * b.im + u[3].im * b.re};
    }
}

static void gate(cplx *v, int nq, const op_t *o)
{
    double c = cos(o->angle / 2), s = sin(o->angle / 2);
    cplx u[4];
    switch (o->g) {
    case 0: u[0] = (cplx){c, -s}; u[1] = (cplx){0, 0}; u[2] = (cplx){0, 0}; u[3] = (cplx){c, s}; break;
    case 1: u[0] = (cplx){.5, .5}; u[1] = (cplx){.5, -.5}; u[2] = (cplx){.5, -.5}; u[3] = (cplx){.5, .5}; break;
    case 2: u[0] = (cplx){c, 0}; u[1] = (cplx){-s, 0}; u[2] = (cplx){s, 0}; u[3] = (cplx){c, 0}; break;
    case 3: u[0] = (cplx){c, 0}; u[1] = (cplx){0, -s}; u[2] = (cplx){0, -s}; u[3] = (cplx){c, 0}; break;
    case 4: u[0] = (cplx){0, 0}; u[1] = (cplx){1, 0}; u[2] = (cplx){1, 0}; u[3] = (cplx){0, 0}; break;
    case 5:
        for (long i = 0; i < 1L << nq; i++) if ((i >> o->a & 1) && (i >> o->b & 1)) { v[i].re = -v[i].re; v[i].im = -v[i].im; }
        return;
    default:
        for (long i = 0; i < 1L << nq; i++)
            if ((i >> o->a & 1) && !(i >> o->b & 1)) { long j = i | 1L << o->b; cplx t = v[i]; v[i] = v[j]; v[j] = t; }
        return;
    }
    one(v, nq, o->a, u);
}

static int measure(cplx *v, int nq, int q)
{
    double p1 = 0;
    for (long i = 0; i < 1L << nq; i++) if (i >> q & 1) p1 += v[i].re * v[i].re + v[i].im * v[i].im;
    int m = uniform() < p1;
    double norm = sqrt(m ? p1 : 1 - p1);
    for (long i = 0; i < 1L << nq; i++) {
        if ((i >> q & 1) != m) v[i] = (cplx){0, 0};
        else if (norm > 0) { v[i].re /= norm; v[i].im /= norm; }
    }
    return m;
}

/* shots as "c[n-1]...c[0]" strings, comma-separated */
static char *run(prog_t *pr, int shots)
{
    int nq = pr->nused ? pr->nused : 1, nb = pr->nbits;
    long N = 1L << nq;
    cplx *v = malloc(sizeof *v * (size_t)N), *v0 = NULL;
    char *out = malloc((size_t)shots * (size_t)(nb + 1) + 1), *w = out;
    int last_gate = -1, first_meas = pr->nops;
    for (int i = 0; i < pr->nops; i++) {
        if (pr->ops[i].kind == OP_GATE) last_gate = i;
        if (pr->ops[i].kind == OP_MEAS && i < first_meas) first_meas = i;
    }
    int is_static = !pr->dynamic && last_gate < first_meas;
    if (is_static) {                                  /* the state once, then sampled */
        memset(v, 0, sizeof *v * (size_t)N);
        v[0].re = 1;
        for (int i = 0; i <= last_gate; i++) gate(v, nq, &pr->ops[i]);
        v0 = malloc(sizeof *v * (size_t)N);
        memcpy(v0, v, sizeof *v * (size_t)N);
    }
    for (int s = 0; s < shots; s++) {
        uint64_t c = 0;
        if (is_static) memcpy(v, v0, sizeof *v * (size_t)N);
        else { memset(v, 0, sizeof *v * (size_t)N); v[0].re = 1; }
        for (int i = is_static ? first_meas : 0; i < pr->nops; i++) {
            const op_t *o = &pr->ops[i];
            int ok = 1;
            for (int k = 0; k < o->n; k++) ok &= (int)(c >> o->cb[k] & 1) == o->cv[k];
            if (!ok) continue;
            if (o->kind == OP_GATE) gate(v, nq, o);
            else if (o->kind == OP_MEAS) { if (measure(v, nq, o->a)) c |= (uint64_t)1 << o->dst; else c &= ~((uint64_t)1 << o->dst); }
            else if (o->kind == OP_RESET) { if (measure(v, nq, o->a)) { op_t x = {OP_GATE, 4, o->a, 0, 0, 0, {0}, {0}, 0, 0}; gate(v, nq, &x); } }
            else {
                int par = 0;
                for (int k = 0; k < 64; k++) if (o->mask >> k & 1) par ^= (int)(c >> k & 1);
                if (par) c |= (uint64_t)1 << o->dst; else c &= ~((uint64_t)1 << o->dst);
            }
        }
        if (s) *w++ = ',';
        for (int k = nb - 1; k >= 0; k--) *w++ = (char)('0' + (int)(c >> k & 1));
    }
    *w = 0;
    free(v);
    free(v0);
    return out;
}

/* ---- jobs ---- */
struct QDMI_Device_Job_impl_d {
    size_t shots, count;
    QDMI_Program_Format format;
    char **programs, **results;
    int submitted, checks, failed;
    char id[32];
};
static int job_counter;

EXPORT int QARMTEST_QDMI_device_session_create_device_job(QDMI_Device_Session s, QDMI_Device_Job *job)
{
    if (!s || !job) return QDMI_ERROR_INVALIDARGUMENT;
    *job = calloc(1, sizeof **job);
    (*job)->shots = 1024;
    snprintf((*job)->id, sizeof (*job)->id, "qarmtest-%d", ++job_counter);
    return QDMI_SUCCESS;
}
EXPORT int QARMTEST_QDMI_device_session_retrieve_device_job_by_id(QDMI_Device_Session s, const char *id, QDMI_Device_Job *job)
{
    (void)s; (void)id; (void)job;
    return QDMI_ERROR_NOTSUPPORTED;
}
EXPORT int QARMTEST_QDMI_device_job_set_parameter(QDMI_Device_Job job, QDMI_Device_Job_Parameter p, size_t size, const void *v)
{
    if (!job) return QDMI_ERROR_INVALIDARGUMENT;
    if (p != QDMI_DEVICE_JOB_PARAMETER_SHOTSNUM) return QDMI_ERROR_NOTSUPPORTED;
    if (!v) return QDMI_SUCCESS;
    if (size != sizeof(size_t)) return QDMI_ERROR_INVALIDARGUMENT;
    job->shots = *(const size_t *)v;
    return QDMI_SUCCESS;
}
EXPORT int QARMTEST_QDMI_device_job_set_programs(QDMI_Device_Job job, QDMI_Program_Format f, size_t count, const size_t *sizes,
                                                 const void *const *programs)
{
    if (!job || !count || !sizes || !programs) return QDMI_ERROR_INVALIDARGUMENT;
    if (!((f == QDMI_PROGRAM_FORMAT_QASM3 && fmt_q3) || (f == QDMI_PROGRAM_FORMAT_QASM2 && fmt_q2))) return QDMI_ERROR_NOTSUPPORTED;
    job->format = f;
    job->count = count;
    job->programs = calloc(count, sizeof *job->programs);
    for (size_t i = 0; i < count; i++) {
        job->programs[i] = malloc(sizes[i]);
        memcpy(job->programs[i], programs[i], sizes[i]);
    }
    return QDMI_SUCCESS;
}
EXPORT int QARMTEST_QDMI_device_job_get_program(QDMI_Device_Job job, size_t i, size_t size, void *data, size_t *size_ret)
{
    if (!job || i >= job->count) return QDMI_ERROR_OUTOFRANGE;
    return put_str(job->programs[i], size, data, size_ret);
}
EXPORT int QARMTEST_QDMI_device_job_get_program_status(QDMI_Device_Job job, size_t i, QDMI_Job_Status *st)
{
    (void)job; (void)i; (void)st;
    return QDMI_ERROR_NOTSUPPORTED;
}
EXPORT int QARMTEST_QDMI_device_job_query_property(QDMI_Device_Job job, QDMI_Device_Job_Property p, size_t size, void *v,
                                                   size_t *size_ret)
{
    if (!job) return QDMI_ERROR_INVALIDARGUMENT;
    if (p == QDMI_DEVICE_JOB_PROPERTY_ID) return put_str(job->id, size, v, size_ret);
    if (p == QDMI_DEVICE_JOB_PROPERTY_SHOTSNUM) return put(&job->shots, sizeof job->shots, size, v, size_ret);
    if (p == QDMI_DEVICE_JOB_PROPERTY_PROGRAMSNUM) return put(&job->count, sizeof job->count, size, v, size_ret);
    return QDMI_ERROR_NOTSUPPORTED;
}
EXPORT int QARMTEST_QDMI_device_job_submit(QDMI_Device_Job job)
{
    if (!job || !job->count) return QDMI_ERROR_BADSTATE;
    job->submitted = 1;
    job->results = calloc(job->count, sizeof *job->results);
    for (size_t i = 0; i < job->count && !job->failed; i++) {
        prog_t pr = {0};
        const char *p = job->programs[i];
        if (!stmts(&pr, &p, job->format == QDMI_PROGRAM_FORMAT_QASM2, 0, NULL, NULL, 0)) {
            fprintf(stderr, "qarm-test-device: job %s, program %zu refused: %s\n", job->id, i, pr.err);
            job->failed = 1;
        } else
            job->results[i] = run(&pr, (int)job->shots);
        free(pr.ops);
    }
    return QDMI_SUCCESS;
}
EXPORT int QARMTEST_QDMI_device_job_cancel(QDMI_Device_Job job) { (void)job; return QDMI_ERROR_NOTSUPPORTED; }
EXPORT int QARMTEST_QDMI_device_job_check(QDMI_Device_Job job, QDMI_Job_Status *st)
{
    if (!job || !st) return QDMI_ERROR_INVALIDARGUMENT;
    if (!job->submitted) *st = QDMI_JOB_STATUS_CREATED;
    else if (job->checks++ == 0) *st = QDMI_JOB_STATUS_QUEUED;          /* the first look: still queued */
    else *st = job->failed ? QDMI_JOB_STATUS_FAILED : QDMI_JOB_STATUS_DONE;
    return QDMI_SUCCESS;
}
EXPORT int QARMTEST_QDMI_device_job_wait(QDMI_Device_Job job, size_t timeout) { (void)timeout; if (job) job->checks = 1; return QDMI_SUCCESS; }
EXPORT int QARMTEST_QDMI_device_job_get_results(QDMI_Device_Job job, size_t i, QDMI_Job_Result r, size_t size, void *data,
                                                size_t *size_ret)
{
    if (!job || !job->results) return QDMI_ERROR_BADSTATE;
    if (i >= job->count) return QDMI_ERROR_OUTOFRANGE;
    if (r != QDMI_JOB_RESULT_SHOTS) return QDMI_ERROR_NOTSUPPORTED;
    if (!job->results[i]) return QDMI_ERROR_BADSTATE;
    return put_str(job->results[i], size, data, size_ret);
}
EXPORT void QARMTEST_QDMI_device_job_free(QDMI_Device_Job job)
{
    if (!job) return;
    for (size_t i = 0; i < job->count; i++) { free(job->programs[i]); if (job->results) free(job->results[i]); }
    free(job->programs);
    free(job->results);
    free(job);
}
