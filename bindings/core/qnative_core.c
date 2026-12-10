/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * The QNative functions for any host (qnative_core.h): what a circuit, a Hamiltonian and an ansatz are as text or
 * as rows, which backend a call runs on, the limits, the messages, and the six functions on libqarm. Nothing here
 * knows a host: no Excel, no SQL, no operating system. */
#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#include <ctype.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "qnative_core.h"
#include "qarm.h"
#include "qarm_opt.h"

#define MAX_CELLS 4096                           /* numbers per QRAND, energies per QENERGY, times per QEVOLVE */
#define MAX_SHOTS 1000000
#define LOCAL_QUBITS 24                          /* a circuit on exact or simulator: as libqarm's state vector */

typedef const qn_arg *arg;

/* ---------------------------------------------------------------- results */
static int fail(qn_result *r, const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(r->error, sizeof r->error, fmt, ap);
    va_end(ap);
    return 0;
}

static int no_memory(qn_result *r) { r->error[0] = 0; return 0; }

static int r_grid(qn_result *r, int rows, int cols)     /* every cell the number 0 until set */
{
    size_t n = (size_t)rows * (size_t)cols;
    r->c = calloc(n ? n : 1, sizeof *r->c);
    if (!r->c) return no_memory(r);
    r->rows = rows;
    r->cols = cols;
    for (size_t i = 0; i < n; i++) r->c[i].kind = QN_NUM;
    return 1;
}

static void g_num(qn_result *g, int i, double v) { g->c[i].kind = QN_NUM; g->c[i].num = v; }

static void g_error(qn_result *g, int i, int why) { g->c[i].kind = QN_ERROR; g->c[i].num = why; }

static void g_text(qn_result *g, int i, const char *s)
{
    size_t n = strlen(s) + 1;
    char *t = malloc(n);
    if (!t) { g_error(g, i, 1); return; }
    memcpy(t, s, n);
    g->c[i].kind = QN_TEXT;
    g->c[i].text = t;
}

static int r_text(qn_result *r, const char *s)
{
    if (!r_grid(r, 1, 1)) return 0;
    g_text(r, 0, s);
    return r->c[0].kind == QN_TEXT ? 1 : no_memory(r);
}

void qn_free(qn_result *r)
{
    if (!r) return;
    if (r->c) {
        size_t n = (size_t)r->rows * (size_t)r->cols;
        for (size_t i = 0; i < n; i++)
            if (r->c[i].kind == QN_TEXT) free((char *)r->c[i].text);
        free(r->c);
    }
    r->c = NULL;
    r->rows = r->cols = 0;
}

/* ---------------------------------------------------------------- arguments */
typedef struct { const qn_cell *c; int rows, cols; } grid;

static grid as_grid(arg a)
{
    static const qn_cell none = {QN_NONE, 0, NULL};
    grid g = {&none, 1, 1};
    if (a && a->c) { g.c = a->c; g.rows = a->rows; g.cols = a->cols; }
    return g;
}

static int missing(arg a) { return !a || !a->c || (!a->grid && a->c[0].kind == QN_NONE); }

/* a cell as text (ASCII): text as it is, a number as written, an empty cell ""; 0: an error value, or too long */
static int cell_text(const qn_cell *x, char *buf, size_t n)
{
    buf[0] = 0;
    switch (x->kind) {
    case QN_TEXT: {
        size_t len = x->text ? strlen(x->text) : 0;
        if (len >= n) return 0;
        for (size_t i = 0; i < len; i++) buf[i] = (unsigned char)x->text[i] < 128 ? x->text[i] : '?';
        buf[len] = 0;
        return 1;
    }
    case QN_NUM: snprintf(buf, n, "%.17g", x->num); return 1;
    case QN_NONE: return 1;
    default: return 0;
    }
}

static int same(const char *a, const char *b)     /* ASCII, whatever the case */
{
    for (; *a && *b; a++, b++)
        if (tolower((unsigned char)*a) != tolower((unsigned char)*b)) return 0;
    return !*a && !*b;
}

/* a number: 0.5, -2, pi, -pi/2, 2*pi, 3*pi/4 */
static int real_of(const char *t, double *v)
{
    char *end;
    while (isspace((unsigned char)*t)) t++;
    if (!*t) return 0;
    *v = strtod(t, &end);
    if (end != t && !*end) return isfinite(*v);
    double sign = 1, a = 1, b = 1;
    if (*t == '-') { sign = -1; t++; } else if (*t == '+') t++;
    if (isdigit((unsigned char)*t) || *t == '.') {
        a = strtod(t, &end);
        if (*end != '*') return 0;
        t = end + 1;
    }
    if (tolower((unsigned char)t[0]) != 'p' || tolower((unsigned char)t[1]) != 'i') return 0;
    t += 2;
    if (*t == '/') {
        b = strtod(t + 1, &end);
        if (end == t + 1 || b == 0) return 0;
        t = end;
    }
    if (*t) return 0;
    *v = sign * a * 3.14159265358979323846 / b;
    return 1;
}

