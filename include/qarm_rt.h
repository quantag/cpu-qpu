/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: the native Q-ARM runtime, in C. A program built with -DQARM_RUNTIME and linked with libqarm runs at
 * full speed on its own CPU; the VQE calls of include/qarm.h come here (docs/qarm_v2.md, section 7).
 *
 * Backends, from the config file named by QARM_CONFIG (config.json's format; without QARM_CONFIG none is read, so
 * no run spends QPU time unless asked); QARM_BACKEND overrides its "backend":
 *   exact       the default: a state vector, synchronous, standard error 0
 *   simulator   the same state vector, measured: shots sampled in each measurement basis
 *   ibm         IBM Quantum's REST API (libcurl): the circuits are transpiled here to the device's gates and
 *               qubits, sent as OpenQASM 3 in one Sampler job per batch, and read back asynchronously
 * Reports go to stderr ("[qarm: ...]"; QARM_QUIET=1: none). This header is included by qarm.h; include that. */
#ifndef QARM_RT_H
#define QARM_RT_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* libqarm as a shared library (qarm.dll, libqarm.so, libqarm.dylib; include/qarm_lib.h): the functions below are its
 * interface, the tables of qarm_isa.h its data. QARM_BUILD_DLL: building it; QARM_DLL: a program that uses it. */
#ifndef QARM_API
#if defined(_WIN32) && defined(QARM_BUILD_DLL)
#define QARM_API __declspec(dllexport)
#elif defined(_WIN32) && defined(QARM_DLL)
#define QARM_API __declspec(dllimport)
#elif defined(QARM_BUILD_DLL) && (defined(__GNUC__) || defined(__clang__))
#define QARM_API __attribute__((visibility("default")))
#else
#define QARM_API
#endif
#endif
#define QARM_LIB_VERSION_MAJOR 1
#define QARM_LIB_VERSION_MINOR 0
#define QARM_LIB_VERSION_PATCH 0
#define QARM_LIB_VERSION (QARM_LIB_VERSION_MAJOR << 16 | QARM_LIB_VERSION_MINOR << 8 | QARM_LIB_VERSION_PATCH)

typedef struct qarm_rt qarm_rt;          /* a loaded problem: a Hamiltonian, an ansatz, a backend */
typedef struct qarm_job qarm_job;        /* a batch of energies, possibly still on the QPU */

QARM_API int qarm_rt_load(const qarm_hamiltonian *h, const qarm_ansatz *a, qarm_rt **out);  /* 1 measured, 0 exact, -1 refused */
QARM_API int qarm_rt_expect_n(qarm_rt *r, const double *thetas, int k, int shots, double *e, double *err);  /* 1, or -1 */
QARM_API qarm_job *qarm_rt_submit(qarm_rt *r, const double *thetas, int k, int shots);       /* NULL: failed (stderr) */
QARM_API int qarm_rt_poll(qarm_job *j);                                                     /* 1 done, 0 not yet, -1 failed */
QARM_API int qarm_rt_wait(qarm_job *j, double *e, double *err);                             /* frees j: 1, or -1 */
QARM_API int qarm_rt_grad(qarm_rt *r, const double *theta, int shots, double *e, double *grad);      /* 1, or -1 */
QARM_API int qarm_rt_vsample(qarm_rt *r, const double *theta, int shots, uint64_t *samples);    /* 1, or -1 */
QARM_API int qarm_rt_session(int open);
QARM_API void qarm_rt_free(qarm_rt *r);
QARM_API const char *qarm_rt_where(const qarm_rt *r);                                       /* "ibm: ibm_aachen", ... */

/* QCIRC, QRAND, QCAPS on the backend of the configuration */
QARM_API int qarm_rt_circuit(const qarm_circuit *c, int shots, uint64_t *samples);  /* 1 (on ibm or simulated), -1 refused */
QARM_API int qarm_rt_dcircuit(const qarm_dcircuit *c, int shots, uint64_t *out);    /* QDCIRC: the same */
QARM_API int qarm_rt_rand(void *buf, int n);                                          /* 1 from ibm's measurements, 0 pseudo */
QARM_API int qarm_rt_caps(qarm_capabilities *caps);
/* QEVOLVE: out[i] = <O(t_i)> within *bound (*err: the standard error on a measured backend or of qDRIFT); *how =
 * method | order << 8, *steps: the plan's. 0 exact, 1 measured, -1 refused (the reason on stderr) */
