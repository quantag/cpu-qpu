/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * The application (bench/qarm_oracles): bounded subset sum through QSEARCH. The instance is read at run time, so
 * the compiler cannot fold it; the runtime builds the oracle from feasible()'s machine code and the instance in
 * memory when the instruction is issued. The same executable runs on a plain CPU (qarm_search's classical path:
 * every x in turn, the first feasible one) and under a Q-ARM runtime (Grover: any feasible x).
 *
 *   aarch64-linux-gnu-gcc -O1 -iquote include bench/qarm_oracles/app/bss_search.c -o bss_search
 *   bss_search n T K w0 ... w(n-1)
 * Prints the path, the answer, and an independent check of the answer (not by feasible()). */
#include <stdio.h>
#include <stdlib.h>
#include "qarm.h"

static int N, W[16], T, K;
#include "../predicates/bounded_subset_sum.c"

/* the check, written separately from feasible() */
static int check(int x)
{
    int s = 0, c = 0;
    for (int i = 0; i < N; i++) {
        s += (x >> i & 1) * W[i];
        c += x >> i & 1;
    }
    return x >= 0 && x < 1 << N && s == T && c <= K;
}

int main(int argc, char **argv)
{
    if (argc < 4 || (N = atoi(argv[1])) < 1 || N > 16 || argc != 4 + N) {
        fprintf(stderr, "usage: bss_search n T K w0 ... w(n-1), n <= 16\n");
        return 2;
    }
    T = atoi(argv[2]);
    K = atoi(argv[3]);
    for (int i = 0; i < N; i++) W[i] = atoi(argv[4 + i]);
    int x = -1, how, r = qarm_search_how(feasible, N, &x, &how);
    static const char *path[] = {"classical", "QSEARCH", "QSEARCH (budget)", "classical (QSEARCH's answer failed)"};
    printf("path %s\n", path[how]);          /* the path that answered, not merely the runtime's presence */
    if (r) printf("found %d check %s\n", x, check(x) ? "ok" : "FAILED");
    else printf("none\n");
    return 0;
}