/* an index: 3, q3, p3, theta3, p[3] */
static int index_of(const char *t, int *i)
{
    char *end;
    while (isalpha((unsigned char)*t) || *t == '_' || *t == '[') t++;
    double v = strtod(t, &end);
    if (end == t) return 0;
    if (*end == ']') end++;
    if (*end || !(v >= 0) || v > 255 || v != floor(v)) return 0;
    *i = (int)v;
    return 1;
}

/* a number from a cell, and from an argument (its first cell) */
static int num_cell(const qn_cell *x, double *v)
{
    char buf[80];
    switch (x->kind) {
    case QN_NUM: *v = x->num; return isfinite(*v);
    case QN_TEXT: return cell_text(x, buf, sizeof buf) && real_of(buf, v);
    default: return 0;
    }
}

static int num_of(arg a, double *v) { return a && a->c && num_cell(&a->c[0], v); }

/* an optional whole number in lo..hi */
static int opt_int(arg a, int dflt, int lo, int hi, int *out)
{
    double v = dflt;
    if (!missing(a) && !num_of(a, &v)) return 0;
    if (v != floor(v) || v < lo || v > hi) return 0;
    *out = (int)v;
    return 1;
}

/* ---------------------------------------------------------------- statements: rows of words */
#define WORDS 6
#define WORDLEN 72                               /* a Pauli string has up to 64 characters */
typedef struct { char w[WORDS][WORDLEN]; int n; } stmt;
typedef struct { stmt *s; int n, cap, open; } stmts;

static int st_word(stmts *L, const char *w, size_t len)
{
    if (!L->open) {
        if (L->n == L->cap) {
            int cap = L->cap ? 2 * L->cap : 32;
            stmt *s = realloc(L->s, sizeof *s * (size_t)cap);
            if (!s) return 0;
            L->s = s;
            L->cap = cap;
        }
        L->s[L->n++].n = 0;
        L->open = 1;
    }
    stmt *s = &L->s[L->n - 1];
    if (s->n == WORDS || len >= WORDLEN) return 0;
    for (size_t i = 0; i < len; i++) s->w[s->n][i] = (char)tolower((unsigned char)w[i]);
    s->w[s->n++][len] = 0;
    return 1;
}

/* words between blanks and commas; a semicolon or a new line ends the statement */
static int st_text(stmts *L, const char *p)
{
    for (;;) {
        while (*p == ' ' || *p == '\t' || *p == ',' || *p == '\r') p++;
        if (!*p) return 1;
        if (*p == ';' || *p == '\n') { L->open = 0; p++; continue; }
        const char *b = p;
        while (*p && !strchr(" \t,;\r\n", *p)) p++;
        if (!st_word(L, b, (size_t)(p - b))) return 0;
    }
}

/* an argument as statements: each row of a grid is one (a text cell may hold several, with semicolons) */
static int st_read(arg x, stmts *L, const char *what, char *why, size_t len)
{
    static char buf[32768];
    grid g = as_grid(x);
    memset(L, 0, sizeof *L);
    if (missing(x)) { snprintf(why, len, "%s: missing", what); return 0; }
    for (int r = 0; r < g.rows; r++) {
        L->open = 0;
        for (int c = 0; c < g.cols; c++) {
            if (!cell_text(&g.c[r * g.cols + c], buf, sizeof buf)) { snprintf(why, len, "%s: an error value in row %d", what, r + 1); return 0; }
            if (!st_text(L, buf)) { snprintf(why, len, "%s, row %d: too many words, or one too long", what, r + 1); return 0; }
        }
    }
    L->open = 0;
    return 1;
}

/* ---------------------------------------------------------------- circuits */
static const struct { const char *name; int kind, qubits, angle; } GATES[] = {
    {"x", QARM_G_X, 1, 0}, {"y", QARM_G_Y, 1, 0}, {"z", QARM_G_Z, 1, 0}, {"h", QARM_G_H, 1, 0}, {"s", QARM_G_S, 1, 0},
    {"sdg", QARM_G_SDG, 1, 0}, {"t", QARM_G_T, 1, 0}, {"tdg", QARM_G_TDG, 1, 0}, {"sx", QARM_G_SX, 1, 0},
    {"rx", QARM_G_RX, 1, 1}, {"ry", QARM_G_RY, 1, 1}, {"rz", QARM_G_RZ, 1, 1}, {"cx", QARM_G_CX, 2, 0},
    {"cnot", QARM_G_CX, 2, 0}, {"cz", QARM_G_CZ, 2, 0}, {"swap", QARM_G_SWAP, 2, 0}, {"ccx", QARM_G_CCX, 3, 0},
    {"toffoli", QARM_G_CCX, 3, 0}};

