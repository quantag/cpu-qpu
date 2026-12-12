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
 *   =QAOA(cost, [layers], [shots], [backend], [iterations])        the bits with a small cost (a QUBO)
 *
 * This file is the Excel adapter of the QNative functions (bindings/core/qnative_core.c has the functions
 * themselves, the same for every host): it turns Excel's values into the core's, a result into a value or an array
 * for the cells, a failed call into the text "#QNATIVE! ...", and registers the functions with Excel. A range
 * arrives as a grid with one statement in each row; README.md has the details.
 *
 * The backend is an argument, "exact" when it is left out: a workbook sends nothing to a quantum computer unless a
 * cell says "ibm" or "qdmi" (their settings: config.json beside the add-in, or the one QARM_CONFIG names). The
 * functions are not volatile: Excel calls them again only when their inputs change.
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
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "excel_capi.h"
#include "qnative_core.h"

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

static LPXLOPER12 r_fail(const char *why)
{
    char msg[640];
    snprintf(msg, sizeof msg, "#QNATIVE! %s", why);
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

/* ---------------------------------------------------------------- Excel's values, and the core's */
/* an argument of Excel as the core's: the cells of a range, or one value. *keep: its memory (free) */
static int arg_in(const XLOPER12 *x, qn_arg *a, void **keep)
{
    const XLOPER12 *c = x;
    int rows = 1, cols = 1, multi = x && XLTYPE(x) == xltypeMulti;
    *keep = NULL;
    memset(a, 0, sizeof *a);
    if (!x) return 1;                            /* left out */
    if (multi) { c = x->val.array.lparray; rows = x->val.array.rows; cols = x->val.array.columns; }
    size_t n = (size_t)rows * (size_t)cols, chars = 0;
    for (size_t i = 0; i < n; i++)
        if (XLTYPE(&c[i]) == xltypeStr) chars += (c[i].val.str ? (size_t)c[i].val.str[0] : 0) + 1;
    qn_cell *cells = malloc(sizeof *cells * (n ? n : 1) + chars);
    if (!cells) return 0;
    char *text = (char *)(cells + (n ? n : 1));
    for (size_t i = 0; i < n; i++) {
        qn_cell *o = &cells[i];
        o->num = 0;
        o->text = NULL;
        switch (XLTYPE(&c[i])) {
        case xltypeStr: {
            size_t len = c[i].val.str ? (size_t)c[i].val.str[0] : 0;
            for (size_t k = 0; k < len; k++) text[k] = c[i].val.str[k + 1] < 128 ? (char)c[i].val.str[k + 1] : '?';
            text[len] = 0;
            o->kind = QN_TEXT;
            o->text = text;
            text += len + 1;
            break;
        }
        case xltypeNum: o->kind = QN_NUM; o->num = c[i].val.num; break;
        case xltypeInt: o->kind = QN_NUM; o->num = c[i].val.w; break;
        case xltypeBool: o->kind = QN_NUM; o->num = c[i].val.xbool ? 1 : 0; break;
        case xltypeMissing: case xltypeNil: o->kind = QN_NONE; break;
        default: o->kind = QN_ERROR;
        }
    }
    *keep = cells;
    *a = (qn_arg){cells, rows, cols, multi};
    return 1;
}

/* a result of the core for Excel: an array for the cells, or a value when it is 1 x 1 */
static LPXLOPER12 result_out(const qn_result *r)
{
    LPXLOPER12 out = r_grid(r->rows, r->cols);
    for (int i = 0; out && i < r->rows * r->cols; i++)
        switch (r->c[i].kind) {
        case QN_NUM: g_num(out, i, r->c[i].num); break;
        case QN_TEXT: g_text(out, i, r->c[i].text); break;
        case QN_ERROR: g_error(out, i, r->c[i].num ? xlerrNum : xlerrValue); break;
        default: g_text(out, i, "");
        }
    return r_shape(out);
}

/* ---------------------------------------------------------------- the runtime */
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

/* no jobs to a quantum computer from a dialog */
static int guard(const char *backend, int remote, char *why, size_t len)
{
    if (!remote || !in_dialog()) return 1;
    snprintf(why, len, "not sent to %s while this dialog is open: press OK", backend);
    return 0;
}

static void init(void)
{
    static int done;
    static char anchor;
    char path[900] = "", config[1024] = "";
    if (done) return;
    done = 1;
#ifdef _WIN32                                    /* config.json beside the add-in */
    HMODULE self = NULL;
    if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                           (LPCSTR)&anchor, &self)) {
        DWORD n = GetModuleFileNameA(self, path, (DWORD)sizeof path);
        if (n == 0 || n >= sizeof path) path[0] = 0;
    }
#else
    Dl_info info;
    if (dladdr(&anchor, &info) && info.dli_fname) snprintf(path, sizeof path, "%s", info.dli_fname);
#endif
    char *slash = strrchr(path, '\\');
    char *other = strrchr(path, '/');
    if (other > slash) slash = other;
    if (slash) snprintf(config, sizeof config, "%.*sconfig.json", (int)(slash - path + 1), path);
    qn_init("Excel", config, guard);
}

