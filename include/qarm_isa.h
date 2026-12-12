/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * The Q-ARM instruction set, version 1.5 (docs/qarm_isa.md): its constants and data layouts, and nothing else.
 * A runtime, a library or a tool includes this header to speak the ISA; include/qarm.h (the library) includes it.
 * Every value here is normative: the section of the specification is named beside it. C99; LP64, little-endian. */
#ifndef QARM_ISA_H
#define QARM_ISA_H
#include <stdint.h>
#include <string.h>

/* ---------------------------------------------------------------- 10. Versions */
#define QARM_ISA_VERSION_MAJOR 1
#define QARM_ISA_VERSION_MINOR 5
#define QARM_ISA_PACKET_FORMAT 2                 /* the V of word 2 */
#define QARM_ISA_CAPS_VERSION 1                  /* qarm_capabilities.version */

/* ---------------------------------------------------------------- 2. The packet: eight 32-bit words */
#define QARM_ISA_A64_BRANCH 0x14000008u          /* word 0 on AArch64: B .+32 */
#define QARM_ISA_X64_JUMP 0x00001eebu            /* word 0 on x86-64: bytes eb 1e 00 00, JMP .+32 (2.1) */
#define QARM_ISA_MAGIC 0x4d524151u               /* word 1: "QARM" */
#define QARM_ISA_WORD2(op) ((uint32_t)QARM_ISA_PACKET_FORMAT << 24 | (uint32_t)(op) << 16)   /* words 3-7: 0 */

/* ---------------------------------------------------------------- 6. Opcodes */
enum {
    QARM_OPC_QAVAIL = 0x10,                      /* 6.1 */
    QARM_OPC_QSEARCH = 0x11,                     /* 6.2 */
    QARM_OPC_QSUBMIT = 0x12, QARM_OPC_QPOLL = 0x13, QARM_OPC_QWAIT = 0x14,   /* 6.5 */
    QARM_OPC_QMIN = 0x15, QARM_OPC_QCOUNT = 0x16, QARM_OPC_QAMPEST = 0x17, QARM_OPC_QPERIOD = 0x18,
    QARM_OPC_QSIMON = 0x19, QARM_OPC_QBV = 0x1A, QARM_OPC_QCOLLISION = 0x1B,  /* 6.2 */
    QARM_OPC_QRAND = 0x1C,                       /* 6.4 */
    QARM_OPC_QVLOAD = 0x20, QARM_OPC_QEXPECT = 0x21, QARM_OPC_QEXPECTN = 0x22, QARM_OPC_QGRAD = 0x23,
    QARM_OPC_QSESSION = 0x24, QARM_OPC_QVSAMPLE = 0x25, QARM_OPC_QVFREE = 0x26,   /* 6.3 */
    QARM_OPC_QEVOLVE = 0x27,                     /* 6.6 (1.1) */
    QARM_OPC_QLINDBLAD = 0x28,                   /* 6.7 (1.2) */
    QARM_OPC_QDCIRC = 0x29,                      /* 6.8 (1.3) */
    QARM_OPC_QCIRC = 0x30, QARM_OPC_QCAPS = 0x31 /* 6.4, 6.1 */
};

/* ---------------------------------------------------------------- 3. W0: the status */
enum { QARM_ST_NOT_EXECUTED = 0, QARM_ST_DONE = 1, QARM_ST_NEGATIVE = 2, QARM_ST_SIMULATED = 3 };

/* ---------------------------------------------------------------- 4. Feature bits (QAVAIL's W1) */
enum { QARM_F_SEARCH = 1, QARM_F_VQE = 2, QARM_F_MIN = 4, QARM_F_COUNT = 8, QARM_F_PERIOD = 16, QARM_F_SIMON = 32,
       QARM_F_BV = 64, QARM_F_AMPEST = 128, QARM_F_CIRC = 256, QARM_F_RAND = 512, QARM_F_CAPS = 1024,
       QARM_F_VSAMPLE = 2048, QARM_F_ASYNC = 4096, QARM_F_COLLISION = 8192, QARM_F_EVOLVE = 16384 /* 1.1 */,
       QARM_F_LINDBLAD = 32768 /* 1.2 */, QARM_F_DCIRC = 65536 /* 1.3 */,
       QARM_F_PARITY = 131072 /* 1.4: QDCIRC's PARITY */, QARM_F_TABLE = 262144 /* 1.5: ORACLE and PHASE gates */ };