static int heading(const stmt *s) { return same(s->w[0], "gate") || same(s->w[0], "op") || same(s->w[0], "operation"); }

static int circuit_of(arg x, qarm_gate **gates, qarm_circuit *c, char *why, size_t len)
{
    stmts L;
    *gates = NULL;
    if (!st_read(x, &L, "circuit", why, len)) { free(L.s); return 0; }
    qarm_gate *g = calloc((size_t)L.n + 1, sizeof *g);
    int n = 0, top = -1, ok = g != NULL;
    for (int i = 0; ok && i < L.n; i++) {
        const stmt *s = &L.s[i];
        if (heading(s)) continue;
        size_t k = 0;
        while (k < sizeof GATES / sizeof GATES[0] && strcmp(GATES[k].name, s->w[0])) k++;
        if (k == sizeof GATES / sizeof GATES[0]) {
            snprintf(why, len, "circuit: unknown gate \"%s\" (x y z h s sdg t tdg sx rx ry rz cx cz swap ccx)", s->w[0]);
            ok = 0;
            break;
        }
        if (s->n != 1 + GATES[k].qubits + GATES[k].angle) {
            snprintf(why, len, "circuit: %s takes %d qubit%s%s", s->w[0], GATES[k].qubits, GATES[k].qubits > 1 ? "s" : "",
                     GATES[k].angle ? " and an angle" : "");
            ok = 0;
            break;
        }
        int q[3] = {0, 0, 0};
        for (int j = 0; j < GATES[k].qubits; j++) {
            if (!index_of(s->w[1 + j], &q[j]) || q[j] > 63) { snprintf(why, len, "circuit: %s: \"%s\" is not a qubit", s->w[0], s->w[1 + j]); ok = 0; break; }
            if (q[j] > top) top = q[j];
        }
        double angle = 0;
        if (ok && GATES[k].angle && !real_of(s->w[s->n - 1], &angle)) { snprintf(why, len, "circuit: %s: \"%s\" is not an angle", s->w[0], s->w[s->n - 1]); ok = 0; }
        if (ok) g[n++] = (qarm_gate){(uint8_t)GATES[k].kind, (uint8_t)q[0], (uint8_t)q[1], (uint8_t)q[2], 0, angle};
    }
    free(L.s);
    if (ok && !n) { snprintf(why, len, "circuit: no gates"); ok = 0; }
    if (!ok) { free(g); return 0; }
    *gates = g;
    *c = (qarm_circuit){(uint32_t)(top + 1), (uint32_t)n, g};
    return 1;
}

/* ---------------------------------------------------------------- Hamiltonians, ansatz tables */
/* a Pauli string, its last character qubit 0, as the masks of qarm_isa.h; its length, or 0 */
static int pauli_of(const char *w, uint64_t *x, uint64_t *z)
{
    int n = (int)strlen(w);
    *x = *z = 0;
    if (n < 1 || n > 64) return 0;
    for (int q = 0; q < n; q++) {
        char ch = w[n - 1 - q];
        if (ch == 'x' || ch == 'y') *x |= 1ULL << q;
        if (ch == 'z' || ch == 'y') *z |= 1ULL << q;
        if (!strchr("ixyz", ch)) return 0;
    }
    return n;
}

/* rows of (Pauli string, coefficient), in either order; a string alone has the coefficient 1 */
static int hamiltonian_of(arg a, const char *what, qarm_pauli **terms, qarm_hamiltonian *h, char *why, size_t len)
{
    stmts L;
    *terms = NULL;
    if (!st_read(a, &L, what, why, len)) { free(L.s); return 0; }
    qarm_pauli *t = calloc((size_t)L.n + 1, sizeof *t);
    int n = 0, qubits = 0, ok = t != NULL;
    for (int i = 0; ok && i < L.n; i++) {
        const stmt *s = &L.s[i];
        uint64_t x = 0, z = 0;
        double c = 1;
        int size = 0, numbers = 0, other = 0;
        for (int j = 0; j < s->n; j++) {
            uint64_t px, pz;
            double v;
            int k = pauli_of(s->w[j], &px, &pz);
            if (k && !size) { size = k; x = px; z = pz; }
            else if (real_of(s->w[j], &v)) { c = v; numbers++; }
            else other++;
        }
        if (!size && !numbers) continue;          /* a heading */
        if (!size || numbers > 1 || other) {
            snprintf(why, len, "%s, term %d: a row is a Pauli string and a coefficient, such as ZZ and 0.5", what, n + 1);
            ok = 0;
            break;
        }
        if (qubits && size != qubits) { snprintf(why, len, "%s: Pauli strings of %d and %d qubits", what, qubits, size); ok = 0; break; }
        qubits = size;
        t[n++] = (qarm_pauli){x, z, c};
    }
    free(L.s);
    if (ok && !n) { snprintf(why, len, "%s: no terms", what); ok = 0; }
    if (!ok) { free(t); return 0; }
    *terms = t;
    *h = (qarm_hamiltonian){(uint32_t)qubits, (uint32_t)n, 0.0, t};
    return 1;
}

