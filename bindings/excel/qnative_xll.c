/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * QNative for Excel: an XLL add-in (qnative.xll) whose worksheet functions run on libqarm, the QISA runtime, linked
 * into the add-in. One file, no macros, nothing else to install.
 *
 *   =QNATIVE([backend])                                            what is loaded, and what a backend is
 *   =QRAND([rows], [columns], [backend])                           random numbers in [0, 1) (QRAND)
 *   =QCOUNTS(circuit, [shots], [backend], [outcomes])              a circuit measured: outcome, count (QCIRC)
 *   =QENERGY(hamiltonian, ansatz, parameters, [shots], [backend])  <psi(theta)|H|psi(theta)> (QEXPECTN)
 *   =QVQE(hamiltonian, ansatz, [start], [backend], [iterations])   the lowest energy and its parameters
 *   =QEVOLVE(hamiltonian, observable, times, [initial], [accuracy], [backend])     <O(t)> under H (QEVOLVE)
 *
 * A circuit is text ("h 0; cx 0 1; ry 1 pi/2") or a range with one gate per row (gate, qubits, angle). A Hamiltonian
 * is a range of rows (Pauli string, coefficient); the last character of a Pauli string, and of an outcome, is qubit
 * 0. An ansatz is a circuit whose rotations name a parameter: "ry 0 p0; x 1; cx 0 1". README.md has the details.
 *
 * The backend is an argument, "exact" when it is left out: a workbook sends nothing to a quantum computer unless a
 * cell says "ibm" or "qdmi" (their settings: config.json beside the add-in, or the one QARM_CONFIG names). The
 * functions are not volatile: Excel calls them again only when their inputs change. A failed call shows its reason
 * as text, "#QNATIVE! ...".
 *
 * Excel's C API is declared in excel_capi.h. Windows, 64-bit Excel; elsewhere this file is built only to test it
 * against a stand-in for Excel (mock_excel.c, tests/test_excel_xll.py). */
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#include <windows.h>
#else
#ifndef _GNU_SOURCE
#define _GNU_SOURCE                              /* dladdr */
#endif
#include <dlfcn.h>
#endif
#include <ctype.h>
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "excel_capi.h"
#include "qarm.h"
#include "qarm_opt.h"

#define ADDIN_VERSION "1.0"
#define MAX_CELLS 4096                           /* numbers per QRAND, energies per QENERGY, times per QEVOLVE */
#define MAX_SHOTS 1000000
#define LOCAL_QUBITS 24                          /* a circuit on exact or simulator: as libqarm's state vector */

/* ---------------------------------------------------------------- Excel */
static int excel(int xlfn, LPXLOPER12 result, int count, LPXLOPER12 *args)
{
    static excel12_entry entry;
    if (!entry) {
#ifdef _WIN32
        HMODULE process = GetModuleHandleW(NULL);
        FARPROC p = process ? GetProcAddress(process, EXCEL12_ENTRY_NAME) : NULL;
#else
        void *p = dlsym(RTLD_DEFAULT, EXCEL12_ENTRY_NAME);
#endif
        memcpy(&entry, &p, sizeof entry);
    }
    return entry ? entry(xlfn, count, args, result) : xlretFailed;
}

/* a counted UTF-16 string (malloc) from ASCII text */
static XCHAR *xs(const char *s)
{
    size_t n = strlen(s);
    if (n > 32767) n = 32767;
    XCHAR *x = malloc(sizeof *x * (n + 2));
    if (!x) return NULL;
    x[0] = (XCHAR)n;
    for (size_t i = 0; i < n; i++) x[i + 1] = (unsigned char)s[i] < 128 ? (XCHAR)s[i] : (XCHAR)'?';
    x[n + 1] = 0;
    return x;
}

/* ---------------------------------------------------------------- results: the add-in's memory (xlAutoFree12) */
static LPXLOPER12 r_new(uint32_t type)
{
    LPXLOPER12 r = calloc(1, sizeof *r);
    if (r) r->xltype = type | xlbitDLLFree;
    return r;                                    /* NULL: Excel shows #NUM! */
}

static LPXLOPER12 r_text(const char *s)
{
    LPXLOPER12 r = r_new(xltypeStr);
    if (r && !(r->val.str = xs(s))) { free(r); r = NULL; }
    return r;
}

