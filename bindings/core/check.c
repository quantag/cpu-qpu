/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * A check of libqarm on a device: the QNative functions (qn_call) and the library's own interface (qarm_lib_*),
 * each with the result it must give. It needs no arguments, no files and no network. QN_HOST is the host's name in
 * QNATIVE's text ("Android", "iOS").
 *
 * Android: packaging/build_android.py builds it for every ABI, against the shared library and on its own (static);
 * tests/test_android.py runs it under qemu-user and in Android emulators. On a device:
 *   adb push libqarm.so qnative_check /data/local/tmp/
 *   adb shell "cd /data/local/tmp && chmod 755 qnative_check && LD_LIBRARY_PATH=. ./qnative_check"
 * iOS: packaging/build_ios.py builds it against the package's library, and tests/test_ios.py runs it in the
 * simulator (xcrun simctl spawn).
 * It prints a line for each check, then PASS; or the check that failed, and exits 1. */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "qarm_lib.h"
#include "qnative_core.h"

#ifndef QN_HOST
#define QN_HOST "Android"
#endif
#define H2 "II -1.052373245772859; IZ 0.39793742484318045; ZI -0.39793742484318045; " \
           "ZZ -0.01128010425623538; XX 0.18093119978423156; II 0.7199689944489797"
#define CUT "0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2;  0 -3; 1 -2; 2 -3; 3 -2"

static int failed;

static void check(int ok, const char *what, const char *detail)
{
    printf("%s %s%s%s\n", ok ? "ok  " : "FAIL", what, detail && *detail ? ": " : "", detail ? detail : "");
    if (!ok) failed = 1;
}

/* an argument of one value: a text, or a number */
static qn_cell cells[32];
static qn_arg slots[32];
static int used;
static const qn_arg *text(const char *s)
{
    cells[used] = (qn_cell){QN_TEXT, 0, s};
    slots[used] = (qn_arg){&cells[used], 1, 1, 0};
    return &slots[used++];
}
static const qn_arg *number(double v)
{
    cells[used] = (qn_cell){QN_NUM, v, NULL};
    slots[used] = (qn_arg){&cells[used], 1, 1, 0};
    return &slots[used++];
}
/* a row of numbers */
static const qn_arg *row(const qn_cell *c, int n)
{
    slots[used] = (qn_arg){c, 1, n, 1};
    return &slots[used++];
}

static int call(int f, const qn_arg *a0, const qn_arg *a1, const qn_arg *a2, const qn_arg *a3, const qn_arg *a4,
                const qn_arg *a5, qn_result *r)
{
    const qn_arg *args[QN_MAX_ARGS] = {a0, a1, a2, a3, a4, a5};
    int ok = qn_call(f, args, r);
    used = 0;
    return ok;
}

