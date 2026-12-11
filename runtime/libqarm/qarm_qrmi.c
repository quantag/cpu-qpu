/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: a quantum resource behind QRMI, the Quantum Resource Management Interface
 * (https://github.com/qiskit-community/qrmi), as HPC centres use it to schedule QPUs with Slurm, PBS or LSF.
 *
 * libqarm loads QRMI's C library (libqrmi.so) at run time, so it builds without it. Per resource it:
 *   - reads the device: qrmi_resource_target(), IBM's configuration and properties;
 *   - compiles each circuit for it (qarm_target.c: placed, routed, two-qubit blocks rewritten, in cz, rz and sx);
 *   - acquires the resource (an IBM session) once per program, unless the job already holds it
 *     (QRMI_JOB_ACQUISITION_TOKEN, as QRMI's Slurm plugin sets it); then QRMI uses that session and libqarm
 *     leaves it to the job;
 *   - runs each batch as one task: a Qiskit Sampler V2 payload of OpenQASM 3 circuits on physical qubits;
 *   - polls the task, reads its result (data.c.samples), and releases the resource when the program exits.
 * The resource types are QRMI's IBM ones, ibm-quantum-compute-service and ibm-quantum-system: they take Qiskit
 * primitive payloads. Other types (Pasqal, IQM, ...) take other payloads and are refused with the reason.
 *
 * config.json:
 *   "backend": "qrmi",
 *   "options": {
 *     "library": "/path/libqrmi.so",          QRMI's C library (default: libqrmi.so on the library path)
 *     "resource": "ibm_kingston",            the resource (default: the first of QRMI_JOB_QPU_RESOURCES, or of
 *                                            SLURM_JOB_QPU_RESOURCES, as QRMI's Slurm plugin sets them)
 *     "type": "ibm-quantum-compute-service", its QRMI type (default: from QRMI_JOB_QPU_TYPES / SLURM_JOB_QPU_TYPES)
 *     "settings": { "QRMI_IBM_QCS_ENDPOINT": "...", ... }
 *                                            the resource's QRMI settings; without them QRMI reads them from the
 *                                            environment, <resource>_QRMI_IBM_QCS_ENDPOINT and so on
 *   } */
#if !defined(_WIN32) && !defined(_POSIX_C_SOURCE) && !defined(__APPLE__)
#define _POSIX_C_SOURCE 200809L               /* setenv, strdup */
#endif
#include "qarm_internal.h"
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef __wasi__                                  /* WebAssembly (bindings/js): no library to load, so no qrmi backend */
qqrmi *qqrmi_open(const qj *opts, int qubits, char *err, size_t errlen)
{
    (void)opts; (void)qubits;
    snprintf(err, errlen, "libqarm in WebAssembly has no qrmi backend");
    return NULL;
}
void qqrmi_close(qqrmi *b) { (void)b; }
const char *qqrmi_device(const qqrmi *b) { (void)b; return "none"; }
char *qqrmi_qasm(qqrmi *b, const qcirc *c, int *final, int *twoq) { (void)b; (void)c; (void)final; *twoq = 0; return NULL; }
char *qqrmi_cal_qasm(const qqrmi *b, const int *phys, int count, int ones) { (void)b; (void)phys; (void)count; (void)ones; return NULL; }
int qqrmi_submit(qqrmi *b, char **q, int n, int s, char *id, size_t il, char *e, size_t el) { (void)b; (void)q; (void)n; (void)s; (void)id; (void)il; snprintf(e, el, "no qrmi backend"); return -1; }
int qqrmi_status(qqrmi *b, const char *id, char *e, size_t el) { (void)b; (void)id; snprintf(e, el, "no qrmi backend"); return -1; }
int qqrmi_results(qqrmi *b, const char *id, int n, uint64_t **s, char *e, size_t el) { (void)b; (void)id; (void)n; (void)s; snprintf(e, el, "no qrmi backend"); return -1; }
int qqrmi_session(qqrmi *b, int open, char *e, size_t el) { (void)b; (void)open; snprintf(e, el, "no qrmi backend"); return 0; }
#else

#ifdef _WIN32
#include <windows.h>
#define DL_OPEN(p) ((void *)LoadLibraryA(p))
#define DL_SYM(h, s) ((void *)GetProcAddress((HMODULE)(h), s))
#define LIBQRMI "qrmi.dll"
#else
#include <dlfcn.h>
#include <pthread.h>
#define DL_OPEN(p) dlopen(p, RTLD_NOW | RTLD_LOCAL)
#define DL_SYM(h, s) dlsym(h, s)
#ifdef __APPLE__
#define LIBQRMI "libqrmi.dylib"
#else
#define LIBQRMI "libqrmi.so"
#endif
#endif

/* the parts of qrmi.h (QRMI 0.28) that libqarm uses: the layouts must match */
typedef struct QrmiQuantumResource QrmiQuantumResource;
typedef struct { char *key, *value; } QrmiKeyValue;
typedef struct { QrmiKeyValue *variables; size_t length; } QrmiConfigMap;
enum { QRMI_SUCCESS = 0 };
enum { QRMI_TASK_QUEUED, QRMI_TASK_RUNNING, QRMI_TASK_COMPLETED, QRMI_TASK_FAILED, QRMI_TASK_CANCELLED };
enum { QRMI_TYPE_IBM_QUANTUM_SYSTEM = 0, QRMI_TYPE_IBM_QUANTUM_COMPUTE_SERVICE = 1 };
typedef struct {
    int tag;                                       /* 0: QRMI_PAYLOAD_QISKIT_PRIMITIVE */
    union {
        struct { char *input, *program_id; } qiskit_primitive;
        char reserve[64];                          /* the largest member of QRMI's union is smaller */
    } u;
} QrmiPayload;

#define QRMI_FUNCTIONS(X)                                                                                            \
    X(int, qrmi_config_resource_type_from_str, (const char *, int *))                                                \
    X(QrmiQuantumResource *, qrmi_resource_new, (const char *, int))                                                 \
    X(QrmiQuantumResource *, qrmi_resource_new_from_config, (const char *, int, const QrmiConfigMap *))              \
    X(int, qrmi_resource_free, (QrmiQuantumResource *))                                                              \
    X(int, qrmi_resource_target, (QrmiQuantumResource *, char **))                                                   \
    X(int, qrmi_resource_acquire, (QrmiQuantumResource *, char **))                                                  \
    X(int, qrmi_resource_release, (QrmiQuantumResource *, const char *))                                             \
    X(int, qrmi_resource_task_start, (QrmiQuantumResource *, const QrmiPayload *, char **))                          \
    X(int, qrmi_resource_task_status, (QrmiQuantumResource *, const char *, int *))                                  \
    X(int, qrmi_resource_task_result, (QrmiQuantumResource *, const char *, char **))                                \
    X(char *, qrmi_get_last_error, (void))                                                                           \
    X(int, qrmi_string_free, (char *))

/* QRMI's library and the resource: one per process, acquired at the first use and released at exit, so a
 * program's circuits share one session however often libqarm opens the device */
static struct qrmi_lib {
    void *lib;
#define FIELD(ret, name, args) ret(*name) args;
    QRMI_FUNCTIONS(FIELD)
#undef FIELD
    QrmiQuantumResource *res;
    char name[128], type[64], token[256];
    char *target;                                   /* the resource's target() JSON */
    int acquired;                                   /* libqarm acquired it, and releases it */
} Q;

struct qqrmi {
    struct qrmi_lib *q;
    qtarget t;
};

static void release_now(void)
{
    if (Q.res) {
        if (Q.acquired && Q.token[0]) Q.qrmi_resource_release(Q.res, Q.token);
        Q.qrmi_resource_free(Q.res);
        Q.res = NULL;
    }
    free(Q.target);
    Q.target = NULL;                                /* QRMI's library stays loaded: it keeps a runtime until exit */
}

/* At exit the main thread's thread-locals are gone, QRMI's async runtime context among them, so the release runs on
 * a thread of its own. pthread_create comes from QRMI's library's dependencies: libqarm links nothing for it. */
#ifdef _WIN32
static DWORD WINAPI release_thread(LPVOID unused) { (void)unused; release_now(); return 0; }
static void release_at_exit(void)
{
    HANDLE h = CreateThread(NULL, 0, release_thread, NULL, 0, NULL);
    if (h) { WaitForSingleObject(h, 30000); CloseHandle(h); }
}
#else
static void *release_thread(void *unused) { (void)unused; release_now(); return NULL; }
static void release_at_exit(void)
{
    int (*create)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
    int (*join)(pthread_t, void **);
    *(void **)&create = Q.lib ? DL_SYM(Q.lib, "pthread_create") : NULL;
    *(void **)&join = Q.lib ? DL_SYM(Q.lib, "pthread_join") : NULL;
    pthread_t th;
    if (create && join && create(&th, NULL, release_thread, NULL) == 0) join(th, NULL);
    /* else the resource is left to QRMI's own expiry (an IBM session's TTL) */
}
#endif

static const char *opt(const qj *o, const char *a, const char *dflt)
{
    const char *v = qj_str(qj_get(o, a), NULL);
    return v ? v : dflt;
}

/* QRMI's last error, into err after a prefix */
static void last_error(const char *what, char *err, size_t errlen)
{
    char *e = Q.qrmi_get_last_error ? Q.qrmi_get_last_error() : NULL;
    snprintf(err, errlen, "%s: %s", what, e && *e ? e : "QRMI gave no reason");
    if (e && Q.qrmi_string_free) Q.qrmi_string_free(e);
}

/* item i of a comma-separated environment list (QRMI_LIST_DELIMITER, if set) */
static int env_item(const char *name, const char *legacy, int i, char *out, size_t len)
{
    const char *v = getenv(name);
    if (!v || !*v) v = getenv(legacy);
    if (!v || !*v) return 0;
    const char *sep = getenv("QRMI_LIST_DELIMITER");
    if (!sep || !*sep) sep = ",";
    for (int k = 0; k < i && v; k++) { v = strstr(v, sep); if (v) v += strlen(sep); }
    if (!v) return 0;
    size_t n = strcspn(v, sep);
    if (!n || n >= len) return 0;
    memcpy(out, v, n);
    out[n] = 0;
    return 1;
}

/* the library, the resource, its target and its acquisition, once */
static int setup(const qj *opts, char *err, size_t errlen)
{
    if (Q.res) return 1;
    struct qrmi_lib *b = &Q;
    const char *path = opt(opts, "library", LIBQRMI);
    if (!b->lib) {
        void *h = DL_OPEN(path);
        if (!h) { snprintf(err, errlen, "cannot load QRMI's library %s (\"library\" in config.json's options)", path); return 0; }
#define LOAD(ret, name, args)                                                                                        \
        *(void **)&b->name = DL_SYM(h, #name);                                                                       \
        if (!b->name) {                                                                                              \
            snprintf(err, errlen, "%s has no " #name ": not QRMI's C library (0.28 or newer)", path);                \
            memset(b, 0, sizeof *b);                                                                                 \
            return 0;                                                                                                \
        }
        QRMI_FUNCTIONS(LOAD)
#undef LOAD
        b->lib = h;
    }

    /* which resource: config.json, else the job's (QRMI's Slurm plugin) */
    const char *r = opt(opts, "resource", NULL), *ty = opt(opts, "type", NULL);
    int from_job = 0;
    if (r) snprintf(b->name, sizeof b->name, "%s", r);
    else if (env_item("QRMI_JOB_QPU_RESOURCES", "SLURM_JOB_QPU_RESOURCES", 0, b->name, sizeof b->name)) from_job = 1;
    else {
        snprintf(err, errlen, "no \"resource\" in config.json's options, and no QRMI_JOB_QPU_RESOURCES (a Slurm job's QPU)");
        return 0;
    }
    if (ty) snprintf(b->type, sizeof b->type, "%s", ty);
    else if (!from_job || !env_item("QRMI_JOB_QPU_TYPES", "SLURM_JOB_QPU_TYPES", 0, b->type, sizeof b->type))
        snprintf(b->type, sizeof b->type, "ibm-quantum-compute-service");
    int type;
    if (b->qrmi_config_resource_type_from_str(b->type, &type) != QRMI_SUCCESS) {
        last_error("QRMI resource type", err, errlen);
        return 0;
    }
    if (type != QRMI_TYPE_IBM_QUANTUM_COMPUTE_SERVICE && type != QRMI_TYPE_IBM_QUANTUM_SYSTEM) {
        snprintf(err, errlen, "%s is a %s resource: libqarm runs QRMI's IBM resources (ibm-quantum-compute-service, "
                 "ibm-quantum-system), which take Qiskit Sampler payloads", b->name, b->type);
        return 0;
    }

    /* a session the job already holds (QRMI's Slurm plugin): <resource>_QRMI_JOB_ACQUISITION_TOKEN or
     * <resource>_QRMI_IBM_QCS_SESSION_ID, as QRMI reads them, or the plain QRMI_JOB_ACQUISITION_TOKEN */
    const qj *set = qj_get(opts, "settings");
    char held[256] = "", var[256];
    int seen = 0;                                   /* QRMI finds the session itself */
    static const char *const keys[] = {"QRMI_JOB_ACQUISITION_TOKEN", "QRMI_IBM_QCS_SESSION_ID"};
    for (int k = 0; k < 2 && !held[0]; k++) {
        const char *v = qj_str(qj_get(set, keys[k]), NULL);
        if (!v && !(set && qj_len(set) > 0)) {
            snprintf(var, sizeof var, "%s_%s", b->name, keys[k]);
            v = getenv(var);
        }
        if (v && *v) { snprintf(held, sizeof held, "%s", v); seen = 1; }
    }
    if (!held[0] && getenv("QRMI_JOB_ACQUISITION_TOKEN") && *getenv("QRMI_JOB_ACQUISITION_TOKEN"))
        snprintf(held, sizeof held, "%s", getenv("QRMI_JOB_ACQUISITION_TOKEN"));

    /* the resource, with config.json's settings or the environment's */
    QrmiQuantumResource *res;
    if (set && qj_len(set) > 0) {
        int n = qj_len(set);
        QrmiKeyValue *kv = calloc((size_t)n + 1, sizeof *kv);
        for (int i = 0; i < n; i++) {
            const qj *m = qj_at(set, i);
            const char *v = qj_str(m, "");
            if (!strncmp(v, "env:", 4)) v = getenv(v + 4) ? getenv(v + 4) : "";   /* a secret kept out of the file */
            kv[i].key = m->key;
            kv[i].value = (char *)v;
        }
        if (held[0] && !seen) { kv[n].key = "QRMI_JOB_ACQUISITION_TOKEN"; kv[n++].value = held; }
        QrmiConfigMap cm = {kv, (size_t)n};
        res = b->qrmi_resource_new_from_config(b->name, type, &cm);
        free(kv);
    } else {
        if (held[0] && !seen) {                     /* where QRMI looks for it */
            snprintf(var, sizeof var, "%s_QRMI_JOB_ACQUISITION_TOKEN", b->name);
#ifdef _WIN32
            _putenv_s(var, held);
#else
            setenv(var, held, 1);
#endif
        }
        res = b->qrmi_resource_new(b->name, type);
    }
    if (!res) { last_error(b->name, err, errlen); return 0; }

    /* the device */
    char *target = NULL;
    if (b->qrmi_resource_target(res, &target) != QRMI_SUCCESS || !target) {
        last_error("QRMI target", err, errlen);
        b->qrmi_resource_free(res);
        return 0;
    }
    b->target = strdup(target);
    b->qrmi_string_free(target);

    /* the resource for this program, unless the job holds it already */
    b->acquired = 0;
    if (held[0]) snprintf(b->token, sizeof b->token, "%s", held);
    else {
        char *tok = NULL;
        if (b->qrmi_resource_acquire(res, &tok) != QRMI_SUCCESS || !tok) {
            last_error("QRMI acquire", err, errlen);
            b->qrmi_resource_free(res);
            free(b->target);
            b->target = NULL;
            return 0;
        }
        snprintf(b->token, sizeof b->token, "%s", tok);
        b->qrmi_string_free(tok);
        b->acquired = 1;
    }
    static int registered;
    if (!registered) { atexit(release_at_exit); registered = 1; }
    b->res = res;
    return 1;
}

qqrmi *qqrmi_open(const qj *opts, int qubits, char *err, size_t errlen)
{
    if (!setup(opts, err, errlen)) return NULL;
    char perr[200];
    qj *doc = qj_parse(Q.target, perr, sizeof perr);
    if (!doc || !qj_get(doc, "configuration") || !qj_get(qj_get(doc, "configuration"), "n_qubits")) {
        snprintf(err, errlen, "%s: QRMI gave no backend configuration%s%s", Q.name, doc ? "" : ": ", doc ? "" : perr);
        qj_free(doc);
        return NULL;
    }
    qqrmi *b = calloc(1, sizeof *b);
    b->q = &Q;
    int ok = qibm_target_json(&b->t, qj_get(doc, "configuration"), qj_get(doc, "properties"), qubits, Q.name, err, errlen);
    qj_free(doc);
    if (!ok) { qqrmi_close(b); return NULL; }
    return b;
}

void qqrmi_close(qqrmi *b)
{
    if (!b) return;
    qt_free(&b->t);
    free(b);
}

const char *qqrmi_device(const qqrmi *b) { return b->q->name; }
char *qqrmi_qasm(qqrmi *b, const qcirc *c, int *final, int *twoq) { return qt_qasm(&b->t, c, final, twoq); }
char *qqrmi_cal_qasm(const qqrmi *b, const int *phys, int count, int ones) { return qt_cal_qasm(&b->t, phys, count, ones); }

int qqrmi_submit(qqrmi *b, char **qasm, int count, int shots, char *job_id, size_t idlen, char *err, size_t errlen)
{
    qbuf in = {0};
    qibm_sampler_params(&in, qasm, count, shots);
    QrmiPayload p;
    memset(&p, 0, sizeof p);
    p.tag = 0;
    p.u.qiskit_primitive.input = in.s;
    p.u.qiskit_primitive.program_id = "sampler";
    char *id = NULL;
    int rc = b->q->qrmi_resource_task_start(b->q->res, &p, &id);
    qb_free(&in);
    if (rc != QRMI_SUCCESS || !id) { last_error("QRMI task", err, errlen); return 0; }
    snprintf(job_id, idlen, "%s", id);
    b->q->qrmi_string_free(id);
    return 1;
}

int qqrmi_status(qqrmi *b, const char *job_id, char *err, size_t errlen)
{
    int s;
    if (b->q->qrmi_resource_task_status(b->q->res, job_id, &s) != QRMI_SUCCESS) { last_error(job_id, err, errlen); return -1; }
    if (s == QRMI_TASK_COMPLETED) return 1;
    if (s == QRMI_TASK_FAILED || s == QRMI_TASK_CANCELLED) {
        snprintf(err, errlen, "QRMI task %s %s", job_id, s == QRMI_TASK_FAILED ? "failed" : "was cancelled");
        return -1;
    }
    return 0;
}

int qqrmi_results(qqrmi *b, const char *job_id, int count, uint64_t **samples, char *err, size_t errlen)
{
    char *text = NULL;
    if (b->q->qrmi_resource_task_result(b->q->res, job_id, &text) != QRMI_SUCCESS || !text) {
        last_error(job_id, err, errlen);
        return -1;
    }
    char perr[200];
    qj *v = qj_parse(text, perr, sizeof perr);
    b->q->qrmi_string_free(text);
    if (!v) { snprintf(err, errlen, "QRMI task %s: its result is not JSON (%s)", job_id, perr); return -1; }
    int shots = qibm_results_json(v, count, samples, err, errlen);
    qj_free(v);
    return shots;
}

int qqrmi_session(qqrmi *b, int open, char *err, size_t errlen)
{
    if (!open) { snprintf(err, errlen, "%s: the resource is released when the program is done with it", b->q->name); return 1; }
    snprintf(err, errlen, "%s held (%s)%s", b->q->name, b->q->token, b->q->acquired ? "" : " by the job");
    return 1;
}
#endif                                           /* not __wasi__ */