/* a circuit whose rotations name a parameter: ry q p [scale], rz q p [scale], rot PAULI p [scale]; x, h, cx, cz */
static int ansatz_of(arg x_, int qubits, qarm_op **ops, qarm_ansatz *a, char *why, size_t len)
{
    stmts L;
    *ops = NULL;
    if (!st_read(x_, &L, "ansatz", why, len)) { free(L.s); return 0; }
    qarm_op *o = calloc((size_t)L.n + 1, sizeof *o);
    int n = 0, params = 0, ok = o != NULL;
    for (int i = 0; ok && i < L.n; i++) {
        const stmt *s = &L.s[i];
        const char *w = s->w[0];
        int q0 = 0, q1 = 0, p = 0, kind, rot = 0;
        double scale = 1;
        uint64_t x = 0, z = 0;
        if (heading(s)) continue;
        ok = 0;
        if ((same(w, "x") || same(w, "h")) && s->n == 2) {
            kind = same(w, "x") ? QARM_X : QARM_H;
            ok = index_of(s->w[1], &q0);
        } else if ((same(w, "cx") || same(w, "cnot") || same(w, "cz")) && s->n == 3) {
            kind = same(w, "cz") ? QARM_CZ : QARM_CX;
            ok = index_of(s->w[1], &q0) && index_of(s->w[2], &q1);
        } else if ((same(w, "ry") || same(w, "rz")) && (s->n == 3 || s->n == 4)) {
            kind = same(w, "ry") ? QARM_RY : QARM_RZ;
            rot = 1;
            ok = index_of(s->w[1], &q0) && index_of(s->w[2], &p) && (s->n == 3 || real_of(s->w[3], &scale));
        } else if ((same(w, "rot") || same(w, "pauli")) && (s->n == 3 || s->n == 4)) {
            kind = QARM_PAULI_ROT;
            rot = 1;
            ok = pauli_of(s->w[1], &x, &z) == qubits && index_of(s->w[2], &p) && (s->n == 3 || real_of(s->w[3], &scale));
        } else
            kind = 0;
        if (!ok || q0 >= qubits || q1 >= qubits) {
            snprintf(why, len, "ansatz, operation %d (%s): x q | h q | cx a b | cz a b | ry q p [scale] | rz q p [scale] | "
                     "rot PAULI p [scale], on %d qubit%s", n + 1, w, qubits, qubits > 1 ? "s" : "");
            ok = 0;
            break;
        }
        if (rot && p + 1 > params) params = p + 1;
        o[n++] = (qarm_op){(uint8_t)kind, (uint8_t)q0, (uint8_t)q1, (uint8_t)p, 0, rot ? scale : 0.0, x, z};
    }
    free(L.s);
    if (!ok) { free(o); return 0; }
    *ops = o;
    *a = (qarm_ansatz){(uint32_t)qubits, (uint32_t)params, (uint32_t)n, 0, 0, o};
    return 1;
}

/* ---------------------------------------------------------------- the runtime */
static char g_config[1024];                      /* the config.json in use, "" when none */
static char g_host[32] = "C";
static qn_guard g_guard;
static int g_ready;

static void quiet(const char *message, void *user) { (void)message; (void)user; }   /* kept: qarm_lib_last_message */

void qn_init(const char *host, const char *config, qn_guard guard)
{
    if (g_ready) return;
    g_ready = 1;
    if (host && *host) snprintf(g_host, sizeof g_host, "%s", host);
    g_guard = guard;
    qarm_lib_on_message(quiet, NULL);            /* a host has no console */
    const char *env = qarm_lib_get("QARM_CONFIG");
    if (env && *env)
        snprintf(g_config, sizeof g_config, "%s", env);
    else if (config && *config && strlen(config) < sizeof g_config) {
        FILE *f = fopen(config, "rb");
        if (f) {
            fclose(f);
            snprintf(g_config, sizeof g_config, "%s", config);
            qarm_lib_set("QARM_CONFIG", g_config);
        }
    }
    /* not the environment's backend, nor the file's: only a call's backend argument sends work to a QPU */
    qarm_lib_set("QARM_BACKEND", "exact");
}

int qn_config(const char *path)
{
    if (!g_ready) qn_init(NULL, NULL, NULL);
    if (path && strlen(path) >= sizeof g_config) return 0;
    if (qarm_lib_set("QARM_CONFIG", path ? path : "") < 0) return 0;
    snprintf(g_config, sizeof g_config, "%s", path ? path : "");
    return 1;
}

const char *qn_config_path(void) { return g_config; }
const char *qn_config_error(void) { return qarm_lib_last_message(); }

