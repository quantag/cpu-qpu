/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * Table oracles, ORACLE and PHASE gates (ISA 1.5, docs/qarm_isa.md 5.10), through qarm.h: in the plain build on the
 * library's state vector, in the native build (-DQARM_RUNTIME) on libqarm's. Prints "ok <name>" or "FAIL <name>: ..."
 * per check; the exit status is the number of failures. tests/test_qarm_table.py builds and runs it. */
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "qarm.h"
#include "qarm_sv.h"                               /* the superposition check reads the state vector */

static const double PI = 3.14159265358979323846;

#ifdef QARM_RUNTIME
#define BIG 1                                    /* libqarm: up to 24 qubits */
#else
#define BIG 0                                    /* the plain build: up to QARM_VQE_MAX_QUBITS */
#endif

static int failures;
static void check(int ok, const char *name, const char *fmt, ...)
{
    if (ok) { printf("ok %s\n", name); return; }
    va_list ap;
    va_start(ap, fmt);
    printf("FAIL %s: ", name);
    vprintf(fmt, ap);
    printf("\n");
    va_end(ap);
    failures++;
}

static uint64_t seed = 0x9e3779b97f4a7c15ULL;
static uint64_t rnd(void) { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; return seed; }

static qarm_gate gates[4096];
static int ng;
static void G(int kind, int a, int b, int c, double ang) { gates[ng++] = (qarm_gate){(uint8_t)kind, (uint8_t)a, (uint8_t)b, (uint8_t)c, 0, ang}; }
static void T(int kind, int x, int y, const qarm_table *t) { gates[ng++] = qarm_table_gate(kind, (unsigned)x, (unsigned)y, t); }

/* controlled phase diag(1, 1, 1, e^{i th}) on qubits a, b, up to a global phase */
static void cphase(int a, int b, double th)
{
    G(QARM_G_RZ, a, 0, 0, th / 2);
    G(QARM_G_RZ, b, 0, 0, th / 2);
    G(QARM_G_CX, a, b, 0, 0);
    G(QARM_G_RZ, b, 0, 0, -th / 2);
    G(QARM_G_CX, a, b, 0, 0);
}

/* the inverse quantum Fourier transform on qubits 0 .. t-1 (qubit k the bit of weight 2^k):
 * sum_x e^{2 pi i x y / 2^t} |x>  ->  2^{t/2} |y> */
static void iqft(int t)
{
    for (int k = 0; k < t / 2; k++) G(QARM_G_SWAP, k, t - 1 - k, 0, 0);
    for (int j = 0; j < t; j++) {
        for (int m = 0; m < j; m++) cphase(m, j, -PI / (double)(1 << (j - m)));
        G(QARM_G_H, j, 0, 0, 0);
    }
}

static int run(int qubits, int shots, uint64_t *s)
{
    qarm_circuit c = {(uint32_t)qubits, (uint32_t)ng, gates};
    return qarm_run(&c, shots, s);
}

/* 1. every basis input of random tables on random registers: the one outcome y XOR f(x) */
static void basis_tables(void)
{
    static uint64_t f[1 << 6], s[4];
    int bad = 0, cases = 0;
    for (int trial = 0; trial < 40 && !bad; trial++) {
        int n = BIG ? 10 : 9, in = 1 + (int)(rnd() % 5), out = 1 + (int)(rnd() % (unsigned)(n - in));
        int x0 = (int)(rnd() % (unsigned)(n - in - out + 1)), y0;
        /* place the registers in either order, not overlapping */
        if (rnd() & 1) { y0 = x0 + in + (int)(rnd() % (unsigned)(n - in - out - x0 + 1)); }
        else { y0 = x0; x0 = y0 + out + (int)(rnd() % (unsigned)(n - in - out - y0 + 1)); }
        for (int x = 0; x < 1 << in; x++) f[x] = rnd() & ((1ULL << out) - 1);
        qarm_table t = {(uint32_t)in, (uint32_t)out, f};
        for (int x = 0; x < 1 << in && !bad; x++) {
            uint64_t y = rnd() & ((1ULL << out) - 1), start = (uint64_t)x << x0 | y << y0;
            ng = 0;
            for (int q = 0; q < n; q++) if (start >> q & 1) G(QARM_G_X, q, 0, 0, 0);
            T(QARM_G_ORACLE, x0, y0, &t);
            uint64_t want = (uint64_t)x << x0 | (y ^ f[x]) << y0;
            if (run(n, 4, s) < 0 || s[0] != want || s[3] != want) {
                printf("  trial %d: in %d out %d x0 %d y0 %d x %d: got %llx, want %llx\n", trial, in, out, x0, y0, x,
                       (unsigned long long)s[0], (unsigned long long)want);
                bad = 1;
            }
            cases++;
        }
    }
    check(!bad, "ORACLE on basis states", "see above");
    if (!bad) printf("  %d inputs of 40 random tables\n", cases);
}