#define QARM_F_ALL_1_0 0x3fffu                   /* every bit of 1.0 */
#define QARM_F_ALL_1_1 0x7fffu                   /* every bit of 1.1 */
#define QARM_F_ALL_1_2 0xffffu                   /* every bit of 1.2 */
#define QARM_F_ALL_1_3 0x1ffffu                  /* every bit of 1.3 */
#define QARM_F_ALL_1_4 0x3ffffu                  /* every bit of 1.4 */
#define QARM_F_ALL_1_5 0x7ffffu                  /* every bit of 1.5; bits 19-31 are reserved */

/* 8. Profiles */
#define QARM_PROFILE_CORE QARM_F_CAPS
#define QARM_PROFILE_ORACLE (QARM_F_SEARCH | QARM_F_MIN | QARM_F_COUNT | QARM_F_AMPEST | QARM_F_PERIOD | \
                             QARM_F_SIMON | QARM_F_BV | QARM_F_COLLISION)
#define QARM_PROFILE_VARIATIONAL (QARM_F_VQE | QARM_F_VSAMPLE)
#define QARM_PROFILE_CIRCUIT (QARM_F_CIRC | QARM_F_RAND)
#define QARM_PROFILE_ASYNC QARM_F_ASYNC
#define QARM_PROFILE_DYNAMICS QARM_F_EVOLVE        /* 1.1 */
#define QARM_PROFILE_OPEN QARM_F_LINDBLAD          /* 1.2: open-system dynamics */
#define QARM_PROFILE_DYNAMIC QARM_F_DCIRC          /* 1.3: dynamic circuits */
#define QARM_PROFILE_PARITY QARM_F_PARITY          /* 1.4: classical parity inside a shot */
#define QARM_PROFILE_TABLE QARM_F_TABLE            /* 1.5: oracles given by a table of values */

/* ---------------------------------------------------------------- 5.2 Pauli operators and Hamiltonians */
/* P(x, z) = i^popcount(x & z) X^x Z^z: on qubit q, I X Z Y for (x_q, z_q) = 00 10 01 11; H = constant + sum c P */
typedef struct { uint64_t x, z; double c; } qarm_pauli;                                            /* 24 bytes */
typedef struct { uint32_t qubits, terms; double constant; const qarm_pauli *t; } qarm_hamiltonian;  /* 24 */

/* ---------------------------------------------------------------- 5.3 Ansatz tables */
/* |init>, then the operations in order; RY, RZ: exp(-i a G/2), a Pauli rotation: exp(-i a P), a = scale theta[param] */
enum { QARM_X = 1, QARM_H, QARM_CX, QARM_CZ, QARM_RY, QARM_RZ, QARM_PAULI_ROT };
typedef struct { uint8_t kind, q0, q1, param; uint32_t reserved; double scale; uint64_t x, z; } qarm_op;   /* 32 */
typedef struct { uint32_t qubits, params, ops, reserved; uint64_t init; const qarm_op *op; } qarm_ansatz; /* 32 */

/* ---------------------------------------------------------------- 5.4 Circuit tables */
/* from |0..0>, every qubit measured at the end; CX, CZ: q0 control; CCX: q0, q1 controls, q2 target */
enum { QARM_G_X = 1, QARM_G_Y, QARM_G_Z, QARM_G_H, QARM_G_S, QARM_G_SDG, QARM_G_T, QARM_G_TDG, QARM_G_SX, QARM_G_RX,
       QARM_G_RY, QARM_G_RZ, QARM_G_CX, QARM_G_CZ, QARM_G_SWAP, QARM_G_CCX, QARM_G_LAST = QARM_G_CCX };
