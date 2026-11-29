// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Quantag IT Solutions GmbH
//
// Ordinary C over plain arrays, with no quantum calls and no helper functions: the loops read the arrays
// themselves. The QArmAuto compiler pass (compiler/, docs/qarm_auto.md) makes the function of x from each loop's
// body and gives the loops to the coprocessor: the search to QSEARCH, the minimum to QMIN, and, as estimates,
// the count to QCOUNT and the average to QAMPEST. On a CPU without the coprocessor every loop runs as written.
//
//   qarm-cc --auto examples/qarm/tables.c -o tables
//   ./tables                    a plain CPU: exact, bounds 0
//   qarm-run ./tables           Q-ARM: [qarm: QSEARCH ...], QMIN, QCOUNT, QAMPEST on stderr
#include <stdio.h>
#include "qarm_auto.h"

#define N 256
static unsigned char perm[N];                    // a permutation of 0 .. 255: every value once
static unsigned char noise[N];                   // readings, 0 .. 255

QARM_AUTO static int where(const unsigned char *a, int key)
{
    for (int x = 0; x < N; x++)
        if (a[x] == key) return x;               // a search: QSEARCH
    return -1;
}

QARM_AUTO static int closest(int target, int *at)
{
    int best = 1 << 30, arg = -1;
    for (int x = 0; x < N; x++) {
        int d = perm[x] ^ target;                // a minimum: QMIN
        if (d < best) { best = d; arg = x; }
    }
    *at = arg;
    return best;
}

QARM_ESTIMATE static long loud(int level)
{
    long n = 0;
    for (int x = 0; x < N; x++)
        if (noise[x] > level) n++;               // a count: QCOUNT
    return n;
}

QARM_ESTIMATE static double average(void)
{
    double s = 0;
    for (int x = 0; x < N; x++) s += noise[x];   // a sum: QAMPEST
    return s / N;
}

int main(void)
{
    unsigned v = 12345;
    for (int i = 0; i < N; i++) {
        perm[i] = (unsigned char)(i * 167 + 89);
        v = v * 1103515245u + 12345u;
        noise[i] = (unsigned char)(v >> 23);
    }
    printf("key 0x5a is at index %d\n", where(perm, 0x5a));
    int at, d = closest(0xc3, &at);
    printf("closest to 0xc3: index %d, distance %d\n", at, d);
    long n = loud(200);
    printf("readings above 200: %ld (bound %.2f)\n", n, qarm_auto_error());
    double mean = average();
    printf("the average reading: %.3f (bound %.3f)\n", mean, qarm_auto_error() / N);
    for (int i = 0; i < N; i++) noise[i] = (unsigned char)(255 - noise[i]);    // new readings: the same loop again
    n = loud(200);
    printf("inverted, readings above 200: %ld (bound %.2f)\n", n, qarm_auto_error());
    return 0;
}