static LPXLOPER12 r_fail(const char *fmt, ...)
{
    char msg[600] = "#QNATIVE! ";
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg + 10, sizeof msg - 10, fmt, ap);
    va_end(ap);
    return r_text(msg);
}

static LPXLOPER12 r_grid(int rows, int cols)     /* every cell the number 0 until set */
{
    LPXLOPER12 r = r_new(xltypeMulti);
    if (!r) return NULL;
    r->val.array.lparray = calloc((size_t)rows * (size_t)cols, sizeof(XLOPER12));
    if (!r->val.array.lparray) { free(r); return NULL; }
    r->val.array.rows = rows;
    r->val.array.columns = cols;
    for (int i = 0; i < rows * cols; i++) r->val.array.lparray[i].xltype = xltypeNum;
    return r;
}

static void g_num(LPXLOPER12 g, int i, double v) { g->val.array.lparray[i].xltype = xltypeNum; g->val.array.lparray[i].val.num = v; }

static void g_text(LPXLOPER12 g, int i, const char *s)
{
    XCHAR *x = xs(s);
    g->val.array.lparray[i].xltype = x ? xltypeStr : xltypeErr;
    if (x) g->val.array.lparray[i].val.str = x;
    else g->val.array.lparray[i].val.err = xlerrNum;
}

static void g_error(LPXLOPER12 g, int i, int err) { g->val.array.lparray[i].xltype = xltypeErr; g->val.array.lparray[i].val.err = err; }

/* a grid, or its one cell as a value when it is 1 x 1 */
static LPXLOPER12 r_shape(LPXLOPER12 g)
{
    if (!g || g->val.array.rows * g->val.array.columns != 1) return g;
    XLOPER12 one = g->val.array.lparray[0];
    free(g->val.array.lparray);
    g->val = one.val;
    g->xltype = one.xltype | xlbitDLLFree;
    return g;
}

XLL_EXPORT void XLL_CALL xlAutoFree12(LPXLOPER12 p)
{
    if (!p) return;
    if (XLTYPE(p) == xltypeMulti && p->val.array.lparray) {
        size_t n = (size_t)p->val.array.rows * (size_t)p->val.array.columns;
        for (size_t i = 0; i < n; i++)
            if (XLTYPE(&p->val.array.lparray[i]) == xltypeStr) free(p->val.array.lparray[i].val.str);
        free(p->val.array.lparray);
    } else if (XLTYPE(p) == xltypeStr)
        free(p->val.str);
    free(p);
}

/* ---------------------------------------------------------------- arguments */
typedef struct { const XLOPER12 *c; int rows, cols; } grid;

static grid as_grid(const XLOPER12 *x)
{
    grid g = {x, 1, 1};
    if (x && XLTYPE(x) == xltypeMulti) {
        g.c = x->val.array.lparray;
        g.rows = x->val.array.rows;
        g.cols = x->val.array.columns;
    }
    return g;
}

static int missing(const XLOPER12 *x) { return !x || XLTYPE(x) == xltypeMissing || XLTYPE(x) == xltypeNil; }