int main(void)
{
    char line[400];
    qn_result r;
    uint32_t v = qarm_lib_version(), isa = qarm_lib_isa();

    qn_init(QN_HOST, NULL, NULL);
    snprintf(line, sizeof line, "libqarm %u.%u.%u, QISA %u.%u, %d-bit, backend %s", (unsigned)(v >> 16),
             (unsigned)(v >> 8 & 255), (unsigned)(v & 255), (unsigned)(isa >> 8), (unsigned)(isa & 255),
             (int)(8 * sizeof(void *)), qarm_lib_backend());
    check(v != 0 && isa != 0 && !strcmp(qarm_lib_backend(), "exact"), "the library", line);

    /* QNATIVE: the text names the host and the backend */
    int ok = call(QN_F_NATIVE, NULL, NULL, NULL, NULL, NULL, NULL, &r);
    check(ok && r.c[0].kind == QN_TEXT && strstr(r.c[0].text, "QNative for " QN_HOST) && strstr(r.c[0].text, "backend exact"),
          "QNATIVE", ok ? r.c[0].text : r.error);
    qn_free(&r);

    /* QRAND: 2 x 3 numbers in [0, 1) */
    ok = call(QN_F_RAND, number(2), number(3), NULL, NULL, NULL, NULL, &r) && r.rows == 2 && r.cols == 3;
    for (int i = 0; ok && i < 6; i++) ok = r.c[i].kind == QN_NUM && r.c[i].num >= 0 && r.c[i].num < 1;
    check(ok, "QRAND", "2 x 3 numbers from 0 to 1");
    qn_free(&r);

    /* QCOUNTS: a Bell pair gives 00 and 11 only */
    ok = call(QN_F_COUNTS, text("h 0; cx 0 1"), number(1000), NULL, NULL, NULL, NULL, &r) && r.rows == 2 && r.cols == 2 &&
         !strcmp(r.c[0].text, "00") && !strcmp(r.c[2].text, "11") && r.c[1].num + r.c[3].num == 1000;
    if (ok) snprintf(line, sizeof line, "a Bell pair: 00 %g, 11 %g", r.c[1].num, r.c[3].num);
    check(ok, "QCOUNTS", ok ? line : r.error);
    qn_free(&r);

    /* QCOUNTS on the simulator: GHZ on 18 qubits, 2^18 amplitudes (on every core, with OpenMP) */
    ok = call(QN_F_COUNTS, text("h 0; cx 0 1; cx 1 2; cx 2 3; cx 3 4; cx 4 5; cx 5 6; cx 6 7; cx 7 8; cx 8 9; cx 9 10; "
                                "cx 10 11; cx 11 12; cx 12 13; cx 13 14; cx 14 15; cx 15 16; cx 16 17"),
              number(400), text("simulator"), NULL, NULL, NULL, &r) && r.rows == 2 &&
         !strcmp(r.c[0].text, "000000000000000000") && !strcmp(r.c[2].text, "111111111111111111");
    if (ok) snprintf(line, sizeof line, "GHZ on 18 qubits: all 0 %g, all 1 %g", r.c[1].num, r.c[3].num);
    check(ok, "QCOUNTS on the simulator", ok ? line : r.error);
    qn_free(&r);

    /* QENERGY: H2 at its best angle */
    ok = call(QN_F_ENERGY, text(H2), text("ry 0 p0; x 1; cx 0 1"), number(-2.9184), NULL, NULL, NULL, &r) &&
         fabs(r.c[0].num - -1.137306) < 1e-6;
    if (ok) snprintf(line, sizeof line, "H2: %.6f Ha", r.c[0].num);
    check(ok, "QENERGY", ok ? line : r.error);
    qn_free(&r);

    /* QVQE: the lowest energy of a Hamiltonian of two qubits is -sqrt(2) */
    ok = call(QN_F_VQE, text("ZZ 1; XI 0.5; IX 0.5"), text("ry 0 p0; ry 1 p1; cx 0 1"), NULL, NULL, NULL, NULL, &r) &&
         r.rows == 1 && r.cols == 3 && fabs(r.c[0].num - -sqrt(2.0)) < 1e-6;
    if (ok) snprintf(line, sizeof line, "%.6f at (%.4f, %.4f)", r.c[0].num, r.c[1].num, r.c[2].num);
    check(ok, "QVQE", ok ? line : r.error);
    qn_free(&r);

    /* QEVOLVE: under X, <Z(t)> = cos 2t */
    const qn_cell times[3] = {{QN_NUM, 0, NULL}, {QN_NUM, 0.25, NULL}, {QN_NUM, 0.5, NULL}};
    ok = call(QN_F_EVOLVE, text("X 1"), text("Z"), row(times, 3), NULL, NULL, NULL, &r) && r.rows == 1 && r.cols == 3 &&
         fabs(r.c[0].num - 1) < 1e-3 && fabs(r.c[1].num - cos(0.5)) < 1e-3 && fabs(r.c[2].num - cos(1.0)) < 1e-3;
    if (ok) snprintf(line, sizeof line, "<Z> = %.4f, %.4f, %.4f", r.c[0].num, r.c[1].num, r.c[2].num);
    check(ok, "QEVOLVE", ok ? line : r.error);
    qn_free(&r);

    /* QAOA: the largest cut of a graph of 4 vertices and 5 edges has 4 edges */
    ok = call(QN_F_QAOA, text(CUT), NULL, NULL, NULL, NULL, NULL, &r) && r.rows == 1 && r.cols == 4 &&
         (!strcmp(r.c[0].text, "0101") || !strcmp(r.c[0].text, "1010")) && r.c[1].num == -4;
    if (ok) snprintf(line, sizeof line, "the cut %s, cost %g, in %.0f%% of the shots", r.c[0].text, r.c[1].num, 100 * r.c[2].num);
    check(ok, "QAOA", ok ? line : r.error);
    qn_free(&r);

    /* what cannot run says why */
    ok = !call(QN_F_COUNTS, text("hh 0"), NULL, NULL, NULL, NULL, NULL, &r) && strstr(r.error, "unknown gate \"hh\"");
    check(ok, "a wrong circuit is refused", r.error);
    qn_free(&r);
    ok = !call(QN_F_COUNTS, text("h 0"), number(10), text("ibm"), NULL, NULL, NULL, &r) && r.error[0];
    check(ok, "the ibm backend is refused", r.error);
    qn_free(&r);

    puts(failed ? "FAILED" : "PASS");
    return failed;
}