/* ---------------------------------------------------------------- the worksheet functions */
static LPXLOPER12 run(int f, LPXLOPER12 x0, LPXLOPER12 x1, LPXLOPER12 x2, LPXLOPER12 x3, LPXLOPER12 x4, LPXLOPER12 x5)
{
    LPXLOPER12 x[QN_MAX_ARGS] = {x0, x1, x2, x3, x4, x5}, out = NULL;
    qn_arg a[QN_MAX_ARGS];
    const qn_arg *p[QN_MAX_ARGS];
    void *keep[QN_MAX_ARGS] = {NULL, NULL, NULL, NULL, NULL, NULL};
    qn_result r;
    int n = qn_functions[f].nargs, ok = 1;
    init();
    for (int i = 0; i < QN_MAX_ARGS; i++) p[i] = NULL;
    for (int i = 0; ok && i < n; i++) {
        ok = arg_in(x[i], &a[i], &keep[i]);
        p[i] = &a[i];
    }
    if (ok) {
        if (qn_call(f, p, &r)) out = result_out(&r);
        else if (r.error[0]) out = r_fail(r.error);
        qn_free(&r);
    }
    for (int i = 0; i < QN_MAX_ARGS; i++) free(keep[i]);
    return out;                                  /* NULL (no memory): Excel shows #NUM! */
}

XLL_EXPORT LPXLOPER12 XLL_CALL QNATIVE(LPXLOPER12 backend) { return run(QN_F_NATIVE, backend, NULL, NULL, NULL, NULL, NULL); }

XLL_EXPORT LPXLOPER12 XLL_CALL QRAND(LPXLOPER12 rows, LPXLOPER12 cols, LPXLOPER12 backend)
{
    return run(QN_F_RAND, rows, cols, backend, NULL, NULL, NULL);
}

XLL_EXPORT LPXLOPER12 XLL_CALL QCOUNTS(LPXLOPER12 circuit, LPXLOPER12 shots, LPXLOPER12 backend, LPXLOPER12 outcomes)
{
    return run(QN_F_COUNTS, circuit, shots, backend, outcomes, NULL, NULL);
}

XLL_EXPORT LPXLOPER12 XLL_CALL QENERGY(LPXLOPER12 hamiltonian, LPXLOPER12 ansatz, LPXLOPER12 parameters, LPXLOPER12 shots,
                                       LPXLOPER12 backend)
{
    return run(QN_F_ENERGY, hamiltonian, ansatz, parameters, shots, backend, NULL);
}

XLL_EXPORT LPXLOPER12 XLL_CALL QVQE(LPXLOPER12 hamiltonian, LPXLOPER12 ansatz, LPXLOPER12 start, LPXLOPER12 backend,
                                    LPXLOPER12 iterations)
{
    return run(QN_F_VQE, hamiltonian, ansatz, start, backend, iterations, NULL);
}

XLL_EXPORT LPXLOPER12 XLL_CALL QEVOLVE(LPXLOPER12 hamiltonian, LPXLOPER12 observable, LPXLOPER12 times, LPXLOPER12 initial,
                                       LPXLOPER12 accuracy, LPXLOPER12 backend)
{
    return run(QN_F_EVOLVE, hamiltonian, observable, times, initial, accuracy, backend);
}

XLL_EXPORT LPXLOPER12 XLL_CALL QAOA(LPXLOPER12 cost, LPXLOPER12 layers, LPXLOPER12 shots, LPXLOPER12 backend, LPXLOPER12 iterations)
{
    return run(QN_F_QAOA, cost, layers, shots, backend, iterations, NULL);
}

/* ---------------------------------------------------------------- the add-in */
XLL_EXPORT int XLL_CALL xlAutoOpen(void)
{
    XLOPER12 module, v[16], id;
    LPXLOPER12 a[16], pm = &module;
    init();
    if (excel(xlGetName, &module, 0, NULL) != xlretSuccess) return 1;
    for (int f = 0; f < qn_function_count; f++) {    /* the core's table: each a function of values (Q) to a value */
        const qn_function *fn = &qn_functions[f];
        int nargs = fn->nargs, n = 10 + nargs;
        char types[QN_MAX_ARGS + 2];
        memset(types, 'Q', (size_t)nargs + 1);
        types[nargs + 1] = 0;
        const char *text[16] = {NULL, fn->name, types, fn->name, fn->args, NULL, "QNative", NULL, NULL, fn->help};
        for (int i = 0; i < nargs; i++) text[10 + i] = fn->arg[i];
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

/* the name in Excel's Add-ins dialog, with the release the add-in was built for */
XLL_EXPORT LPXLOPER12 XLL_CALL xlAddInManagerInfo12(LPXLOPER12 action)
{
    static XLOPER12 info;
    static XCHAR name[96];
    char text[80];
    double what = 0;
    if (action && XLTYPE(action) == xltypeNum) what = action->val.num;
    else if (action && XLTYPE(action) == xltypeInt) what = action->val.w;
    if (what == 1) {
        int n = snprintf(text, sizeof text, "QNative%s%s: quantum functions (Quantag)", QN_RELEASE[0] ? " " : "",
                         QN_RELEASE);
        if (n < 0 || n >= (int)sizeof text) n = (int)strlen(text);
        name[0] = (XCHAR)n;
        for (int i = 0; i < n; i++) name[i + 1] = (XCHAR)(unsigned char)text[i];
        info.xltype = xltypeStr;
        info.val.str = name;
    } else {
        info.xltype = xltypeErr;
        info.val.err = xlerrValue;
    }
    return &info;
}