/* 2. a superposition: the state vector equals the reference permutation, phases included (header simulator) */
static void superposition(void)
{
    enum { N = 8, IN = 4, OUT = 3, X0 = 1, Y0 = 5 };
    static uint64_t f[1 << IN], pf[1 << IN];
    for (int x = 0; x < 1 << IN; x++) { f[x] = rnd() & 7; pf[x] = rnd() & 1; }
    qarm_table t = {IN, OUT, f}, p = {IN, 1, pf};
    ng = 0;
    for (int q = 0; q < N; q++) { G(QARM_G_RY, q, 0, 0, 0.3 + 0.37 * q); G(QARM_G_RZ, q, 0, 0, 0.11 * q - 0.2); }
    G(QARM_G_CX, 0, 7, 0, 0);
    int prep = ng;
    qarm_circuit c0 = {N, (uint32_t)prep, gates};
    double re[1 << N], im[1 << N], r0[1 << N], i0[1 << N], r1[1 << N], i1[1 << N], tr[1 << N], ti[1 << N];
    qarm_sv s = {N, re, im, tr, ti, NULL, NULL};
    qarm_sv_circuit(&s, &c0);
    memcpy(r0, re, sizeof re); memcpy(i0, im, sizeof im);
    T(QARM_G_ORACLE, X0, Y0, &t);
    T(QARM_G_PHASE, X0, 0, &p);
    qarm_circuit c1 = {N, (uint32_t)ng, gates};
    for (int i = 0; i < ng; i++) if (!qarm_sv_gate_ok(&gates[i], N)) { check(0, "superposition", "gate %d refused", i); return; }
    qarm_sv_circuit(&s, &c1);
    memcpy(r1, re, sizeof re); memcpy(i1, im, sizeof im);
    double err = 0;
    for (long b = 0; b < 1 << N; b++) {
        uint64_t x = (uint64_t)b >> X0 & 15, c = (uint64_t)b ^ f[x] << Y0;   /* amplitude of b moves to c */
        double sg = pf[x] ? -1 : 1;                                          /* the phase is on x, which stays */
        err = fmax(err, fabs(r1[c] - sg * r0[b]) + fabs(i1[c] - sg * i0[b]));
    }
    check(err < 1e-12, "ORACLE and PHASE on a superposition", "largest difference %g", err);
}

