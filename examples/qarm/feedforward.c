/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * QDCIRC (ISA 1.3): dynamic circuits, as C tables. Measurements in the middle of the circuit, resets, and gates
 * that depend on what was measured, within each shot: on a device, feed-forward while the qubits are coherent.
 *
 *   1. Teleportation: qubit 0's state RY(theta)|0> moves to qubit 2. Qubits 0 and 1 are measured, and the
 *      corrections X and Z on qubit 2 depend on the outcomes. RY(-theta) then brings qubit 2 back to |0>: every
 *      shot reads 0 if the state arrived. Without the corrections qubit 2 holds the state with a random Pauli
 *      (I, X, Z or XZ, one each in four), and half the shots read 0, whatever theta is.
 *   2. A three-qubit repetition code: |0> encoded as |000>, a bit flip (an X on one qubit, or small rotations on
 *      all three), the parities q0^q1 and q1^q2 measured on two ancillas, and the flip undone by a gate
 *      conditioned on both syndrome bits. Then the data is read: with the correction, a logical error needs two
 *      flips, so its rate falls from p to about 3p^2.
 *
 * The same binary on a plain CPU simulates the tables itself (qarm.h's classical path); under a Q-ARM runtime
 * the coprocessor runs them (qarm_exec.py, QEMU with libqarm, or an IBM device).
 *   aarch64-linux-gnu-gcc -O1 -iquote include examples/qarm/feedforward.c -o feedforward -lm
 *   python3 qarm_exec.py feedforward */
#include <math.h>
#include <stdio.h>
#include "qarm.h"

#define SHOTS 2000
#define G(k, a, b) {QARM_G_##k, a, b, 0, 0, 0}
#define IF(c, k, a, b) {QARM_G_##k, a, b, 0, c, 0}
#define MEASURE(q, c) {QARM_G_MEASURE, q, c, 0, 0, 0}

static uint64_t out[SHOTS];

static int teleport(double theta, int corrected)
{
    qarm_gate g[] = {
        {QARM_G_RY, 0, 0, 0, 0, theta},                                 /* the state to send */
        G(H, 1, 0), G(CX, 1, 2),                                        /* a Bell pair on qubits 1 and 2 */
        G(CX, 0, 1), G(H, 0, 0), MEASURE(0, 0), MEASURE(1, 1),          /* the Bell measurement */
        IF(QARM_IF_BIT(1, 1), X, 2, 0), IF(QARM_IF_BIT(0, 1), Z, 2, 0), /* the corrections, fed forward */
        {QARM_G_RY, 2, 0, 0, 0, -theta}, MEASURE(2, 2),
    };
    uint32_t n = sizeof g / sizeof g[0];
    if (!corrected) { g[7] = g[9]; g[8] = g[10]; n -= 2; }            /* the corrections left out */
    qarm_dcircuit c = {3, n, 3, 0, g};
    int how = qarm_drun(&c, SHOTS, out);
    if (how < 0) return -1;
    int back = 0;
    for (int i = 0; i < SHOTS; i++) back += !(out[i] >> 2 & 1);
    return back;
}

/* the repetition code: errors[q] = the angle of an RX on data qubit q (pi: a bit flip). Returns the shots whose
 * data read 000; *syn: the syndrome of the first shot */
static int code(const double errors[3], int corrected, int *syn)
{
    qarm_gate g[24];
    int n = 0;
    for (int q = 0; q < 3; q++)
        if (errors[q] != 0) g[n++] = (qarm_gate){QARM_G_RX, (uint8_t)q, 0, 0, 0, errors[q]};
    qarm_gate rest[] = {
        G(CX, 0, 3), G(CX, 1, 3), G(CX, 1, 4), G(CX, 2, 4),            /* ancilla 3: q0^q1, ancilla 4: q1^q2 */
        MEASURE(3, 0), MEASURE(4, 1),
        IF(QARM_IF(0, 2, 1), X, 0, 0),                                  /* syndrome 01: qubit 0 flipped */
        IF(QARM_IF(0, 2, 3), X, 1, 0),                                  /* 11: qubit 1 */
        IF(QARM_IF(0, 2, 2), X, 2, 0),                                  /* 10: qubit 2 */
        G(RESET, 3, 0), G(RESET, 4, 0),                                 /* the ancillas, ready for another round */
        MEASURE(0, 2), MEASURE(1, 3), MEASURE(2, 4),
    };
    for (unsigned i = 0; i < sizeof rest / sizeof rest[0]; i++)
        if (corrected || !rest[i].reserved) g[n++] = rest[i];         /* without the conditional corrections */
    qarm_dcircuit c = {5, (uint32_t)n, 5, 0, g};
    if (qarm_drun(&c, SHOTS, out) < 0) return -1;
    int ok = 0;
    for (int i = 0; i < SHOTS; i++) ok += (out[i] >> 2 & 7) == 0;
    *syn = (int)(out[0] & 3);
    return ok;
}

int main(void)
{
    int with = teleport(2.0, 1), without = teleport(2.0, 0);
    printf("teleportation of RY(2.0)|0>: back to |0> in %d of %d shots with the corrections, %d without (expected "
           "all, and half)\n", with, SHOTS, without);
    double none[3] = {0, 0, 0};
    int syn;
    printf("repetition code, no error: %d of %d shots read 000\n", code(none, 1, &syn), SHOTS);
    static const char *bits[] = {"00", "01", "10", "11"};
    for (int q = 0; q < 3; q++) {
        double e[3] = {0, 0, 0};
        e[q] = M_PI;
        int ok = code(e, 1, &syn);
        printf("repetition code, a bit flip on qubit %d: syndrome %s, corrected: %d of %d shots read 000\n", q,
               bits[syn], ok, SHOTS);
    }
    double eps = 2 * asin(sqrt(0.1)), small[3] = {eps, eps, eps};       /* each qubit flips with p = 0.1 */
    int raw = code(small, 0, &syn), fixed = code(small, 1, &syn);
    printf("repetition code, every qubit flipped with p = 0.1: data 000 in %.3f of the shots uncorrected, %.3f "
           "corrected (expected 0.729 and 0.972)\n", (double)raw / SHOTS, (double)fixed / SHOTS);
    return 0;
}
