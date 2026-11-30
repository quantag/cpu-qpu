/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * Predicates for WP3's semantic checks (bench/qarm_oracles/semantics.py). x is the search's 8-bit argument,
 * 0 .. 255. Each exercises one part of C's and AArch64's integer semantics; none has undefined behaviour (signed
 * values come from a cast, wrap-around is on unsigned). semantics.py gives each an independent Python reference
 * written from the C standard, not from the compiler's output. */

/* the low byte as a signed char (two's complement: an implementation-defined conversion, as GCC and clang do it) */
int signed_cmp(int x)
{
    int s = (signed char)x;
    return s < -5 && s > -100;
}

/* unsigned arithmetic wraps modulo 2^32: defined */
int wrap(int x)
{
    unsigned u = (unsigned)x * 40503u + 0xfffff000u;
    return (u >> 12 & 0xff) == 0x2a || (u >> 24) == 0x01;
}

/* division and remainder truncate toward zero, also for negative operands (C99 6.5.5) */
int signed_div(int x)
{
    int s = (signed char)x;
    return s / 3 == -4 || s % 5 == -2;
}

/* right shift of a negative value: implementation-defined; GCC and clang shift arithmetically */
int arith_shift(int x)
{
    int s = (signed char)x;
    return (s >> 2) == -3 || (s >> 5) == 2;
}

/* branches that depend on x, and a switch */
int branches(int x)
{
    int r;
    switch (x & 3) {
    case 0: r = x > 100; break;
    case 1: r = (x >> 2) % 3 == 1; break;
    case 2: r = x < 40 || x > 240; break;
    default: r = (x ^ 0x5a) < 0x20;
    }
    return r;
}

/* a constant table read at an index from x */
static const unsigned char table[16] = {7, 3, 12, 9, 0, 15, 5, 10, 1, 14, 6, 2, 13, 8, 4, 11};
int lookup(int x) { return (table[x & 15] ^ (x >> 4)) == 5; }

/* a local array on the stack, read at an index from x */
int stack_array(int x)
{
    int a[4];
    for (int i = 0; i < 4; i++) a[i] = (x >> (2 * i)) & 3;
    return a[x >> 6] == 1 && a[0] != a[1];
}

/* multiplication, with a product wider than the operands */
int multiply(int x)
{
    int a = x & 15, b = x >> 4;
    return a * b == 36 || a * b * 3 == 105;
}