/* the backend of a call: the argument, "exact" when it is left out; *remote: a device (ibm, qdmi) */
static int use_backend(arg x, const char **name, int *remote, char *why, size_t len)
{
    static const char *const NAMES[] = {"exact", "simulator", "ibm", "qdmi"};
    char text[64] = "";
    int ok = missing(x) || cell_text(&x->c[0], text, sizeof text);
    if (ok && !text[0]) strcpy(text, "exact");
    size_t k = 0;
    while (k < 4 && !same(NAMES[k], text)) k++;
    if (k == 4) { snprintf(why, len, "backend \"%s\": exact, simulator, ibm or qdmi", text); return 0; }
    *name = NAMES[k];
    *remote = k >= 2;
    if (g_guard && !g_guard(NAMES[k], *remote, why, len)) return 0;
    if (strcmp(qarm_lib_backend(), NAMES[k]) && qarm_lib_set("QARM_BACKEND", NAMES[k]) < 0) {
        snprintf(why, len, "%s", qarm_lib_last_message());
        return 0;
    }
    return 1;
}

/* ---------------------------------------------------------------- the functions */
static int f_native(const qn_arg *const a[], qn_result *out)
{
    char why[400], text[2048];
    const char *name;
    int remote;
    qarm_capabilities caps;
    if (!use_backend(a[0], &name, &remote, why, sizeof why)) return fail(out, "%s", why);
    qarm_rt_caps(&caps);
    uint32_t v = qarm_lib_version(), isa = qarm_lib_isa();
    snprintf(text, sizeof text, "QNative for %s %s (libqarm %u.%u.%u, QISA %u.%u); backend %s: %s%s; config: %s",
             g_host, QN_VERSION, v >> 16, (v >> 8) & 255, v & 255, isa >> 8, isa & 255, name,
             !strcmp(name, "exact") ? "exact results on this computer" :
             !strcmp(name, "simulator") ? "measurements sampled on this computer" : caps.backend + 9,
             caps.flags & QARM_CAPS_HARDWARE ? ", quantum hardware" : "", g_config[0] ? g_config : "none");
    return r_text(out, text);
}

static int f_rand(const qn_arg *const a[], qn_result *out)
{
    char why[400];
    const char *name;
    int remote, r, c;
    if (!opt_int(a[0], 1, 1, MAX_CELLS, &r) || !opt_int(a[1], 1, 1, MAX_CELLS, &c) || r * c > MAX_CELLS)
        return fail(out, "QRAND: rows and columns, at most %d numbers", MAX_CELLS);
    if (!use_backend(a[2], &name, &remote, why, sizeof why)) return fail(out, "%s", why);
    int n = r * c;
    uint8_t *bytes = malloc((size_t)n * 8);
    if (!bytes || !r_grid(out, r, c)) { free(bytes); return no_memory(out); }
    if (qarm_rt_rand(bytes, n * 8) < 0) {
        free(bytes);
        return fail(out, "%s", qarm_lib_last_message());
    }
    for (int i = 0; i < n; i++) {                /* 53 bits of each 8 bytes: uniform in [0, 1) */
        uint64_t u = 0;
        for (int j = 0; j < 8; j++) u = u << 8 | bytes[8 * i + j];
        g_num(out, i, (double)(u >> 11) / 9007199254740992.0);
    }
    free(bytes);
    return 1;
}

static int by_value(const void *a, const void *b)
{
    uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
    return x < y ? -1 : x > y;
}

static void bits_text(uint64_t v, int n, char *out)   /* the last character is qubit 0 */
{
    for (int q = 0; q < n; q++) out[n - 1 - q] = (char)('0' + (int)(v >> q & 1));
    out[n] = 0;
}

