/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * A stand-in for Excel, to test qnative.xll without Excel (tests/test_excel_xll.py). It does what Excel does with
 * an XLL of worksheet functions: exports the entry point MdCallBack12, loads the add-in, calls xlAutoOpen and
 * records what it registers, calls the registered functions with values as Excel passes them (numbers, strings,
 * arrays for ranges, missing arguments), and gives results flagged xlbitDLLFree back through xlAutoFree12.
 *
 *   mock_excel qnative.xll < calls
 *
 * Each line of the input is a call: NAME | argument | argument ... An argument is empty (left out), nil (an empty
 * cell), a number, "text", or a range [cell, cell; cell, cell] of numbers, "text" and empty cells. The output has
 * one line for each registration and each call: NAME = result. */
#ifdef _WIN32
#define _CRT_SECURE_NO_WARNINGS
#include <windows.h>
#else
#include <dlfcn.h>
#endif
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "excel_capi.h"

typedef struct { char name[64], types[16]; int nargs; } registered;
static registered reg[64];
static int nreg, frees, bad;
static char xll_path[1024];
static XCHAR *module_name;

static XCHAR *xs(const char *s, size_t n)
{
    XCHAR *x = malloc(sizeof *x * (n + 2));
    x[0] = (XCHAR)n;
    for (size_t i = 0; i < n; i++) x[i + 1] = (XCHAR)(unsigned char)s[i];
    x[n + 1] = 0;
    return x;
}

static void text_of(const XLOPER12 *x, char *buf, size_t n)
{
    size_t len = XLTYPE(x) == xltypeStr && x->val.str ? x->val.str[0] : 0;
    if (len >= n) len = n - 1;
    for (size_t i = 0; i < len; i++) buf[i] = (char)x->val.str[i + 1];
    buf[len] = 0;
}

/* Excel's entry point, as the Excel process exports it */
XLL_EXPORT int XLL_CALL MdCallBack12(int xlfn, int count, LPXLOPER12 *args, LPXLOPER12 result)
{
    if (xlfn == xlGetName && count == 0 && result) {
        module_name = xs(xll_path, strlen(xll_path));
        result->xltype = xltypeStr | xlbitXLFree;
        result->val.str = module_name;
        return xlretSuccess;
    }
    if (xlfn == xlFree) {
        for (int i = 0; i < count; i++)
            if (args[i] && XLTYPE(args[i]) == xltypeStr && args[i]->val.str == module_name) {
                free(module_name);
                module_name = NULL;
                frees++;
            }
        return xlretSuccess;
    }
    if (xlfn == xlfRegister) {
        char module[1024], proc[64], types[16], name[64], argtext[256], help[512];
        if (count < 10 || count > 255 || nreg == 64) { bad++; return xlretInvCount; }
        text_of(args[0], module, sizeof module);
        text_of(args[1], proc, sizeof proc);
        text_of(args[2], types, sizeof types);
        text_of(args[3], name, sizeof name);
        text_of(args[4], argtext, sizeof argtext);
        text_of(args[9], help, sizeof help);
        int nargs = (int)strlen(types) - 1, helps = 0, ok;
        for (int i = 10; i < count; i++) helps += XLTYPE(args[i]) == xltypeStr && args[i]->val.str[0] > 0;
        ok = !strcmp(module, xll_path) && !strcmp(proc, name) && nargs >= 0 && helps == nargs && count == 10 + nargs &&
             XLTYPE(args[5]) == xltypeNum && args[5]->val.num == 1 && XLTYPE(args[6]) == xltypeStr && help[0] &&
             strspn(types, "Q") == strlen(types);
        if (!ok) bad++;
        snprintf(reg[nreg].name, sizeof reg[nreg].name, "%s", proc);
        snprintf(reg[nreg].types, sizeof reg[nreg].types, "%s", types);
        reg[nreg++].nargs = nargs;
        printf("registered %s %s (%s)%s\n", name, types, argtext, ok ? "" : " BAD");
        if (result) { result->xltype = xltypeNum; result->val.num = nreg; }
        return xlretSuccess;
    }
    bad++;
    return xlretInvXlfn;
}