QARM_API int qarm_rt_evolve(const qarm_evolution *e, double *out, double *bound, double *err, uint32_t *how, uint64_t *steps);
/* QLINDBLAD: as qarm_rt_evolve, for an open system; the exact backend only. 0, or -1 refused */
QARM_API int qarm_rt_lindblad(const qarm_lindblad *l, double *out, double *bound, double *err, uint32_t *how, uint64_t *steps);

/* QSEARCH: a phase oracle as tools/qarm_oracle.py writes it; Grover simulated on the search register's amplitudes */
typedef struct qarm_oracle qarm_oracle;
QARM_API qarm_oracle *qarm_rt_oracle_parse(const char *text, char *err, size_t errlen);
QARM_API void qarm_rt_oracle_free(qarm_oracle *o);
QARM_API const char *qarm_rt_oracle_name(const qarm_oracle *o);
QARM_API int qarm_rt_oracle_qubits(const qarm_oracle *o);
QARM_API int qarm_rt_oracle_gates(const qarm_oracle *o);
QARM_API int qarm_rt_search(const qarm_oracle *o, int *x, char *report, size_t len);          /* 1 x found, 2 none, -1 */
QARM_API int qarm_rt_min(const qarm_oracle *o, int *x, long *value, char *report, size_t len);  /* 1, or -1 (a compute oracle) */
QARM_API int qarm_rt_collision(const qarm_oracle *o, int *x, int *y, char *report, size_t len);  /* compute: 1, 2 none, -1 */
QARM_API int qarm_rt_count(const qarm_oracle *o, long *count, double *bound, char *report, size_t len);       /* 1, or -1 */
QARM_API int qarm_rt_ampest(const qarm_oracle *o, int k, double *mean, double *bound, char *report, size_t len);   /* 1, -1 */
QARM_API int qarm_rt_period(const qarm_oracle *o, int *r, char *report, size_t len);    /* compute oracle: 1 r, 2 none, -1 */
QARM_API int qarm_rt_simon(const qarm_oracle *o, int *s, char *report, size_t len);     /* compute oracle: 1 s, 2 none, -1 */
QARM_API int qarm_rt_bv(const qarm_oracle *o, int *s, char *report, size_t len);        /* phase oracle: 1 s, -1 */

/* ---------------------------------------------------------------- the library itself (1.0) */
QARM_API uint32_t qarm_lib_version(void);      /* QARM_LIB_VERSION of the library: major << 16 | minor << 8 | patch */
QARM_API uint32_t qarm_lib_isa(void);          /* the QISA version it implements: major << 8 | minor */
/* Settings, by the names of the environment variables they stand for (QARM_CONFIG, QARM_BACKEND, QARM_QUIET,
 * QARM_SEED, QCPU_SEED, QARM_SV_CACHE_MB, and those that config.json's "env:NAME" values name): a value set here wins
 * over the environment; NULL drops it, back to the environment. A host whose environment the library cannot see (a
 * DLL with its own C runtime, a language runtime with its own copy) sets them here. QARM_CONFIG and QARM_BACKEND
 * take effect at the next call, and only while no problem is loaded (qarm_rt_load without qarm_rt_free): else -1.
 * 0, or -1 (the reason as a message). */
QARM_API int qarm_lib_set(const char *name, const char *value);
QARM_API const char *qarm_lib_get(const char *name);       /* the value in effect, or NULL */
QARM_API const char *qarm_lib_backend(void);   /* "exact", "simulator", "ibm" or "qdmi": the backend of the settings */
/* Reports ("QCIRC: 5 qubits, ...", refusals with their reasons) go to stderr as "[qarm: ...]"; with a function, to
 * it instead (without the brackets), QARM_QUIET aside; NULL: stderr again. The library is not thread-safe: call it
 * from one thread at a time. */
typedef void (*qarm_lib_message_fn)(const char *message, void *user);
QARM_API void qarm_lib_on_message(qarm_lib_message_fn fn, void *user);
QARM_API const char *qarm_lib_last_message(void);           /* the last report ("" before any) */

#ifdef __cplusplus
}
#endif
#endif
