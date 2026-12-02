/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm's internals: one gate list feeds the state vector (exact, simulator) and the transpiler (ibm). */
#ifndef QARM_INTERNAL_H
#define QARM_INTERNAL_H
#include <stdint.h>
#include "qarm_json.h"

enum { G_X, G_H, G_S, G_SDG, G_SX, G_RY, G_RZ, G_CX, G_CZ, G_MEASURE, G_RESET, G_PARITY };

/* MEASURE: qubit q0 into classical bit q1; PARITY: classical bit q0 = the XOR of the classical bits in mask; cond: a
 * QDCIRC condition (QARM_IF), 0 always */
typedef struct { int kind, q0, q1; double a; uint32_t cond; uint64_t mask; } qgate;
/* clbits 0: every qubit q is measured at the end into bit q (QCIRC); otherwise a dynamic circuit (QDCIRC) with that
 * many classical bits, measured only by its MEASUREs */
typedef struct { qgate *g; int n, cap, qubits, clbits; } qcirc;

void qc_add(qcirc *c, int kind, int q0, int q1, double a);
void qc_add_if(qcirc *c, int kind, int q0, int q1, double a, uint32_t cond);
void qc_add_parity(qcirc *c, int dst, uint64_t mask, uint32_t cond);
void qc_free(qcirc *c);
/* two-qubit blocks rewritten with the fewest CZ they need (qarm_resynth.c); returns the two-qubit gates saved */
int qc_resynth(qcirc *r);

/* a state vector of 2^n amplitudes; the probabilities of the basis states after the circuit */
int qsv_probabilities(const qcirc *c, double *p, char *err, size_t errlen);

void qarm_note(const char *fmt, ...);
double qarm_now(void);
void qarm_sleep(double seconds);

/* ibm: IBM Quantum's REST API (qarm_ibm.c) */
typedef struct qibm qibm;
qibm *qibm_open(const qj *opts, int qubits, char *err, size_t errlen);
void qibm_close(qibm *b);
const char *qibm_device(const qibm *b);
/* the circuit as an ISA OpenQASM 3 program for the device; final[q] = the physical qubit measured into bit q at the
 * end (the circuit is placed and routed: qubit q starts and ends wherever that is best) */
char *qibm_qasm(qibm *b, const qcirc *c, int *final, int *twoq);
/* readout calibration: physical qubits phys[0..count) prepared in 0 (ones = 0) or 1 and measured into bits 0.. */
char *qibm_cal_qasm(const qibm *b, const int *phys, int count, int ones);
int qibm_submit(qibm *b, char **qasm, int count, int shots, char *job_id, size_t idlen, char *err, size_t errlen);
int qibm_status(qibm *b, const char *job_id, char *err, size_t errlen);    /* 1 done, 0 not yet, -1 failed */
/* samples[i][s]: the bits of shot s of circuit i (bit q = classical bit q); returns shots, or -1 */
int qibm_results(qibm *b, const char *job_id, int count, uint64_t **samples, char *err, size_t errlen);
int qibm_session(qibm *b, int open, char *err, size_t errlen);              /* 1 open, 0 not available */
#endif