/* ---------------------------------------------------------------- the add-in */
#ifdef _WIN32
static HMODULE lib;
static void *symbol(const char *name) { FARPROC p = GetProcAddress(lib, name); void *v; memcpy(&v, &p, sizeof v); return v; }
#else
static void *lib;
static void *symbol(const char *name) { return dlsym(lib, name); }
#endif

typedef LPXLOPER12 (XLL_CALL *fn1)(LPXLOPER12);
typedef LPXLOPER12 (XLL_CALL *fn2)(LPXLOPER12, LPXLOPER12);
typedef LPXLOPER12 (XLL_CALL *fn3)(LPXLOPER12, LPXLOPER12, LPXLOPER12);
typedef LPXLOPER12 (XLL_CALL *fn4)(LPXLOPER12, LPXLOPER12, LPXLOPER12, LPXLOPER12);
typedef LPXLOPER12 (XLL_CALL *fn5)(LPXLOPER12, LPXLOPER12, LPXLOPER12, LPXLOPER12, LPXLOPER12);
typedef LPXLOPER12 (XLL_CALL *fn6)(LPXLOPER12, LPXLOPER12, LPXLOPER12, LPXLOPER12, LPXLOPER12, LPXLOPER12);

/* ---------------------------------------------------------------- values */
static void show(const XLOPER12 *x)
{
    char buf[2048];
    switch (XLTYPE(x)) {
    case xltypeNum: printf("%.17g", x->val.num); break;
    case xltypeStr: text_of(x, buf, sizeof buf); printf("\"%s\"", buf); break;
    case xltypeErr: printf("#ERR%d", (int)x->val.err); break;
    case xltypeMulti:
        printf("[");
        for (int r = 0; r < x->val.array.rows; r++)
            for (int c = 0; c < x->val.array.columns; c++) {
                if (c) printf(", ");
                else if (r) printf("; ");
                show(&x->val.array.lparray[r * x->val.array.columns + c]);
            }
        printf("]");
        break;
    default: printf("nil");
    }
}

static const char *blanks(const char *p) { while (*p == ' ' || *p == '\t') p++; return p; }

/* a number or "text" at p; the cell is nil when neither is there */
static const char *cell(const char *p, XLOPER12 *x)
{
    char *end;
    memset(x, 0, sizeof *x);
    p = blanks(p);
    if (*p == '"') {
        const char *e = strchr(p + 1, '"');
        if (!e) { x->xltype = xltypeErr; return p + strlen(p); }
        x->xltype = xltypeStr;
        x->val.str = xs(p + 1, (size_t)(e - p - 1));
        return blanks(e + 1);
    }
    double v = strtod(p, &end);
    if (end != p) { x->xltype = xltypeNum; x->val.num = v; return blanks(end); }
    x->xltype = xltypeNil;
    if (!strncmp(p, "nil", 3)) p += 3;
    return blanks(p);
}

static void release(XLOPER12 *x)
{
    if (XLTYPE(x) == xltypeStr) free(x->val.str);
    if (XLTYPE(x) == xltypeMulti) {
        for (int i = 0; i < x->val.array.rows * x->val.array.columns; i++) release(&x->val.array.lparray[i]);
        free(x->val.array.lparray);
    }
}

/* an argument at p, up to the next | that is outside quotes */
static const char *argument(const char *p, XLOPER12 *x)
{
    p = blanks(p);
    memset(x, 0, sizeof *x);
    if (*p == '|' || !*p) { x->xltype = xltypeMissing; return p; }
    if (*p != '[') return cell(p, x);
    int rows = 1, cols = 1, c = 1, quoted = 0;
    for (const char *q = p + 1; *q && (quoted || *q != ']'); q++) {          /* the shape */
        if (*q == '"') quoted = !quoted;
        else if (!quoted && *q == ',') { if (++c > cols) cols = c; }
        else if (!quoted && *q == ';') { rows++; c = 1; }
    }
    x->xltype = xltypeMulti;
    x->val.array.rows = rows;
    x->val.array.columns = cols;
    x->val.array.lparray = calloc((size_t)rows * (size_t)cols, sizeof(XLOPER12));
    for (int i = 0; i < rows * cols; i++) x->val.array.lparray[i].xltype = xltypeNil;
    p++;
    for (int r = 0, k = 0; *p && *p != ']'; ) {
        p = cell(p, &x->val.array.lparray[r * cols + k]);
        if (*p == ',') { k++; p++; }
        else if (*p == ';') { r++; k = 0; p++; }
        else if (*p != ']') break;
    }
    return *p == ']' ? blanks(p + 1) : p;
}