/* a cell as text (ASCII): a string as it is, a number as written, an empty cell ""; 0: an error value, or too long */
static int cell_text(const XLOPER12 *x, char *buf, size_t n)
{
    buf[0] = 0;
    switch (XLTYPE(x)) {
    case xltypeStr: {
        size_t len = x->val.str ? x->val.str[0] : 0;
        if (len >= n) return 0;
        for (size_t i = 0; i < len; i++) buf[i] = x->val.str[i + 1] < 128 ? (char)x->val.str[i + 1] : '?';
        buf[len] = 0;
        return 1;
    }
    case xltypeNum: snprintf(buf, n, "%.17g", x->val.num); return 1;
    case xltypeInt: snprintf(buf, n, "%d", (int)x->val.w); return 1;
    case xltypeBool: snprintf(buf, n, "%d", x->val.xbool ? 1 : 0); return 1;
    case xltypeMissing: case xltypeNil: return 1;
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

/* a number from an argument or a cell */
static int num_of(const XLOPER12 *x, double *v)
{
    char buf[80];
    if (!x) return 0;
    if (XLTYPE(x) == xltypeMulti) x = x->val.array.lparray;
    switch (XLTYPE(x)) {
    case xltypeNum: *v = x->val.num; return isfinite(*v);
    case xltypeInt: *v = x->val.w; return 1;
    case xltypeBool: *v = x->val.xbool ? 1 : 0; return 1;
    case xltypeStr: return cell_text(x, buf, sizeof buf) && real_of(buf, v);
    default: return 0;
    }
}

/* an optional whole number in lo..hi */
static int opt_int(const XLOPER12 *x, int dflt, int lo, int hi, int *out)
{
    double v = dflt;
    if (!missing(x) && !num_of(x, &v)) return 0;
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

/* an argument as statements: each row of a range is one (a text cell may hold several, with semicolons) */
static int st_read(const XLOPER12 *x, stmts *L, const char *what, char *why, size_t len)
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

static int circuit_of(const XLOPER12 *x, qarm_gate **gates, qarm_circuit *c, char *why, size_t len)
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
static int hamiltonian_of(const XLOPER12 *arg, const char *what, qarm_pauli **terms, qarm_hamiltonian *h, char *why, size_t len)
{
    stmts L;
    *terms = NULL;
    if (!st_read(arg, &L, what, why, len)) { free(L.s); return 0; }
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
static int ansatz_of(const XLOPER12 *arg, int qubits, qarm_op **ops, qarm_ansatz *a, char *why, size_t len)
{
    stmts L;
    *ops = NULL;
    if (!st_read(arg, &L, "ansatz", why, len)) { free(L.s); return 0; }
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

static void quiet(const char *message, void *user) { (void)message; (void)user; }   /* kept: qarm_lib_last_message */

static void init(void)
{
    static int done;
    if (done) return;
    done = 1;
    qarm_lib_on_message(quiet, NULL);            /* Excel has no console */
    const char *env = qarm_lib_get("QARM_CONFIG");
    if (env && *env)
        snprintf(g_config, sizeof g_config, "%s", env);
    else {                                       /* config.json beside the add-in */
        char path[900] = "";
#ifdef _WIN32
        HMODULE self = NULL;
        if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                               (LPCSTR)&g_config, &self)) {
            DWORD n = GetModuleFileNameA(self, path, (DWORD)sizeof path);
            if (n == 0 || n >= sizeof path) path[0] = 0;
        }
#else
        Dl_info info;
        if (dladdr(&g_config, &info) && info.dli_fname) snprintf(path, sizeof path, "%s", info.dli_fname);
#endif
        char *slash = strrchr(path, '\\');
        char *other = strrchr(path, '/');
        if (other > slash) slash = other;
        if (slash) {
            snprintf(g_config, sizeof g_config, "%.*sconfig.json", (int)(slash - path + 1), path);
            FILE *f = fopen(g_config, "rb");
            if (f) { fclose(f); qarm_lib_set("QARM_CONFIG", g_config); }
            else g_config[0] = 0;
        }
    }
    /* not the environment's backend, nor the file's: only a cell's backend argument sends work to a QPU */
    qarm_lib_set("QARM_BACKEND", "exact");
}

#ifdef _WIN32
/* Excel calls a function at each keystroke in its Function Arguments and Replace dialogs (windows of the class
 * bosa_sdm_XL...): no jobs go to a quantum computer from there */
static BOOL CALLBACK dialog_window(HWND w, LPARAM found)
{
    char cls[32];
    if (GetClassNameA(w, cls, sizeof cls) && !strncmp(cls, "bosa_sdm_XL", 11)) { *(int *)found = 1; return FALSE; }
    return TRUE;
}
static int in_dialog(void)
{
    int found = 0;
    EnumThreadWindows(GetCurrentThreadId(), dialog_window, (LPARAM)&found);
    return found;
}
#else
static int in_dialog(void) { return 0; }
#endif

/* the backend of a call: the argument, "exact" when it is left out; *remote: a device (ibm, qdmi) */
static int use_backend(const XLOPER12 *x, const char **name, int *remote, char *why, size_t len)
{
    static const char *const NAMES[] = {"exact", "simulator", "ibm", "qdmi"};
    char text[64] = "";
    init();
    int ok = missing(x) || cell_text(XLTYPE(x) == xltypeMulti ? x->val.array.lparray : x, text, sizeof text);
    if (ok && !text[0]) strcpy(text, "exact");
    size_t k = 0;
    while (k < 4 && !same(NAMES[k], text)) k++;
    if (k == 4) { snprintf(why, len, "backend \"%s\": exact, simulator, ibm or qdmi", text); return 0; }
    *name = NAMES[k];
    *remote = k >= 2;
    if (*remote && in_dialog()) { snprintf(why, len, "not sent to %s while this dialog is open: press OK", NAMES[k]); return 0; }
    if (strcmp(qarm_lib_backend(), NAMES[k]) && qarm_lib_set("QARM_BACKEND", NAMES[k]) < 0) {
        snprintf(why, len, "%s", qarm_lib_last_message());
        return 0;
    }
    return 1;
}

/* ---------------------------------------------------------------- the worksheet functions */
XLL_EXPORT LPXLOPER12 XLL_CALL QNATIVE(LPXLOPER12 backend)
{
    char why[400], text[2048];
    const char *name;
    int remote;
    qarm_capabilities caps;
    if (!use_backend(backend, &name, &remote, why, sizeof why)) return r_fail("%s", why);
    qarm_rt_caps(&caps);
    uint32_t v = qarm_lib_version(), isa = qarm_lib_isa();
    snprintf(text, sizeof text, "QNative for Excel %s (libqarm %u.%u.%u, QISA %u.%u); backend %s: %s%s; config: %s",
             ADDIN_VERSION, v >> 16, (v >> 8) & 255, v & 255, isa >> 8, isa & 255, name,
             !strcmp(name, "exact") ? "exact results on this computer" :
             !strcmp(name, "simulator") ? "measurements sampled on this computer" : caps.backend + 9,
             caps.flags & QARM_CAPS_HARDWARE ? ", quantum hardware" : "", g_config[0] ? g_config : "none");
    return r_text(text);
}

XLL_EXPORT LPXLOPER12 XLL_CALL QRAND(LPXLOPER12 rows, LPXLOPER12 cols, LPXLOPER12 backend)
{
    char why[400];
    const char *name;
    int remote, r, c;
    if (!opt_int(rows, 1, 1, MAX_CELLS, &r) || !opt_int(cols, 1, 1, MAX_CELLS, &c) || r * c > MAX_CELLS)
        return r_fail("QRAND: rows and columns, at most %d numbers", MAX_CELLS);
    if (!use_backend(backend, &name, &remote, why, sizeof why)) return r_fail("%s", why);
    int n = r * c;
    uint8_t *bytes = malloc((size_t)n * 8);
    LPXLOPER12 out = r_grid(r, c);
    if (!bytes || !out) { free(bytes); xlAutoFree12(out); return NULL; }
    if (qarm_rt_rand(bytes, n * 8) < 0) {
        free(bytes);
        xlAutoFree12(out);
        return r_fail("%s", qarm_lib_last_message());
    }
    for (int i = 0; i < n; i++) {                /* 53 bits of each 8 bytes: uniform in [0, 1) */
        uint64_t u = 0;
        for (int j = 0; j < 8; j++) u = u << 8 | bytes[8 * i + j];
        g_num(out, i, (double)(u >> 11) / 9007199254740992.0);
    }
    free(bytes);
    return r_shape(out);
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

XLL_EXPORT LPXLOPER12 XLL_CALL QCOUNTS(LPXLOPER12 circuit, LPXLOPER12 shots, LPXLOPER12 backend, LPXLOPER12 outcomes)
{
    char why[400], text[80];
    const char *name;
    int remote, n;
    qarm_gate *gates;
    qarm_circuit c;
    if (!opt_int(shots, 1000, 1, MAX_SHOTS, &n)) return r_fail("QCOUNTS: shots, 1 to %d", MAX_SHOTS);
    if (!circuit_of(circuit, &gates, &c, why, sizeof why)) return r_fail("%s", why);
    if (!use_backend(backend, &name, &remote, why, sizeof why)) { free(gates); return r_fail("%s", why); }
    if (!remote && c.qubits > LOCAL_QUBITS) {       /* 2^qubits amplitudes on this computer */
        free(gates);
        return r_fail("circuit: %u qubits; the %s backend takes up to %d", c.qubits, name, LOCAL_QUBITS);
    }
    uint64_t *s = malloc(sizeof *s * (size_t)n);
    if (!s) { free(gates); return NULL; }
    int rc = qarm_rt_circuit(&c, n, s);
    free(gates);
    if (rc < 0) { free(s); return r_fail("%s", qarm_lib_last_message()); }
    qsort(s, (size_t)n, sizeof *s, by_value);
    int qubits = (int)c.qubits;
    LPXLOPER12 out;
    if (missing(outcomes)) {                     /* a table: outcome, count */
        int distinct = 0;
        for (int i = 0; i < n; i++) distinct += i == 0 || s[i] != s[i - 1];
        out = r_grid(distinct, 2);
        for (int i = 0, row = -1, count = 0; out && i < n; i++) {
            if (i == 0 || s[i] != s[i - 1]) { row++; count = 0; bits_text(s[i], qubits, text); g_text(out, 2 * row, text); }
            g_num(out, 2 * row + 1, ++count);
        }
    } else {                                     /* the counts of the outcomes asked for, in their shape */
        grid g = as_grid(outcomes);
        out = r_grid(g.rows, g.cols);
        for (int i = 0; out && i < g.rows * g.cols; i++) {
            if (!cell_text(&g.c[i], text, sizeof text)) { g_error(out, i, xlerrValue); continue; }
            size_t len = strlen(text);
            if (!len) { g_text(out, i, ""); continue; }
            uint64_t v = 0;
            int ok = len <= (size_t)qubits;      /* a number cell has lost its leading zeros: 11 is 011 */
            for (size_t k = 0; ok && k < len; k++) {
                ok = text[k] == '0' || text[k] == '1';
                v = v << 1 | (uint64_t)(text[k] == '1');
            }
            if (!ok) { g_error(out, i, xlerrValue); continue; }
            int lo = 0, hi = n;                  /* the run of v among the sorted shots */
            while (lo < hi) { int m = (lo + hi) / 2; if (s[m] < v) lo = m + 1; else hi = m; }
            int first = lo;
            hi = n;
            while (lo < hi) { int m = (lo + hi) / 2; if (s[m] <= v) lo = m + 1; else hi = m; }
            g_num(out, i, lo - first);
        }
        out = r_shape(out);
    }
    free(s);
    return out;
}

/* the parameter vectors of an argument: any shape for one parameter (the result has that shape), else one vector
 * per row; no parameters: one energy */
static int thetas_of(const XLOPER12 *arg, int params, double **th, int *k, int *rows, int *cols, char *why, size_t len)
{
    grid g = as_grid(arg);
    *th = NULL;
    if (!params) { *k = *rows = *cols = 1; return 1; }
    if (missing(arg)) { snprintf(why, len, "parameters: missing (%d for each energy)", params); return 0; }
    if (params == 1) { *rows = g.rows; *cols = g.cols; *k = g.rows * g.cols; }
    else if (g.cols == params) { *rows = g.rows; *cols = 1; *k = g.rows; }
    else if (g.cols == 1 && g.rows == params) { *rows = *cols = *k = 1; }      /* one vector, written down a column */
    else { snprintf(why, len, "parameters: %d columns, the ansatz has %d parameters (one row for each energy)", g.cols, params); return 0; }
    if (*k > MAX_CELLS) { snprintf(why, len, "parameters: at most %d energies in one call", MAX_CELLS); return 0; }
    double *t = malloc(sizeof *t * (size_t)*k * (size_t)params);
    if (!t) { snprintf(why, len, "no memory"); return 0; }
    for (int i = 0; i < *k * params; i++)
        if (!num_of(&g.c[i], &t[i])) { free(t); snprintf(why, len, "parameters: cell %d is not a number", i + 1); return 0; }
    *th = t;
    return 1;
}

XLL_EXPORT LPXLOPER12 XLL_CALL QENERGY(LPXLOPER12 hamiltonian, LPXLOPER12 ansatz, LPXLOPER12 parameters, LPXLOPER12 shots,
                                       LPXLOPER12 backend)
{
    char why[400];
    const char *name;
    int remote, n, k, rows, cols;
    qarm_pauli *terms = NULL;
    qarm_op *ops = NULL;
    qarm_hamiltonian h;
    qarm_ansatz a;
    double *th = NULL, *e = NULL, *err = NULL;
    qarm_rt *rt = NULL;
    LPXLOPER12 out = NULL;
    if (!opt_int(shots, 0, 0, MAX_SHOTS, &n)) return r_fail("QENERGY: shots, up to %d (0: the backend's)", MAX_SHOTS);
    if (!hamiltonian_of(hamiltonian, "hamiltonian", &terms, &h, why, sizeof why) ||
        !ansatz_of(ansatz, (int)h.qubits, &ops, &a, why, sizeof why) ||
        !thetas_of(parameters, (int)a.params, &th, &k, &rows, &cols, why, sizeof why) ||
        !use_backend(backend, &name, &remote, why, sizeof why))
        out = r_fail("%s", why);
    else if (qarm_rt_load(&h, &a, &rt) < 0)
        out = r_fail("%s", qarm_lib_last_message());
    else {
        e = malloc(sizeof *e * (size_t)k);
        err = malloc(sizeof *err * (size_t)k);
        static const double none;                /* an ansatz without parameters: no vector to read */
        if (e && err && qarm_rt_expect_n(rt, th ? th : &none, k, n, e, err) >= 0) {
            out = r_grid(rows, cols);
            for (int i = 0; out && i < k; i++) g_num(out, i, e[i]);
            out = r_shape(out);
        } else
            out = r_fail("%s", qarm_lib_last_message());
        qarm_rt_free(rt);
    }
    free(terms); free(ops); free(th); free(e); free(err);
    return out;
}

XLL_EXPORT LPXLOPER12 XLL_CALL QVQE(LPXLOPER12 hamiltonian, LPXLOPER12 ansatz, LPXLOPER12 start, LPXLOPER12 backend,
                                    LPXLOPER12 iterations)
{
    char why[400];
    const char *name;
    int remote, iters;
    qarm_pauli *terms = NULL;
    qarm_op *ops = NULL;
    qarm_hamiltonian h;
    qarm_ansatz a;
    qarm_vqe v;
    static double theta[QARM_OPT_MAX_PARAMS], grad[QARM_OPT_MAX_PARAMS];
    LPXLOPER12 out = NULL;
    if (!opt_int(iterations, 0, 0, 100000, &iters)) return r_fail("QVQE: iterations, a whole number");
    if (!hamiltonian_of(hamiltonian, "hamiltonian", &terms, &h, why, sizeof why) ||
        !ansatz_of(ansatz, (int)h.qubits, &ops, &a, why, sizeof why) ||
        !use_backend(backend, &name, &remote, why, sizeof why)) {
        out = r_fail("%s", why);
        goto done;
    }
    int p = (int)a.params;
    memset(theta, 0, sizeof theta);
    if (!missing(start)) {
        grid g = as_grid(start);
        int ok = g.rows * g.cols == p;
        for (int i = 0; ok && i < p; i++) ok = num_of(&g.c[i], &theta[i]);
        if (!ok) { out = r_fail("QVQE: start: %d number%s, one for each parameter", p, p == 1 ? "" : "s"); goto done; }
    }
    if (remote && !iters) {                      /* each iteration is a job: never by default */
        out = r_fail("QVQE on %s sends one job for each iteration: give the iterations (the 5th argument)", name);
        goto done;
    }
    if (qarm_vqe_load(&h, &a, &v) < 0) { out = r_fail("%s", qarm_lib_last_message()); goto done; }
    double e;
    if (!v.quantum) {                            /* exact energies and gradients: L-BFGS */
        e = qarm_grad(&v, theta, grad);
        if (missing(start) && !(sqrt(qarm__dot(grad, grad, p)) > 1e-9))      /* a flat start: step off it */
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
    if (isnan(e)) { out = r_fail("%s", qarm_lib_last_message()); goto done; }
    out = r_grid(1, 1 + p);                      /* the energy, then the parameters */
    if (out) {
        g_num(out, 0, e);
        for (int i = 0; i < p; i++) g_num(out, 1 + i, theta[i]);
        out = r_shape(out);
    }
done:
    free(terms);
    free(ops);
    return out;
}

XLL_EXPORT LPXLOPER12 XLL_CALL QEVOLVE(LPXLOPER12 hamiltonian, LPXLOPER12 observable, LPXLOPER12 times, LPXLOPER12 initial,
                                       LPXLOPER12 accuracy, LPXLOPER12 backend)
{
    char why[400], text[80];
    const char *name;
    int remote;
    qarm_pauli *ht = NULL, *ot = NULL;
    qarm_hamiltonian h, o;
    double *t = NULL, *vals = NULL, eps = 1e-3, bound = 0, err = 0;
    uint64_t init_state = 0, steps = 0;
    uint32_t how = 0;
    LPXLOPER12 out = NULL;
    grid g = as_grid(times);
    int k = g.rows * g.cols;
    if (missing(times) || k > MAX_CELLS) return r_fail("QEVOLVE: times, 1 to %d of them", MAX_CELLS);
    if (!missing(accuracy) && (!num_of(accuracy, &eps) || !(eps > 0))) return r_fail("QEVOLVE: accuracy, a number above 0");
    if (!hamiltonian_of(hamiltonian, "hamiltonian", &ht, &h, why, sizeof why) ||
        !hamiltonian_of(observable, "observable", &ot, &o, why, sizeof why)) {
        out = r_fail("%s", why);
        goto done;
    }
    if (o.qubits != h.qubits) { out = r_fail("QEVOLVE: the observable has %u qubits, the Hamiltonian %u", o.qubits, h.qubits); goto done; }
    if (!missing(initial)) {                     /* a bit pattern, the last character qubit 0 */
        int ok = cell_text(XLTYPE(initial) == xltypeMulti ? initial->val.array.lparray : initial, text, sizeof text) &&
                 strlen(text) <= h.qubits;
        for (size_t i = 0; ok && text[i]; i++) {
            ok = text[i] == '0' || text[i] == '1';
            init_state = init_state << 1 | (uint64_t)(text[i] == '1');
        }
        if (!ok) { out = r_fail("QEVOLVE: initial: a pattern of up to %u bits, such as 0101", h.qubits); goto done; }
    }
    t = malloc(sizeof *t * (size_t)k);
    vals = malloc(sizeof *vals * (size_t)k);
    if (!t || !vals) goto done;
    for (int i = 0; i < k; i++)
        if (!num_of(&g.c[i], &t[i])) { out = r_fail("QEVOLVE: times: cell %d is not a number", i + 1); goto done; }
    if (!use_backend(backend, &name, &remote, why, sizeof why)) { out = r_fail("%s", why); goto done; }
    qarm_evolution ev = {&h, &o, t, (uint32_t)k, QARM_EV_AUTO, 0, 0, init_state, eps, 0, 0};
    if (qarm_rt_evolve(&ev, vals, &bound, &err, &how, &steps) < 0) { out = r_fail("%s", qarm_lib_last_message()); goto done; }
    out = r_grid(g.rows, g.cols);
    for (int i = 0; out && i < k; i++) g_num(out, i, vals[i]);
    out = r_shape(out);
done:
    free(ht); free(ot); free(t); free(vals);
    return out;
}

/* ---------------------------------------------------------------- the add-in */
static const struct { const char *name, *types, *args, *help; const char *arg[6]; } FUNCTIONS[] = {
    {"QNATIVE", "QQ", "[backend]", "The QNative add-in: its version, and what a backend is.",
     {"exact (the default), simulator, ibm or qdmi"}},
    {"QRAND", "QQQQ", "[rows],[columns],[backend]",
     "Random numbers from 0 to 1. With the backend ibm or qdmi they are measured on a quantum computer.",
     {"how many rows of numbers (1)", "how many columns (1)", "exact (the default: pseudo-random), simulator, ibm or qdmi"}},
    {"QCOUNTS", "QQQQQ", "circuit,[shots],[backend],[outcomes]",
     "Runs a quantum circuit and measures every qubit: a table of outcomes and how often each came.",
     {"the gates: text such as \"h 0; cx 0 1\", or a range with one gate in each row (gate, qubits, angle)",
      "how many times the circuit is run (1000)", "exact (the default), simulator, ibm or qdmi",
      "outcomes such as 00 and 11: the result is then their counts, in the same shape"}},
    {"QENERGY", "QQQQQQ", "hamiltonian,ansatz,parameters,[shots],[backend]",
     "The energy of a Hamiltonian in the state an ansatz circuit prepares, for one or many sets of parameters.",
     {"rows of a Pauli string and its coefficient, such as ZZ and 0.5", "the circuit, its rotations naming a parameter: \"ry 0 p0; x 1; cx 0 1\"",
      "the parameters: one row for each energy (any shape when there is one parameter)", "shots for each measurement (the backend's)",
      "exact (the default), simulator, ibm or qdmi"}},
    {"QVQE", "QQQQQQ", "hamiltonian,ansatz,[start],[backend],[iterations]",
     "Finds the parameters with the lowest energy (VQE): the energy, then the parameters, in a row.",
     {"rows of a Pauli string and its coefficient", "the circuit, its rotations naming a parameter", "where to start: one number for each parameter (zeros)",
      "exact (the default), simulator, ibm or qdmi", "steps of the optimizer; needed for ibm and qdmi, where each is a job"}},
    {"QEVOLVE", "QQQQQQQ", "hamiltonian,observable,times,[initial],[accuracy],[backend]",
     "Time evolution under a Hamiltonian: the value of an observable at each time.",
     {"rows of a Pauli string and its coefficient", "what is measured: a Pauli string such as ZIII, or rows as for the Hamiltonian",
      "the times", "the state at time 0, as bits such as 0101 (all 0)", "the largest error allowed (0.001)",
      "exact (the default), simulator, ibm or qdmi"}}};

XLL_EXPORT int XLL_CALL xlAutoOpen(void)
{
    XLOPER12 module, v[16], id;
    LPXLOPER12 a[16], pm = &module;
    init();
    if (excel(xlGetName, &module, 0, NULL) != xlretSuccess) return 1;
    for (size_t f = 0; f < sizeof FUNCTIONS / sizeof FUNCTIONS[0]; f++) {
        int nargs = (int)strlen(FUNCTIONS[f].types) - 1, n = 10 + nargs;
        const char *text[16] = {NULL, FUNCTIONS[f].name, FUNCTIONS[f].types, FUNCTIONS[f].name, FUNCTIONS[f].args, NULL,
                                "QNative", NULL, NULL, FUNCTIONS[f].help};
        for (int i = 0; i < nargs; i++) text[10 + i] = FUNCTIONS[f].arg[i];
        a[0] = &module;
        for (int i = 1; i < n; i++) {
            memset(&v[i], 0, sizeof v[i]);
            a[i] = &v[i];
            if (i == 5) { v[i].xltype = xltypeNum; v[i].val.num = 1; }        /* a worksheet function */
            else if (!text[i]) v[i].xltype = xltypeMissing;                    /* no shortcut, no help topic */
            else { v[i].xltype = xltypeStr; v[i].val.str = xs(text[i]); if (!v[i].val.str) v[i].xltype = xltypeMissing; }
        }
        excel(xlfRegister, &id, n, a);
        for (int i = 1; i < n; i++)
            if (v[i].xltype == xltypeStr) free(v[i].val.str);
    }
    excel(xlFree, NULL, 1, &pm);
    return 1;
}

XLL_EXPORT int XLL_CALL xlAutoClose(void) { return 1; }

/* the name in Excel's Add-ins dialog */
XLL_EXPORT LPXLOPER12 XLL_CALL xlAddInManagerInfo12(LPXLOPER12 action)
{
    static XLOPER12 info;
    static XCHAR name[64];
    static const char text[] = "QNative: quantum functions (Quantag)";
    double what = 0;
    if (num_of(action, &what) && what == 1) {
        name[0] = (XCHAR)(sizeof text - 1);
        for (size_t i = 0; i < sizeof text - 1; i++) name[i + 1] = (XCHAR)text[i];
        info.xltype = xltypeStr;
        info.val.str = name;
    } else {
        info.xltype = xltypeErr;
        info.val.err = xlerrValue;
    }
    return &info;
}