static int f_counts(const qn_arg *const a[], qn_result *out)
{
    char why[400], text[80];
    const char *name;
    int remote, n, ok = 1;
    qarm_gate *gates;
    qarm_circuit c;
    if (!opt_int(a[1], 1000, 1, MAX_SHOTS, &n)) return fail(out, "QCOUNTS: shots, 1 to %d", MAX_SHOTS);
    if (!circuit_of(a[0], &gates, &c, why, sizeof why)) return fail(out, "%s", why);
    if (!use_backend(a[2], &name, &remote, why, sizeof why)) { free(gates); return fail(out, "%s", why); }
    if (!remote && c.qubits > LOCAL_QUBITS) {       /* 2^qubits amplitudes on this computer */
        free(gates);
        return fail(out, "circuit: %u qubits; the %s backend takes up to %d", c.qubits, name, LOCAL_QUBITS);
    }
    uint64_t *s = malloc(sizeof *s * (size_t)n);
    if (!s) { free(gates); return no_memory(out); }
    int rc = qarm_rt_circuit(&c, n, s);
    free(gates);
    if (rc < 0) { free(s); return fail(out, "%s", qarm_lib_last_message()); }
    qsort(s, (size_t)n, sizeof *s, by_value);
    int qubits = (int)c.qubits;
    if (missing(a[3])) {                         /* a table: outcome, count */
        int distinct = 0;
        for (int i = 0; i < n; i++) distinct += i == 0 || s[i] != s[i - 1];
        ok = r_grid(out, distinct, 2);
        for (int i = 0, row = -1, count = 0; ok && i < n; i++) {
            if (i == 0 || s[i] != s[i - 1]) { row++; count = 0; bits_text(s[i], qubits, text); g_text(out, 2 * row, text); }
            g_num(out, 2 * row + 1, ++count);
        }
    } else {                                     /* the counts of the outcomes asked for, in their shape */
        grid g = as_grid(a[3]);
        ok = r_grid(out, g.rows, g.cols);
        for (int i = 0; ok && i < g.rows * g.cols; i++) {
            if (!cell_text(&g.c[i], text, sizeof text)) { g_error(out, i, 0); continue; }
            size_t len = strlen(text);
            if (!len) { g_text(out, i, ""); continue; }
            uint64_t v = 0;
            int bits = len <= (size_t)qubits;    /* a number cell has lost its leading zeros: 11 is 011 */
            for (size_t k = 0; bits && k < len; k++) {
                bits = text[k] == '0' || text[k] == '1';
                v = v << 1 | (uint64_t)(text[k] == '1');
            }
            if (!bits) { g_error(out, i, 0); continue; }
            int lo = 0, hi = n;                  /* the run of v among the sorted shots */
            while (lo < hi) { int m = (lo + hi) / 2; if (s[m] < v) lo = m + 1; else hi = m; }
            int first = lo;
            hi = n;
            while (lo < hi) { int m = (lo + hi) / 2; if (s[m] <= v) lo = m + 1; else hi = m; }
            g_num(out, i, lo - first);
        }
    }
    free(s);
    return ok;
}

/* the parameter vectors of an argument: any shape for one parameter (the result has that shape), else one vector
 * per row; no parameters: one energy */
static int thetas_of(arg a, int params, double **th, int *k, int *rows, int *cols, char *why, size_t len)
{
    grid g = as_grid(a);
    *th = NULL;
    if (!params) { *k = *rows = *cols = 1; return 1; }
    if (missing(a)) { snprintf(why, len, "parameters: missing (%d for each energy)", params); return 0; }
    if (params == 1) { *rows = g.rows; *cols = g.cols; *k = g.rows * g.cols; }
    else if (g.cols == params) { *rows = g.rows; *cols = 1; *k = g.rows; }
    else if (g.cols == 1 && g.rows == params) { *rows = *cols = *k = 1; }      /* one vector, written down a column */
    else { snprintf(why, len, "parameters: %d columns, the ansatz has %d parameters (one row for each energy)", g.cols, params); return 0; }
    if (*k > MAX_CELLS) { snprintf(why, len, "parameters: at most %d energies in one call", MAX_CELLS); return 0; }
    double *t = malloc(sizeof *t * (size_t)*k * (size_t)params);
    if (!t) { snprintf(why, len, "no memory"); return 0; }
    for (int i = 0; i < *k * params; i++)
        if (!num_cell(&g.c[i], &t[i])) { free(t); snprintf(why, len, "parameters: cell %d is not a number", i + 1); return 0; }
    *th = t;
    return 1;
}

static int f_energy(const qn_arg *const x[], qn_result *out)
{
    char why[400];
    const char *name;
    int remote, n, k, rows, cols, ok;
    qarm_pauli *terms = NULL;
    qarm_op *ops = NULL;
    qarm_hamiltonian h;
    qarm_ansatz a;
    double *th = NULL, *e = NULL, *err = NULL;
    qarm_rt *rt = NULL;
    if (!opt_int(x[3], 0, 0, MAX_SHOTS, &n)) return fail(out, "QENERGY: shots, up to %d (0: the backend's)", MAX_SHOTS);
    if (!hamiltonian_of(x[0], "hamiltonian", &terms, &h, why, sizeof why) ||
        !ansatz_of(x[1], (int)h.qubits, &ops, &a, why, sizeof why) ||
        !thetas_of(x[2], (int)a.params, &th, &k, &rows, &cols, why, sizeof why) ||
        !use_backend(x[4], &name, &remote, why, sizeof why))
        ok = fail(out, "%s", why);
    else if (qarm_rt_load(&h, &a, &rt) < 0)
        ok = fail(out, "%s", qarm_lib_last_message());
    else {
        e = malloc(sizeof *e * (size_t)k);
        err = malloc(sizeof *err * (size_t)k);
        static const double none;                /* an ansatz without parameters: no vector to read */
        if (!e || !err)
            ok = no_memory(out);
        else if (qarm_rt_expect_n(rt, th ? th : &none, k, n, e, err) >= 0) {
            ok = r_grid(out, rows, cols);
            for (int i = 0; ok && i < k; i++) g_num(out, i, e[i]);
        } else
            ok = fail(out, "%s", qarm_lib_last_message());
        qarm_rt_free(rt);
    }
    free(terms); free(ops); free(th); free(e); free(err);
    return ok;
}