int main(int argc, char **argv)
{
    static char line[65536];
    if (argc < 2) { fprintf(stderr, "usage: mock_excel ADDIN.xll < calls\n"); return 2; }
    snprintf(xll_path, sizeof xll_path, "%s", argv[1]);
#ifdef _WIN32
    lib = LoadLibraryA(xll_path);
#else
    lib = dlopen(xll_path, RTLD_NOW | RTLD_LOCAL);
#endif
    if (!lib) { fprintf(stderr, "mock_excel: cannot load %s\n", xll_path); return 2; }
    int (XLL_CALL *open_)(void), (XLL_CALL *close_)(void);
    void (XLL_CALL *free12)(LPXLOPER12);
    fn1 info;
    void *p;
    p = symbol("xlAutoOpen"); memcpy(&open_, &p, sizeof p);
    p = symbol("xlAutoClose"); memcpy(&close_, &p, sizeof p);
    p = symbol("xlAutoFree12"); memcpy(&free12, &p, sizeof p);
    p = symbol("xlAddInManagerInfo12"); memcpy(&info, &p, sizeof p);
    if (!open_ || !close_ || !free12 || !info) { fprintf(stderr, "mock_excel: not an XLL: an xlAuto function is missing\n"); return 2; }
    printf("xlAutoOpen = %d\n", open_());
    printf("xlFree of the module name: %d; calls Excel does not know: %d\n", frees, bad);
    XLOPER12 one = {{0}, xltypeNum};
    one.val.num = 1;
    printf("xlAddInManagerInfo12 = ");
    show(info(&one));
    printf("\n");

    while (fgets(line, sizeof line, stdin)) {
        char name[64];
        XLOPER12 a[6];
        LPXLOPER12 r = NULL;
        size_t len = strcspn(line, "\r\n");
        line[len] = 0;
        const char *q = blanks(line);
        if (!*q || *q == '#') continue;
        size_t n = strcspn(q, " \t|");
        if (n >= sizeof name) continue;
        memcpy(name, q, n);
        name[n] = 0;
        q = blanks(q + n);
        int f = 0, given = 0;
        while (f < nreg && strcmp(reg[f].name, name)) f++;
        void *sym = f < nreg ? symbol(name) : NULL;
        if (!sym) { printf("%s = not registered\n", name); continue; }
        for (int i = 0; i < 6; i++) {
            if (*q == '|') { q = argument(q + 1, &a[i]); given = i + 1; }
            else { memset(&a[i], 0, sizeof a[i]); a[i].xltype = xltypeMissing; }
        }
        if (given > reg[f].nargs) { printf("%s = too many arguments\n", name); continue; }
        switch (reg[f].nargs) {
        case 1: { fn1 fn; memcpy(&fn, &sym, sizeof sym); r = fn(&a[0]); break; }
        case 2: { fn2 fn; memcpy(&fn, &sym, sizeof sym); r = fn(&a[0], &a[1]); break; }
        case 3: { fn3 fn; memcpy(&fn, &sym, sizeof sym); r = fn(&a[0], &a[1], &a[2]); break; }
        case 4: { fn4 fn; memcpy(&fn, &sym, sizeof sym); r = fn(&a[0], &a[1], &a[2], &a[3]); break; }
        case 5: { fn5 fn; memcpy(&fn, &sym, sizeof sym); r = fn(&a[0], &a[1], &a[2], &a[3], &a[4]); break; }
        case 6: { fn6 fn; memcpy(&fn, &sym, sizeof sym); r = fn(&a[0], &a[1], &a[2], &a[3], &a[4], &a[5]); break; }
        }
        printf("%s = ", name);
        if (!r) printf("#NUM!");                 /* what Excel shows for a null result */
        else {
            show(r);
            if (r->xltype & xlbitDLLFree) free12(r);
            else printf(" (not flagged xlbitDLLFree)");
        }
        printf("\n");
        for (int i = 0; i < 6; i++) release(&a[i]);
    }
    printf("xlAutoClose = %d\n", close_());
    return 0;
}