/* 3. Grover's search in 5 qubits, the oracle and the diffusion both PHASE tables: the marked item, p > 0.99 */
static void grover(void)
{
    enum { N = 5, MARK = 19, SHOTS = 2000 };
    static uint64_t mark[1 << N], notzero[1 << N], s[SHOTS];
    for (int x = 0; x < 1 << N; x++) { mark[x] = x == MARK; notzero[x] = x != 0; }
    qarm_table o = {N, 1, mark}, d = {N, 1, notzero};    /* d: -(2|0><0| - 1), the reflection up to a global phase */
    ng = 0;
    for (int q = 0; q < N; q++) G(QARM_G_H, q, 0, 0, 0);
    for (int it = 0; it < 4; it++) {                      /* floor(pi/4 sqrt(32)) = 4 */
        T(QARM_G_PHASE, 0, 0, &o);
        for (int q = 0; q < N; q++) G(QARM_G_H, q, 0, 0, 0);
        T(QARM_G_PHASE, 0, 0, &d);
        for (int q = 0; q < N; q++) G(QARM_G_H, q, 0, 0, 0);
    }
    int hits = 0;
    if (run(N, SHOTS, s) >= 0)
        for (int i = 0; i < SHOTS; i++) hits += s[i] == MARK;
    check(hits > 0.99 * SHOTS, "Grover with PHASE tables", "%d of %d shots found %d", hits, SHOTS, MARK);
}

static uint64_t gcd(uint64_t a, uint64_t b) { while (b) { uint64_t t = a % b; a = b; b = t; } return a; }

/* 4. Shor's period finding: t counting qubits, ORACLE f(x) = a^x mod n on w work qubits, the inverse QFT. Every
 * outcome y is a multiple of 2^t / r (r divides 2^t here, so the peaks are exact), and the factors follow. */
static void shor(uint64_t n, uint64_t a, int t, int w, const char *name)
{
    static uint64_t f[1 << 8], s[400];
    uint64_t r = 1, v = a % n;
    while (v != 1) { v = v * a % n; r++; }
    for (uint64_t x = 0, p = 1; x < (1u << t); x++, p = p * a % n) f[x] = p;
    qarm_table tab = {(uint32_t)t, (uint32_t)w, f};
    ng = 0;
    for (int q = 0; q < t; q++) G(QARM_G_H, q, 0, 0, 0);
    T(QARM_G_ORACLE, 0, t, &tab);
    iqft(t);
    if (run(t + w, 400, s) < 0) { check(0, name, "refused"); return; }
    uint64_t M = 1ULL << t, step = M / r, found = 0;
    int off = 0;
    for (int i = 0; i < 400; i++) {
        uint64_t y = s[i] & (M - 1);
        if (y % step) off++;
        uint64_t rr = M / gcd(y ? y : M, M);              /* y / 2^t = j / r in lowest terms: r or a divisor */
        if (rr > found) found = rr;
    }
    uint64_t h = 1;
    for (uint64_t i = 0; i < found / 2; i++) h = h * a % n;
    uint64_t p = gcd(h + n - 1, n), q = gcd(h + 1, n);
    check(!off && found == r && p * q == n && p > 1 && q > 1, name, "r = %llu, found %llu, %d outcomes off the peaks, "
          "factors %llu %llu", (unsigned long long)r, (unsigned long long)found, off, (unsigned long long)p,
          (unsigned long long)q);
    if (!off && found == r) printf("  %llu = %llu x %llu (a = %llu, period %llu, %d qubits)\n", (unsigned long long)n,
                                   (unsigned long long)p, (unsigned long long)q, (unsigned long long)a,
                                   (unsigned long long)r, t + w);
}

