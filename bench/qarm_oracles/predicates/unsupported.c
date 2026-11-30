/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * Predicates outside what qoracle translates (bench/qarm_oracles, WP1): each must be refused with a reason, and a
 * program using them must fall back to its classical path. */
int seen[16];   /* not static: a static array that is only written is removed by the compiler, and the store with it */

/* writes memory at an index from x */
int marks(int x)
{
    seen[x & 15] = 1;
    return x == 3;
}

/* calls a function the compiler does not inline */
__attribute__((noinline)) int weight(int i) { return 3 * i + 1; }
int calls(int x) { return weight(x & 7) == 22; }

/* floating point */
int floats(int x) { return (double)x * 0.5 > 3.2 && x < 9; }