static int f_vqe(const qn_arg *const x[], qn_result *out)
{
    char why[400];
    const char *name;
    int remote, iters, ok = 0;
    qarm_pauli *terms = NULL;
    qarm_op *ops = NULL;
    qarm_hamiltonian h;
    qarm_ansatz a;
    qarm_vqe v;
    static double theta[QARM_OPT_MAX_PARAMS], grad[QARM_OPT_MAX_PARAMS];
    if (!opt_int(x[4], 0, 0, 100000, &iters)) return fail(out, "QVQE: iterations, a whole number");
    if (!hamiltonian_of(x[0], "hamiltonian", &terms, &h, why, sizeof why) ||
        !ansatz_of(x[1], (int)h.qubits, &ops, &a, why, sizeof why) ||
        !use_backend(x[3], &name, &remote, why, sizeof why)) {
        fail(out, "%s", why);
        goto done;
    }
    int p = (int)a.params;
    memset(theta, 0, sizeof theta);
    if (!missing(x[2])) {
        grid g = as_grid(x[2]);
        int numbers = g.rows * g.cols == p;
        for (int i = 0; numbers && i < p; i++) numbers = num_cell(&g.c[i], &theta[i]);
        if (!numbers) { fail(out, "QVQE: start: %d number%s, one for each parameter", p, p == 1 ? "" : "s"); goto done; }
    }
    if (remote && !iters) {                      /* each iteration is a job: never by default */
        fail(out, "QVQE on %s sends one job for each iteration: give the iterations (the 5th argument)", name);
        goto done;
    }
    if (qarm_vqe_load(&h, &a, &v) < 0) { fail(out, "%s", qarm_lib_last_message()); goto done; }
    double e;
    if (!v.quantum) {                            /* exact energies and gradients: L-BFGS */
        e = qarm_grad(&v, theta, grad);
        if (missing(x[2]) && !(sqrt(qarm__dot(grad, grad, p)) > 1e-9))       /* a flat start: step off it */
            for (int i = 0; i < p; i++) theta[i] = 0.1 * (i % 7 + 1);
        e = qarm_minimize(&v, theta, iters ? iters : 300, 1e-8, NULL, NULL);
    } else {                                     /* measured energies: SPSA, one batch (a job) for each iteration */
        qarm_spsa_options o = QARM_SPSA_DEFAULTS;
        o.iterations = iters ? iters : 200;
        o.target_step = 0.3;                     /* a start far from the minimum (zeros): larger steps than for a */
        o.c = 0.1;                               /* molecule that starts at its Hartree-Fock state */
        if (o.average_last > o.iterations) o.average_last = o.iterations;
        e = qarm_spsa(&v, theta, &o, NULL, NULL);
    }
    qarm_vqe_free(&v);
    if (isnan(e)) { fail(out, "%s", qarm_lib_last_message()); goto done; }
    ok = r_grid(out, 1, 1 + p);                  /* the energy, then the parameters */
    if (ok) {
        g_num(out, 0, e);
        for (int i = 0; i < p; i++) g_num(out, 1 + i, theta[i]);
    }
done:
    free(terms);
    free(ops);
    return ok;
}

