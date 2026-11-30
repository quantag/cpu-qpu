/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * The main predicate (bench/qarm_oracles, WP1): bounded subset sum. x selects items (bit i: item i); feasible when
 * the selected weights sum to exactly T and at most K items are selected. Arithmetic, a loop and a branch.
 *
 * The instance comes from the includer: N, W[], T and K. run.py defines them as constants for qoracle's direct
 * build; app/bss_search.c defines them as globals that it reads from a file at run time. */
int feasible(int x)
{
    int sum = 0, count = 0;
    for (int i = 0; i < N; i++)
        if (x >> i & 1) {
            sum += W[i];
            count++;
        }
    return sum == T && count <= K;
}
