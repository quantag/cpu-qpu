/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * The classical baselines (bench/qarm_oracles, WP2), on the same instance and contract (any feasible x, or none):
 *   enumerate   the original loop: feasible() on x = 0, 1, 2, ... until one passes (the same predicate source)
 *   dp          a problem-specific solver: dynamic programming over (sum, items taken) with one witness per state,
 *               O(n * sum(W) * K), then the witness for (T, c <= K) read off
 * Each runs `reps` times; the median time per run is printed, with the answer.
 *   solve reps n T K w0 ... w(n-1)          (built with -O2 by run.py) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static int N, W[16], T, K;
#include "../predicates/bounded_subset_sum.c"

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + 1e-9 * t.tv_nsec;
}

static int enumerate(void)
{
    for (int x = 0; x < 1 << N; x++)
        if (feasible(x)) return x;
    return -1;
}

/* wit[s][c]: a subset (bit mask) with sum s and c items, or -1 */
static int dp(void)
{
    int S = 0;
    for (int i = 0; i < N; i++) S += W[i];
    if (T < 0 || T > S) return -1;
    int stride = N + 1;
    int *wit = malloc(sizeof *wit * (size_t)(S + 1) * stride);
    for (int k = 0; k < (S + 1) * stride; k++) wit[k] = -1;
    wit[0] = 0;
    for (int i = 0; i < N; i++)
        for (int s = S; s >= W[i]; s--)
            for (int c = N; c >= 1; c--)
                if (wit[s * stride + c] < 0 && wit[(s - W[i]) * stride + c - 1] >= 0)
                    wit[s * stride + c] = wit[(s - W[i]) * stride + c - 1] | 1 << i;
    int x = -1;
    for (int c = 0; c <= K && c <= N && x < 0; c++) x = wit[T * stride + c];
    free(wit);
    return x;
}

static int cmp(const void *a, const void *b)
{
    double d = *(const double *)a - *(const double *)b;
    return d < 0 ? -1 : d > 0;
}

static double timed(int (*f)(void), int reps, int *answer)
{
    double *t = malloc(sizeof *t * (size_t)reps);
    volatile int sink = 0;
    for (int r = 0; r < reps; r++) {
        double t0 = now();
        int x = f();
        t[r] = now() - t0;
        sink += x;
        *answer = x;
    }
    (void)sink;
    qsort(t, (size_t)reps, sizeof *t, cmp);
    double m = t[reps / 2];
    free(t);
    return m;
}

int main(int argc, char **argv)
{
    if (argc < 5) return 2;
    int reps = atoi(argv[1]);
    N = atoi(argv[2]);
    T = atoi(argv[3]);
    K = atoi(argv[4]);
    if (N < 1 || N > 16 || argc != 5 + N || reps < 1) return 2;
    for (int i = 0; i < N; i++) W[i] = atoi(argv[5 + i]);
    int a, b;
    double te = timed(enumerate, reps, &a), td = timed(dp, reps, &b);
    printf("enumerate %d %.9f\ndp %d %.9f\n", a, te, b, td);
    return 0;
}
