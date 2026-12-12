/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm's internals: one gate list feeds the state vector (exact, simulator) and the transpiler (ibm). */
#ifndef QARM_INTERNAL_H
#define QARM_INTERNAL_H
#include <stdint.h>
#include "qarm_json.h"

enum { G_X, G_H, G_S, G_SDG, G_SX, G_RY, G_RZ, G_CX, G_CZ, G_MEASURE, G_RESET, G_PARITY, G_ORACLE, G_PHASE };

/* MEASURE: qubit q0 into classical bit q1; PARITY: classical bit q0 = the XOR of the classical bits in mask; ORACLE:
 * qubits q1 .. q1 + out - 1 XOR f(x), x on qubits q0 .. q0 + in - 1; PHASE: (-1)^f(x) (1.5, table oracles); cond: a
 * QDCIRC condition (QARM_IF), 0 always */
typedef struct { int kind, q0, q1; double a; uint32_t cond; uint64_t mask; const uint64_t *f; int in, out; } qgate;
/* clbits 0: every qubit q is measured at the end into bit q (QCIRC); otherwise a dynamic circuit (QDCIRC) with that
 * many classical bits, measured only by its MEASUREs */
typedef struct { qgate *g; int n, cap, qubits, clbits; } qcirc;

void qc_add(qcirc *c, int kind, int q0, int q1, double a);
void qc_add_if(qcirc *c, int kind, int q0, int q1, double a, uint32_t cond);
void qc_add_parity(qcirc *c, int dst, uint64_t mask, uint32_t cond);
/* an ORACLE or PHASE gate; f stays the caller's until the circuit is freed */
void qc_add_table(qcirc *c, int kind, int x, int y, int in, int out, const uint64_t *f, uint32_t cond);
int qc_tables(const qcirc *c);                           /* the ORACLE and PHASE gates in c */
void qc_free(qcirc *c);
/* two-qubit blocks rewritten with the fewest CZ they need (qarm_resynth.c); returns the two-qubit gates saved */
int qc_resynth(qcirc *r);

/* a state vector of 2^n amplitudes; the probabilities of the basis states after the circuit */
int qsv_probabilities(const qcirc *c, double *p, char *err, size_t errlen);

void qarm_note(const char *fmt, ...);
/* a setting: qarm_lib_set's value, else the environment's (getenv) */
const char *qarm_env(const char *name);
int qarm_env_set(const char *name, const char *value);   /* 0, or -1 (too many, or no memory) */
extern unsigned qarm_seed_generation;                    /* changes when QARM_SEED or QCPU_SEED is set: reseed */
typedef void (*qarm_note_fn)(const char *message, void *user);
void qarm_note_to(qarm_note_fn fn, void *user);          /* reports to fn instead of stderr; NULL: stderr */
const char *qarm_note_last(void);
double qarm_now(void);
void qarm_sleep(double seconds);

/* a quantum device as a compilation target (qarm_target.c), for the ibm and qdmi backends */
enum { QT_ZSX, QT_ZYZ, QT_ZXZ };                 /* one-qubit gates: rz with sx, ry or rx */
typedef struct {
    int nq, n;                                   /* the device's qubits; the circuits' qubits, for the chain */
    int *deg, *cap, **adj;                       /* the coupling graph, without qubits and couplers that fail */
    double *ro, **edge;                          /* readout error per qubit, two-qubit gate error per coupler */
    unsigned char *dist;                         /* couplers between two qubits, nq x nq (255: not connected) */
    int *chain;                                  /* n connected qubits with the lowest errors */
    int *sig, nsig, cached[64];                  /* the two-qubit gates of the last circuit placed, and its placement */
    int twoq;                                    /* the native two-qubit gate: G_CZ or G_CX */
    int euler;                                   /* QT_ZSX, QT_ZYZ or QT_ZXZ */
    int qasm2;                                   /* OpenQASM 2 on qreg q[nq] (no dynamic circuits); else 3 on $k */
    int *label;                                  /* the physical qubit's number in OpenQASM 3 ($label[p]); NULL: p */
} qtarget;
int qt_alloc(qtarget *t, int nq, int n);         /* every qubit uncoupled, readout error 0.05 until known */
void qt_couple(qtarget *t, int a, int b);        /* a coupler, error 0.01 until known */
void qt_coupler_error(qtarget *t, int a, int b, double e);
int qt_finish(qtarget *t, const char *dev, char *err, size_t errlen);   /* errors of 0.5 or more drop out; the chain */
/* the circuit as an ISA program for the target; final[q] = the physical qubit measured into bit q at the end (the
 * circuit is placed and routed: qubit q starts and ends wherever that is best); NULL when the target cannot run it
 * (a dynamic circuit in OpenQASM 2) */
char *qt_qasm(qtarget *t, const qcirc *c, int *final, int *twoq);
/* readout calibration: physical qubits phys[0..count) prepared in 0 (ones = 0) or 1 and measured into bits 0.. */
char *qt_cal_qasm(const qtarget *t, const int *phys, int count, int ones);
void qt_free(qtarget *t);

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

/* IBM's JSON (qarm_ibm.c, built with or without libcurl): the target from a backend's configuration and
 * properties, a Sampler V2 job's params, and its results */
int qibm_target_json(qtarget *t, const qj *conf, const qj *props, int qubits, const char *dev, char *err, size_t errlen);
void qibm_sampler_params(qbuf *b, char **qasm, int count, int shots);
int qibm_results_json(const qj *v, int count, uint64_t **samples, char *err, size_t errlen);

/* qrmi: a quantum resource behind QRMI, the Quantum Resource Management Interface (qarm_qrmi.c) */
typedef struct qqrmi qqrmi;
qqrmi *qqrmi_open(const qj *opts, int qubits, char *err, size_t errlen);
void qqrmi_close(qqrmi *b);
const char *qqrmi_device(const qqrmi *b);
char *qqrmi_qasm(qqrmi *b, const qcirc *c, int *final, int *twoq);
char *qqrmi_cal_qasm(const qqrmi *b, const int *phys, int count, int ones);
int qqrmi_submit(qqrmi *b, char **qasm, int count, int shots, char *job_id, size_t idlen, char *err, size_t errlen);
int qqrmi_status(qqrmi *b, const char *job_id, char *err, size_t errlen);
int qqrmi_results(qqrmi *b, const char *job_id, int count, uint64_t **samples, char *err, size_t errlen);
int qqrmi_session(qqrmi *b, int open, char *err, size_t errlen);

/* qdmi: a device behind QDMI, the Quantum Device Management Interface (qarm_qdmi.c); the same calls as ibm's */
typedef struct qqdmi qqdmi;
qqdmi *qqdmi_open(const qj *opts, int qubits, char *err, size_t errlen);
void qqdmi_close(qqdmi *b);
const char *qqdmi_device(const qqdmi *b);
int qqdmi_hardware(const qqdmi *b);                  /* config.json says it is quantum hardware */
char *qqdmi_qasm(qqdmi *b, const qcirc *c, int *final, int *twoq);
char *qqdmi_cal_qasm(const qqdmi *b, const int *phys, int count, int ones);
int qqdmi_submit(qqdmi *b, char **qasm, int count, int shots, char *job_id, size_t idlen, char *err, size_t errlen);
int qqdmi_status(qqdmi *b, const char *job_id, char *err, size_t errlen);
int qqdmi_results(qqdmi *b, const char *job_id, int count, uint64_t **samples, char *err, size_t errlen);
int qqdmi_session(qqdmi *b, int open, char *err, size_t errlen);
#endif