typedef struct { uint8_t kind, q0, q1, q2; uint32_t reserved; double angle; } qarm_gate;            /* 16 */
typedef struct { uint32_t qubits, gates; const qarm_gate *g; } qarm_circuit;                         /* 16 */

/* ---------------------------------------------------------------- 5.9 Dynamic circuits (1.3) */
/* from |0..0> and clbits 0, the gates in order; nothing is measured but by MEASURE; the outcome of a shot is the
 * classical register (bit k = clbit k). MEASURE: qubit q0 in the Z basis into clbit q1 (the qubit keeps the state
 * it collapsed to); RESET: qubit q0 to |0>. qarm_gate.reserved is the condition: 0, always; QARM_IF(lo, n, v):
 * when clbits lo .. lo + n - 1, read as an n-bit number (clbit lo the lowest bit), equal v. 1 <= n <= 8.
 * PARITY (1.4, QARM_F_PARITY): clbit q0 = the XOR of the clbits in m << q1, m = angle (an integer, 1 <= m < 2^53),
 * all read before q0 is written; q2 = 0. QARM_PARITY(dst, shift, m, cond) is the gate. */
enum { QARM_G_MEASURE = 17, QARM_G_RESET = 18, QARM_G_PARITY = 19 /* 1.4 */, QARM_G_DLAST = QARM_G_PARITY };
#define QARM_PARITY(dst, shift, m, cond) {QARM_G_PARITY, (uint8_t)(dst), (uint8_t)(shift), 0, (cond), (double)(m)}
#define QARM_PARITY_MAX_MASK 9007199254740991.0  /* 2^53 - 1: every m an exact double */
#define QARM_IF(lo, n, v) (0x80000000u | ((uint32_t)(n) - 1u) << 24 | ((uint32_t)(v) & 0xffu) << 8 | (uint32_t)(lo))
#define QARM_IF_BIT(b, v) QARM_IF(b, 1, v)
#define QARM_COND_LO(c) ((c) & 0x3fu)
#define QARM_COND_N(c) ((((c) >> 24) & 7u) + 1u)
#define QARM_COND_V(c) (((c) >> 8) & 0xffu)
#define QARM_COND_VALID(c) ((c) == 0 || (((c) & 0x78ff00c0u) == 0 && ((c) >> 31)))   /* the bits it may set */
typedef struct { uint32_t qubits, gates, clbits, flags; const qarm_gate *g; } qarm_dcircuit;   /* 24; flags 0 */

/* ---------------------------------------------------------------- 5.10 Table oracles (1.5) */
/* A classical function f: {0 .. 2^in_bits - 1} -> {0 .. 2^out_bits - 1}, given by its values f[0 .. 2^in_bits - 1].
 * In a QCIRC or QDCIRC table (QARM_F_TABLE), the 8 bytes of a gate's angle hold the address of a qarm_table:
 *   ORACLE: |x>|y> -> |x>|y XOR f(x)>, x on qubits q0 .. q0 + in_bits - 1 (q0 its lowest bit), y on qubits
 *           q1 .. q1 + out_bits - 1; the two registers do not overlap; q2 = 0.
 *   PHASE:  |x> -> (-1)^f(x) |x>, x as for ORACLE; out_bits = 1; q1 = q2 = 0.
 * 1 <= in_bits <= 24, 1 <= out_bits <= 64, every value below 2^out_bits. reserved: 0 in QCIRC, a condition in QDCIRC. */
enum { QARM_G_ORACLE = 20, QARM_G_PHASE = 21 };
typedef struct { uint32_t in_bits, out_bits; const uint64_t *f; } qarm_table;                       /* 16 */
#define QARM_TABLE_MAX_IN 24
static inline qarm_gate qarm_table_gate(int kind, unsigned x, unsigned y, const qarm_table *t)
{
    qarm_gate g = {(uint8_t)kind, (uint8_t)x, (uint8_t)(kind == QARM_G_ORACLE ? y : 0), 0, 0, 0};
    memcpy(&g.angle, &t, sizeof t);              /* the address's bytes; the rest of angle stays 0 */
    return g;
}
static inline const qarm_table *qarm_gate_table(const qarm_gate *g)
{
    const qarm_table *t;
    memcpy(&t, &g->angle, sizeof t);
    return t;
}