static int f_evolve(const qn_arg *const x[], qn_result *out)
{
    char why[400], text[80];
    const char *name;
    int remote, ok = 0;
    qarm_pauli *ht = NULL, *ot = NULL;
    qarm_hamiltonian h, o;
    double *t = NULL, *vals = NULL, eps = 1e-3, bound = 0, err = 0;
    uint64_t init_state = 0, steps = 0;
    uint32_t how = 0;
    grid g = as_grid(x[2]);
    int k = g.rows * g.cols;
    if (missing(x[2]) || k > MAX_CELLS) return fail(out, "QEVOLVE: times, 1 to %d of them", MAX_CELLS);
    if (!missing(x[4]) && (!num_of(x[4], &eps) || !(eps > 0))) return fail(out, "QEVOLVE: accuracy, a number above 0");
    if (!hamiltonian_of(x[0], "hamiltonian", &ht, &h, why, sizeof why) ||
        !hamiltonian_of(x[1], "observable", &ot, &o, why, sizeof why)) {
        fail(out, "%s", why);
        goto done;
    }
    if (o.qubits != h.qubits) { fail(out, "QEVOLVE: the observable has %u qubits, the Hamiltonian %u", o.qubits, h.qubits); goto done; }
    if (!missing(x[3])) {                        /* a bit pattern, the last character qubit 0 */
        int bits = cell_text(&x[3]->c[0], text, sizeof text) && strlen(text) <= h.qubits;
        for (size_t i = 0; bits && text[i]; i++) {
            bits = text[i] == '0' || text[i] == '1';
            init_state = init_state << 1 | (uint64_t)(text[i] == '1');
        }
        if (!bits) { fail(out, "QEVOLVE: initial: a pattern of up to %u bits, such as 0101", h.qubits); goto done; }
    }
    t = malloc(sizeof *t * (size_t)k);
    vals = malloc(sizeof *vals * (size_t)k);
    if (!t || !vals) { no_memory(out); goto done; }
    for (int i = 0; i < k; i++)
        if (!num_cell(&g.c[i], &t[i])) { fail(out, "QEVOLVE: times: cell %d is not a number", i + 1); goto done; }
    if (!use_backend(x[5], &name, &remote, why, sizeof why)) { fail(out, "%s", why); goto done; }
    qarm_evolution ev = {&h, &o, t, (uint32_t)k, QARM_EV_AUTO, 0, 0, init_state, eps, 0, 0};
    if (qarm_rt_evolve(&ev, vals, &bound, &err, &how, &steps) < 0) { fail(out, "%s", qarm_lib_last_message()); goto done; }
    ok = r_grid(out, g.rows, g.cols);
    for (int i = 0; ok && i < k; i++) g_num(out, i, vals[i]);
done:
    free(ht); free(ot); free(t); free(vals);
    return ok;
}

/* ---------------------------------------------------------------- the table */
const qn_function qn_functions[] = {
    {"QNATIVE", 1, "[backend]", "The QNative add-in: its version, and what a backend is.",
     {"exact (the default), simulator, ibm or qdmi"}},
    {"QRAND", 3, "[rows],[columns],[backend]",
     "Random numbers from 0 to 1. With the backend ibm or qdmi they are measured on a quantum computer.",
     {"how many rows of numbers (1)", "how many columns (1)", "exact (the default: pseudo-random), simulator, ibm or qdmi"}},
    {"QCOUNTS", 4, "circuit,[shots],[backend],[outcomes]",
     "Runs a quantum circuit and measures every qubit: a table of outcomes and how often each came.",
     {"the gates: text such as \"h 0; cx 0 1\", or a range with one gate in each row (gate, qubits, angle)",
      "how many times the circuit is run (1000)", "exact (the default), simulator, ibm or qdmi",
      "outcomes such as 00 and 11: the result is then their counts, in the same shape"}},
    {"QENERGY", 5, "hamiltonian,ansatz,parameters,[shots],[backend]",
     "The energy of a Hamiltonian in the state an ansatz circuit prepares, for one or many sets of parameters.",
     {"rows of a Pauli string and its coefficient, such as ZZ and 0.5", "the circuit, its rotations naming a parameter: \"ry 0 p0; x 1; cx 0 1\"",
      "the parameters: one row for each energy (any shape when there is one parameter)", "shots for each measurement (the backend's)",
      "exact (the default), simulator, ibm or qdmi"}},
    {"QVQE", 5, "hamiltonian,ansatz,[start],[backend],[iterations]",
     "Finds the parameters with the lowest energy (VQE): the energy, then the parameters, in a row.",
     {"rows of a Pauli string and its coefficient", "the circuit, its rotations naming a parameter", "where to start: one number for each parameter (zeros)",
      "exact (the default), simulator, ibm or qdmi", "steps of the optimizer; needed for ibm and qdmi, where each is a job"}},
    {"QEVOLVE", 6, "hamiltonian,observable,times,[initial],[accuracy],[backend]",
     "Time evolution under a Hamiltonian: the value of an observable at each time.",
     {"rows of a Pauli string and its coefficient", "what is measured: a Pauli string such as ZIII, or rows as for the Hamiltonian",
      "the times", "the state at time 0, as bits such as 0101 (all 0)", "the largest error allowed (0.001)",
      "exact (the default), simulator, ibm or qdmi"}}};
const int qn_function_count = (int)(sizeof qn_functions / sizeof qn_functions[0]);

static int (*const CALLS[])(const qn_arg *const a[], qn_result *out) = {f_native, f_rand, f_counts, f_energy, f_vqe, f_evolve};

int qn_call(int f, const qn_arg *const args[], qn_result *out)
{
    memset(out, 0, sizeof *out);
    if (f < 0 || f >= qn_function_count || !args) return fail(out, "no such function");
    if (!g_ready) qn_init(NULL, NULL, NULL);
    if (CALLS[f](args, out)) return 1;
    char why[sizeof out->error];
    memcpy(why, out->error, sizeof why);         /* the cells of a result that was begun are not the result */
    qn_free(out);
    memcpy(out->error, why, sizeof why);
    return 0;
}
