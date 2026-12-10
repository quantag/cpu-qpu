/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * The part of Excel's C API that an XLL of worksheet functions needs, declared here so that the add-in builds
 * without the Excel XLL SDK: the XLOPER12 value (64-bit Excel: 32 bytes, the type at offset 24), the type bits,
 * and the three calls qnative_xll.c makes into Excel. Excel's own entry point is the function "MdCallBack12" that
 * the Excel process exports; an XLL looks it up in the process that loaded it.
 *
 * Strings are counted: str[0] is the length, the characters follow (UTF-16, at most 32767, no terminator). */
#ifndef QNATIVE_EXCEL_CAPI_H
#define QNATIVE_EXCEL_CAPI_H
#include <stddef.h>
#include <stdint.h>

typedef uint16_t XCHAR;                          /* a UTF-16 code unit (WCHAR) */
typedef int32_t RW, COL;
typedef uintptr_t IDSHEET;

typedef struct { RW rwFirst, rwLast; COL colFirst, colLast; } XLREF12;
typedef struct { uint16_t count; XLREF12 reftbl[1]; } XLMREF12;

typedef struct xloper12 {
    union {
        double num;                              /* xltypeNum */
        XCHAR *str;                              /* xltypeStr */
        int32_t xbool;                           /* xltypeBool */
        int32_t err;                             /* xltypeErr */
        int32_t w;                               /* xltypeInt */
        struct { uint16_t count; XLREF12 ref; } sref;
        struct { XLMREF12 *lpmref; IDSHEET idSheet; } mref;
        struct { struct xloper12 *lparray; RW rows; COL columns; } array;         /* xltypeMulti, row by row */
        struct { union { int32_t level, tbctrl; IDSHEET idSheet; } valflow; RW rw; COL col; uint8_t xlflow; } flow;
        struct { union { uint8_t *lpbData; void *hdata; } h; int32_t cbData; } bigdata;
    } val;
    uint32_t xltype;
} XLOPER12, *LPXLOPER12;

#if UINTPTR_MAX == 0xFFFFFFFFFFFFFFFFu           /* the layout 64-bit Excel uses */
typedef char qnative_xloper12_size[(sizeof(XLOPER12) == 32 && offsetof(XLOPER12, xltype) == 24) ? 1 : -1];
#endif

enum {
    xltypeNum = 0x0001, xltypeStr = 0x0002, xltypeBool = 0x0004, xltypeRef = 0x0008, xltypeErr = 0x0010,
    xltypeFlow = 0x0020, xltypeMulti = 0x0040, xltypeMissing = 0x0080, xltypeNil = 0x0100, xltypeSRef = 0x0400,
    xltypeInt = 0x0800,
    xlbitXLFree = 0x1000,                        /* Excel's memory: give it back with xlFree */
    xlbitDLLFree = 0x4000                        /* the XLL's memory: Excel calls xlAutoFree12 when it is done */
};
#define XLTYPE(x) ((x)->xltype & 0x0FFFu)

enum { xlerrNull = 0, xlerrDiv0 = 7, xlerrValue = 15, xlerrRef = 23, xlerrName = 29, xlerrNum = 36, xlerrNA = 42 };
enum { xlretSuccess = 0, xlretInvXlfn = 2, xlretInvCount = 4, xlretInvXloper = 8, xlretFailed = 32 };

/* the calls: xlFree and xlGetName are for XLLs only (0x4000 | n); xlfRegister is the REGISTER function */
enum { xlFree = 0x4000, xlGetName = 0x4009, xlfRegister = 149 };

#ifdef _WIN32
#define XLL_CALL __stdcall
#define XLL_EXPORT __declspec(dllexport)
#else                                            /* built elsewhere only to test it (tests/test_excel_xll.py) */
#define XLL_CALL
#define XLL_EXPORT __attribute__((visibility("default")))
#endif

/* Excel's entry point: (function, number of arguments, the arguments, the result) */
typedef int (XLL_CALL *excel12_entry)(int xlfn, int count, LPXLOPER12 *args, LPXLOPER12 result);
#define EXCEL12_ENTRY_NAME "MdCallBack12"

#endif