/* ---------------------------------------------------------------- 5.7 Time evolution (1.1) */
/* <init| exp(iHt) O exp(-iHt) |init> for k times t; the method: the runtime's choice, exact, a product formula of
 * order 1, 2, 4 or 6 (Lie-Trotter, Strang, Suzuki), or qDRIFT */
enum { QARM_EV_AUTO = 0, QARM_EV_EXACT, QARM_EV_PRODUCT, QARM_EV_QDRIFT };
typedef struct {
    const qarm_hamiltonian *h;                   /* H, the generator */
    const qarm_hamiltonian *o;                   /* O, the observable; o->qubits == h->qubits */
    const double *t;                             /* the k times */
    uint32_t k, method;                          /* 1 <= k <= 4096; QARM_EV_* */
    uint32_t order, shots;                       /* PRODUCT: 1, 2, 4, 6 or 0 (the runtime's); otherwise 0. shots: per
                                                    time on a measured backend, sequences for qDRIFT; 0: default */
    uint64_t init;                               /* the initial basis state */
    double eps;                                  /* the accuracy asked for (D0 <= eps); 0: 1e-3 */
    uint32_t steps, reserved;                    /* 0: the fewest that meet eps; otherwise exactly these (eps unused) */
} qarm_evolution;                                                                                    /* 64 */

/* ---------------------------------------------------------------- 5.8 Open-system evolution (1.2) */
/* Tr(O rho(t)) for k times t >= 0, rho(0) = |init><init|, under the Lindblad equation with Pauli jump operators:
 *   d rho / dt = -i [H, rho] + sum_k gamma_k (P_k rho P_k - rho)
 * e as for QEVOLVE (method AUTO, EXACT or PRODUCT of order 1 or 2; shots: trajectories when the runtime samples) */
typedef struct {
    qarm_evolution e;
    const qarm_hamiltonian *jumps;               /* the P_k with c = gamma_k >= 0; same qubits; constant 0 */
} qarm_lindblad;                                                                                     /* 72 */

/* ---------------------------------------------------------------- 5.6 Capabilities */
enum { QARM_CAPS_HARDWARE = 1, QARM_CAPS_MEASURED = 2, QARM_CAPS_ASYNC = 4 };
typedef struct { uint32_t version, features, qubits, flags; char backend[48]; } qarm_capabilities;   /* 64 */

/* ---------------------------------------------------------------- 6.5 Asynchronous execution */
typedef struct { uint32_t opcode, state; uint64_t x[6]; double d[2]; uint64_t ticket; } qarm_request;  /* 80 */

/* the layouts' sizes on 64-bit targets (the ISA's): a compile-time check in C99 */
#if UINTPTR_MAX == 0xFFFFFFFFFFFFFFFFu
#define QARM_ISA_SIZE(t, n) typedef char qarm_isa_size_##t[(sizeof(t) == (n)) ? 1 : -1]
QARM_ISA_SIZE(qarm_pauli, 24);
QARM_ISA_SIZE(qarm_hamiltonian, 24);
QARM_ISA_SIZE(qarm_op, 32);
QARM_ISA_SIZE(qarm_ansatz, 32);
QARM_ISA_SIZE(qarm_gate, 16);
QARM_ISA_SIZE(qarm_circuit, 16);
QARM_ISA_SIZE(qarm_dcircuit, 24);
QARM_ISA_SIZE(qarm_table, 16);
QARM_ISA_SIZE(qarm_capabilities, 64);
QARM_ISA_SIZE(qarm_evolution, 64);
QARM_ISA_SIZE(qarm_lindblad, 72);
QARM_ISA_SIZE(qarm_request, 80);
#undef QARM_ISA_SIZE
#endif

#endif