/* 5. what 5.10 refuses */
static void refusals(void)
{
    static uint64_t f4[16], wide[16], two[2] = {0, 2};
    for (int i = 0; i < 16; i++) { f4[i] = (uint64_t)i & 3; wide[i] = 4; }
    qarm_table ok = {4, 2, f4}, big = {4, 2, wide}, ph2 = {1, 2, two}, none = {4, 2, NULL}, zero = {0, 1, f4},
               huge = {25, 1, f4}, phase = {1, 1, two};
    struct { const char *name; qarm_gate g; int qubits; } cases[] = {
        {"registers overlap", qarm_table_gate(QARM_G_ORACLE, 0, 3, &ok), 8},
        {"input past the qubits", qarm_table_gate(QARM_G_ORACLE, 5, 0, &ok), 8},
        {"output past the qubits", qarm_table_gate(QARM_G_ORACLE, 0, 7, &ok), 8},
        {"a value wider than out_bits", qarm_table_gate(QARM_G_ORACLE, 0, 4, &big), 8},
        {"PHASE with out_bits 2", qarm_table_gate(QARM_G_PHASE, 0, 0, &ph2), 8},
        {"PHASE with a value 2", qarm_table_gate(QARM_G_PHASE, 0, 0, &phase), 8},
        {"no values", qarm_table_gate(QARM_G_ORACLE, 0, 4, &none), 8},
        {"in_bits 0", qarm_table_gate(QARM_G_ORACLE, 0, 4, &zero), 8},
        {"in_bits 25", qarm_table_gate(QARM_G_ORACLE, 0, 30, &huge), 32},
        {"no table", qarm_table_gate(QARM_G_ORACLE, 0, 4, NULL), 8},
    };
    qarm_gate q2 = qarm_table_gate(QARM_G_ORACLE, 0, 4, &ok);
    q2.q2 = 7;
    int bad = 0;
    uint64_t s[2];
    for (size_t i = 0; i < sizeof cases / sizeof *cases + 1; i++) {
        qarm_gate g = i < sizeof cases / sizeof *cases ? cases[i].g : q2;
        int n = i < sizeof cases / sizeof *cases ? cases[i].qubits : 8;
        qarm_circuit c = {(uint32_t)n, 1, &g};
        if (qarm_run(&c, 2, s) >= 0) { printf("  accepted: %s\n", i < sizeof cases / sizeof *cases ? cases[i].name : "q2 = 7"); bad++; }
    }
    qarm_gate good = qarm_table_gate(QARM_G_ORACLE, 0, 4, &ok);
    qarm_circuit c = {8, 1, &good};
    check(!bad && qarm_run(&c, 2, s) >= 0, "refusals (5.10)", "%d accepted", bad);
}

/* 6. QDCIRC: a table gate under a condition, after a measurement */
static void dynamic(void)
{
    static uint64_t inc[4] = {1, 2, 3, 0}, out[200];
    qarm_table t = {2, 2, inc};
    qarm_gate g[] = {
        {QARM_G_H, 0, 0, 0, 0, 0},
        {QARM_G_MEASURE, 0, 0, 0, 0, 0},                 /* clbit 0: a coin */
        qarm_table_gate(QARM_G_ORACLE, 1, 3, &t),         /* qubits 3-4 ^= f(qubits 1-2) = f(0) = 1, only if heads */
        {QARM_G_MEASURE, 3, 1, 0, 0, 0},
        {QARM_G_MEASURE, 4, 2, 0, 0, 0},
    };
    g[2].reserved = QARM_IF_BIT(0, 1);
    qarm_dcircuit c = {5, 5, 3, 0, g};
    int bad = 0, heads = 0;
    if (qarm_drun(&c, 200, out) < 0) bad = 1;
    for (int i = 0; i < 200 && !bad; i++) {
        int coin = out[i] & 1, y = (int)(out[i] >> 1);
        heads += coin;
        if (y != (coin ? 1 : 0)) bad = 1;
    }
    check(!bad && heads > 50 && heads < 150, "QDCIRC with a conditional ORACLE", "refused or wrong (heads %d)", heads);
}

int main(void)
{
    qarm_capabilities caps;
    int have = qarm_caps(&caps) >= 0 && (caps.features & QARM_F_TABLE);
    printf("%s build; QCAPS: %s table oracles\n", BIG ? "native (libqarm)" : "plain", have ? "has" : "no");
    basis_tables();
    superposition();
    grover();
    shor(15, 7, 8, 4, "Shor 15 (8 + 4 qubits)");
    if (BIG) {
        shor(4369, 3, 8, 13, "Shor 4369, a = 3 (8 + 13 qubits)");
        shor(4369, 15, 8, 13, "Shor 4369, a = 15 (8 + 13 qubits)");
        shor(771, 5, 8, 10, "Shor 771 (8 + 10 qubits)");
    }
    refusals();
    dynamic();
    printf("%d failed\n", failures);
    return failures;
}
