/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: any device behind QDMI, the Quantum Device Management Interface of the Munich Quantum Software Stack
 * (https://github.com/Munich-Quantum-Software-Stack/QDMI).
 *
 * libqarm is a QDMI client. It loads the driver library named in config.json at run time (dlopen; LoadLibrary on
 * Windows), so it builds without QDMI installed: the vendored headers in qdmi/ give only the types and constants.
 * From the device it reads the sites, the coupling map, the operations with their fidelities, and the program
 * formats; it compiles each circuit for that device (qarm_target.c: placed, routed, two-qubit blocks rewritten, in
 * the device's native gates); and it submits OpenQASM 3 on physical qubits ($index), or OpenQASM 2 on q[n]. A batch
 * of circuits is one job with several programs.
 *
 * config.json:
 *   "backend": "qdmi",
 *   "options": {
 *     "driver": "/path/libqdmi_driver.so",   the QDMI driver (required)
 *     "device": "name or id",                which device of the session (optional when there is one)
 *     "token": "..." or "env:VAR",           QDMI_SESSION_PARAMETER_TOKEN (some drivers want one to submit)
 *     "format": "qasm3" | "qasm2",           when the device takes both (default: qasm3)
 *     "bit_order": "msb_first" | "lsb_first" how a shot's string lists the classical bits (default: msb_first, as
 *                                            OpenQASM and Qiskit print them: c[n-1] first). QDMI does not say.
 *     "hardware": true                       the device is quantum hardware (QCAPS, QRAND); default false
 *   } */
#include "qarm_internal.h"
#include "qdmi/client.h"                  /* qdmi/ next to this file: built with -iquote <libqarm>/qdmi */
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <windows.h>
#define DL_OPEN(p) ((void *)LoadLibraryA(p))
#define DL_SYM(h, s) ((void *)GetProcAddress((HMODULE)(h), s))
#define DL_CLOSE(h) FreeLibrary((HMODULE)(h))
#elif defined(__wasi__)                          /* WebAssembly (bindings/js): no drivers to load, so no qdmi backend */
#define DL_OPEN(p) ((void)(p), (void *)0)
#define DL_SYM(h, s) ((void)(h), (void)(s), (void *)0)
#define DL_CLOSE(h) ((void)(h))
#else
#include <dlfcn.h>
#define DL_OPEN(p) dlopen(p, RTLD_NOW | RTLD_LOCAL)
#define DL_SYM(h, s) dlsym(h, s)
#define DL_CLOSE(h) dlclose(h)
#endif

/* the client functions, from the driver */
#define QDMI_FUNCTIONS(X)                                                                                            \
    X(uint32_t, driver_get_client_abi_version, (void))                                                               \
    X(int, session_alloc, (QDMI_Session *))                                                                          \
    X(int, session_set_parameter, (QDMI_Session, QDMI_Session_Parameter, size_t, const void *))                      \
    X(int, session_init, (QDMI_Session))                                                                             \
    X(int, session_query_session_property, (QDMI_Session, QDMI_Session_Property, size_t, void *, size_t *))          \
    X(void, session_free, (QDMI_Session))                                                                            \
    X(int, device_query_device_property, (QDMI_Device, QDMI_Device_Property, size_t, void *, size_t *))              \
    X(int, device_query_site_property, (QDMI_Device, QDMI_Site, QDMI_Site_Property, size_t, void *, size_t *))       \
    X(int, device_query_operation_property, (QDMI_Device, QDMI_Operation, size_t, const QDMI_Site *, size_t,         \
                                             const double *, QDMI_Operation_Property, size_t, void *, size_t *))     \
    X(int, device_create_job, (QDMI_Device, QDMI_Job *))                                                             \
    X(int, job_set_parameter, (QDMI_Job, QDMI_Job_Parameter, size_t, const void *))                                  \
    X(int, job_set_programs, (QDMI_Job, QDMI_Program_Format, size_t, const size_t *, const void *const *))           \
    X(int, job_query_property, (QDMI_Job, QDMI_Job_Property, size_t, void *, size_t *))                              \
    X(int, job_submit, (QDMI_Job))                                                                                   \
    X(int, job_check, (QDMI_Job, QDMI_Job_Status *))                                                                 \
    X(int, job_get_results, (QDMI_Job, size_t, QDMI_Job_Result, size_t, void *, size_t *))                           \
    X(void, job_free, (QDMI_Job))

#define MAX_JOBS 64

struct qqdmi {
    void *lib;
#define FIELD(ret, name, args) ret(*name) args;
    QDMI_FUNCTIONS(FIELD)
#undef FIELD
    QDMI_Session session;
    QDMI_Device dev;
    char name[128];
    QDMI_Program_Format format;
    int lsb_first, hardware, nq;
    QDMI_Site *sites;                       /* position p in the target = sites[p] */
    qtarget t;
    struct { QDMI_Job job; int count, nbits[512]; char id[64]; } jobs[MAX_JOBS];
    int njobs;
};

static const char *opt(const qj *o, const char *a, const char *dflt)
{
    const char *v = qj_str(qj_get(o, a), NULL);
    return v ? v : dflt;
}

static const char *code(int rc)
{
    switch (rc) {
    case QDMI_SUCCESS: return "success";
    case QDMI_ERROR_FATAL: return "fatal error";
    case QDMI_ERROR_OUTOFMEM: return "out of memory";
    case QDMI_ERROR_NOTIMPLEMENTED: return "not implemented";
    case QDMI_ERROR_LIBNOTFOUND: return "library not found";
    case QDMI_ERROR_NOTFOUND: return "not found";
    case QDMI_ERROR_OUTOFRANGE: return "out of range";
    case QDMI_ERROR_INVALIDARGUMENT: return "invalid argument";
    case QDMI_ERROR_PERMISSIONDENIED: return "permission denied";
    case QDMI_ERROR_NOTSUPPORTED: return "not supported";
    case QDMI_ERROR_BADSTATE: return "bad state";
    case QDMI_ERROR_TIMEOUT: return "timeout";
    default: return "error";
    }
}

/* a device property of any size, malloc'd; NULL when the device does not have it */
static void *dev_prop(qqdmi *b, QDMI_Device_Property p, size_t *size)
{
    size_t n = 0;
    if (b->device_query_device_property(b->dev, p, 0, NULL, &n) != QDMI_SUCCESS || !n) return NULL;
    void *v = calloc(1, n + 1);
    if (v && b->device_query_device_property(b->dev, p, n, v, NULL) != QDMI_SUCCESS) { free(v); return NULL; }
    if (size) *size = n;
    return v;
}

/* the fidelity of an operation on these sites, or -1 */
static double fidelity(qqdmi *b, QDMI_Operation op, size_t ns, const QDMI_Site *s)
{
    double f;
    if (b->device_query_operation_property(b->dev, op, ns, s, 0, NULL, QDMI_OPERATION_PROPERTY_FIDELITY, sizeof f, &f,
                                           NULL) == QDMI_SUCCESS && f > 0 && f <= 1)
        return f;
    return -1;
}

static int position(const qqdmi *b, QDMI_Site s)
{
    for (int p = 0; p < b->nq; p++) if (b->sites[p] == s) return p;
    return -1;
}

/* the device as a target: sites, couplers, native gates, errors */
static int read_device(qqdmi *b, const qj *opts, int qubits, char *err, size_t errlen)
{
    size_t n;
    QDMI_Site *all = dev_prop(b, QDMI_DEVICE_PROPERTY_SITES, &n);
    if (!all) { snprintf(err, errlen, "%s reports no sites", b->name); return 0; }
    b->sites = malloc(n);
    int count = 0;
    for (size_t i = 0; i < n / sizeof *all; i++) {
        bool zone = false;
        if (b->device_query_site_property(b->dev, all[i], QDMI_SITE_PROPERTY_ISZONE, sizeof zone, &zone, NULL) ==
                QDMI_SUCCESS && zone)
            continue;                                         /* a zone of a neutral-atom device, not a qubit */
        b->sites[count++] = all[i];
    }
    free(all);
    b->nq = count;
    if (count < qubits) { snprintf(err, errlen, "%d qubits, %s has %d sites", qubits, b->name, count); return 0; }
    if (!qt_alloc(&b->t, count, qubits)) { snprintf(err, errlen, "out of memory"); return 0; }
    qtarget *t = &b->t;
    t->label = malloc(sizeof(int) * (size_t)count);
    for (int p = 0; p < count; p++) {
        size_t index = (size_t)p;
        b->device_query_site_property(b->dev, b->sites[p], QDMI_SITE_PROPERTY_INDEX, sizeof index, &index, NULL);
        t->label[p] = (int)index;
    }

    /* program format */
    QDMI_Program_Format *fm = dev_prop(b, QDMI_DEVICE_PROPERTY_SUPPORTEDPROGRAMFORMATS, &n);
    int q3 = 0, q2 = 0;
    for (size_t i = 0; fm && i < n / sizeof *fm; i++) { q3 |= fm[i] == QDMI_PROGRAM_FORMAT_QASM3; q2 |= fm[i] == QDMI_PROGRAM_FORMAT_QASM2; }
    free(fm);
    const char *want = opt(opts, "format", q3 ? "qasm3" : "qasm2");
    if (!strcmp(want, "qasm3") && q3) b->format = QDMI_PROGRAM_FORMAT_QASM3;
    else if (!strcmp(want, "qasm2") && q2) b->format = QDMI_PROGRAM_FORMAT_QASM2;
    else { snprintf(err, errlen, "%s takes neither OpenQASM 3 nor 2 (or not the \"format\" asked for)", b->name); return 0; }
    t->qasm2 = b->format == QDMI_PROGRAM_FORMAT_QASM2;

    /* operations: the native gates, and their fidelities */
    QDMI_Operation *ops = dev_prop(b, QDMI_DEVICE_PROPERTY_OPERATIONS, &n);
    int nops = ops ? (int)(n / sizeof *ops) : 0, have_cz = -1, have_cx = -1, rz = 0, sx = 0, ry = 0, rx = 0, meas = -1;
    char names[400] = "";
    for (int i = 0; i < nops; i++) {
        char nm[64] = "";
        b->device_query_operation_property(b->dev, ops[i], 0, NULL, 0, NULL, QDMI_OPERATION_PROPERTY_NAME, sizeof nm,
                                           nm, NULL);
        if (strlen(names) + strlen(nm) + 3 < sizeof names) { if (*names) strcat(names, ", "); strcat(names, nm); }
        if (!strcmp(nm, "cz")) have_cz = i;
        else if (!strcmp(nm, "cx")) have_cx = i;
        else if (!strcmp(nm, "rz")) rz = 1;
        else if (!strcmp(nm, "sx")) sx = 1;
        else if (!strcmp(nm, "ry")) ry = 1;
        else if (!strcmp(nm, "rx")) rx = 1;
        else if (!strcmp(nm, "measure")) meas = i;
    }
    int two = have_cz >= 0 ? have_cz : have_cx;
    if (two < 0 || !rz || !(sx || ry || rx)) {
        snprintf(err, errlen, "%s's gates (%s): libqarm needs cz or cx, and rz with sx, ry or rx", b->name, names);
        free(ops);
        return 0;
    }
    t->twoq = have_cz >= 0 ? G_CZ : G_CX;
    t->euler = sx ? QT_ZSX : ry ? QT_ZYZ : QT_ZXZ;

    /* couplers: the coupling map, else every pair */
    QDMI_Site *cm = dev_prop(b, QDMI_DEVICE_PROPERTY_COUPLINGMAP, &n);
    if (cm)
        for (size_t i = 0; i + 1 < n / sizeof *cm; i += 2) qt_couple(t, position(b, cm[i]), position(b, cm[i + 1]));
    else
        for (int a = 0; a < count; a++) for (int c = a + 1; c < count; c++) qt_couple(t, a, c);
    free(cm);
    for (int a = 0; a < count; a++)
        for (int k = 0; k < t->deg[a]; k++) {
            int c = t->adj[a][k];
            if (c < a) continue;
            QDMI_Site pair[2] = {b->sites[a], b->sites[c]};
            double f = fidelity(b, ops[two], 2, pair);
            if (f < 0) f = fidelity(b, ops[two], 0, NULL);
            if (f >= 0) qt_coupler_error(t, a, c, 1 - f);
        }
    for (int p = 0; p < count && meas >= 0; p++) {
        double f = fidelity(b, ops[meas], 1, &b->sites[p]);
        if (f < 0) f = fidelity(b, ops[meas], 0, NULL);
        if (f >= 0) t->ro[p] = 1 - f;
    }
    free(ops);
    return qt_finish(t, b->name, err, errlen);
}

qqdmi *qqdmi_open(const qj *opts, int qubits, char *err, size_t errlen)
{
    qqdmi *b = calloc(1, sizeof *b);
    const char *path = opt(opts, "driver", "");
    if (!*path) { snprintf(err, errlen, "no \"driver\" (a QDMI driver library) in config.json's options"); goto fail; }
    b->lib = DL_OPEN(path);
    if (!b->lib) { snprintf(err, errlen, "cannot load the QDMI driver %s", path); goto fail; }
#define LOAD(ret, name, args)                                                                                        \
    *(void **)&b->name = DL_SYM(b->lib, "QDMI_" #name);                                                              \
    if (!b->name) { snprintf(err, errlen, "%s has no QDMI_" #name ": not a QDMI driver", path); goto fail; }
    QDMI_FUNCTIONS(LOAD)
#undef LOAD
    uint32_t abi = b->driver_get_client_abi_version();
    if (abi >> 24 != QDMI_CLIENT_ABI_VERSION >> 24) {
        snprintf(err, errlen, "%s: QDMI client ABI %u.%u, libqarm speaks %u.%u", path, abi >> 24, abi >> 16 & 255,
                 QDMI_CLIENT_ABI_VERSION >> 24, QDMI_CLIENT_ABI_VERSION >> 16 & 255);
        goto fail;
    }
    int rc = b->session_alloc(&b->session);
    if (rc != QDMI_SUCCESS) { snprintf(err, errlen, "QDMI session: %s", code(rc)); goto fail; }
    const char *token = opt(opts, "token", NULL);
    if (token && !strncmp(token, "env:", 4)) token = qarm_env(token + 4) ? qarm_env(token + 4) : "";
    if (token) b->session_set_parameter(b->session, QDMI_SESSION_PARAMETER_TOKEN, strlen(token) + 1, token);
    rc = b->session_init(b->session);
    if (rc != QDMI_SUCCESS) {
        snprintf(err, errlen, "QDMI session: %s%s", code(rc), rc == QDMI_ERROR_PERMISSIONDENIED ? " (a \"token\"?)" : "");
        goto fail;
    }
    size_t n = 0;
    QDMI_Device *devs = NULL;
    if (b->session_query_session_property(b->session, QDMI_SESSION_PROPERTY_DEVICES, 0, NULL, &n) == QDMI_SUCCESS && n) {
        devs = malloc(n);
        b->session_query_session_property(b->session, QDMI_SESSION_PROPERTY_DEVICES, n, devs, NULL);
    }
    int ndev = devs ? (int)(n / sizeof *devs) : 0;
    const char *want = opt(opts, "device", NULL);
    char list[300] = "";
    for (int i = 0; i < ndev && !b->dev; i++) {
        char nm[128] = "", id[128] = "";
        b->device_query_device_property(devs[i], QDMI_DEVICE_PROPERTY_NAME, sizeof nm, nm, NULL);
        b->device_query_device_property(devs[i], QDMI_DEVICE_PROPERTY_ID, sizeof id, id, NULL);
        if (strlen(list) + strlen(nm) + strlen(id) + 6 < sizeof list) {
            if (*list) strcat(list, ", ");
            strcat(list, nm);
            if (*id && strcmp(id, nm)) { strcat(list, " ("); strcat(list, id); strcat(list, ")"); }
        }
        if (want ? !strcmp(want, nm) || !strcmp(want, id) : ndev == 1) {
            b->dev = devs[i];
            snprintf(b->name, sizeof b->name, "%s", *nm ? nm : id);
        }
    }
    free(devs);
    if (!b->dev) {
        if (!ndev) snprintf(err, errlen, "the QDMI session has no devices");
        else if (want) snprintf(err, errlen, "no QDMI device \"%s\"; there are: %s", want, list);
        else snprintf(err, errlen, "%d QDMI devices (%s): name one in config.json's options (\"device\")", ndev, list);
        goto fail;
    }
    b->lsb_first = !strcmp(opt(opts, "bit_order", "msb_first"), "lsb_first");
    b->hardware = qj_get(opts, "hardware") && qj_num(qj_get(opts, "hardware"), 0) != 0;
    if (!read_device(b, opts, qubits, err, errlen)) goto fail;
    return b;
fail:
    qqdmi_close(b);
    return NULL;
}

void qqdmi_close(qqdmi *b)
{
    if (!b) return;
    for (int i = 0; i < b->njobs; i++) if (b->jobs[i].job) b->job_free(b->jobs[i].job);
    if (b->session) b->session_free(b->session);
    qt_free(&b->t);
    free(b->sites);
    /* the driver library stays loaded: drivers may keep process-wide state until exit */
    free(b);
}

const char *qqdmi_device(const qqdmi *b) { return b->name; }
int qqdmi_hardware(const qqdmi *b) { return b->hardware; }
char *qqdmi_qasm(qqdmi *b, const qcirc *c, int *final, int *twoq) { return qt_qasm(&b->t, c, final, twoq); }
char *qqdmi_cal_qasm(const qqdmi *b, const int *phys, int count, int ones) { return qt_cal_qasm(&b->t, phys, count, ones); }

/* the classical register's width of a program: bit[n] c; or creg c[n]; */
static int bits_of(const char *q)
{
    const char *p = strstr(q, "bit[");
    if (p) return atoi(p + 4);
    p = strstr(q, "creg c[");
    return p ? atoi(p + 7) : 0;
}

int qqdmi_submit(qqdmi *b, char **qasm, int count, int shots, char *job_id, size_t idlen, char *err, size_t errlen)
{
    if (b->njobs == MAX_JOBS) { snprintf(err, errlen, "more than %d jobs in one run", MAX_JOBS); return 0; }
    if (count > 512) { snprintf(err, errlen, "%d programs in one job (512 at most)", count); return 0; }
    for (int i = 0; i < count; i++)
        if (!qasm[i]) { snprintf(err, errlen, "%s cannot run this circuit (a dynamic circuit needs OpenQASM 3)", b->name); return 0; }
    QDMI_Job job;
    int rc = b->device_create_job(b->dev, &job);
    if (rc != QDMI_SUCCESS) { snprintf(err, errlen, "QDMI job: %s", code(rc)); return 0; }
    size_t s = (size_t)shots, *sizes = malloc(sizeof *sizes * (size_t)count);
    for (int i = 0; i < count; i++) sizes[i] = strlen(qasm[i]) + 1;
    rc = b->job_set_parameter(job, QDMI_JOB_PARAMETER_SHOTSNUM, sizeof s, &s);
    if (rc == QDMI_SUCCESS || rc == QDMI_ERROR_NOTSUPPORTED)
        rc = b->job_set_programs(job, b->format, (size_t)count, sizes, (const void *const *)qasm);
    free(sizes);
    if (rc == QDMI_SUCCESS) rc = b->job_submit(job);
    if (rc != QDMI_SUCCESS) {
        snprintf(err, errlen, "QDMI job on %s: %s", b->name, code(rc));
        b->job_free(job);
        return 0;
    }
    int k = b->njobs++;
    b->jobs[k].job = job;
    b->jobs[k].count = count;
    for (int i = 0; i < count; i++) b->jobs[k].nbits[i] = bits_of(qasm[i]);
    char id[48] = "";
    b->job_query_property(job, QDMI_JOB_PROPERTY_ID, sizeof id, id, NULL);
    snprintf(b->jobs[k].id, sizeof b->jobs[k].id, "qdmi-%d%s%s", k, *id ? ":" : "", id);
    snprintf(job_id, idlen, "%s", b->jobs[k].id);
    return 1;
}

static int find(const qqdmi *b, const char *id)
{
    for (int i = 0; i < b->njobs; i++) if (!strcmp(b->jobs[i].id, id)) return i;
    return -1;
}

int qqdmi_status(qqdmi *b, const char *job_id, char *err, size_t errlen)
{
    int k = find(b, job_id);
    if (k < 0) { snprintf(err, errlen, "no job %s", job_id); return -1; }
    QDMI_Job_Status s;
    int rc = b->job_check(b->jobs[k].job, &s);
    if (rc != QDMI_SUCCESS) { snprintf(err, errlen, "QDMI job %s: %s", job_id, code(rc)); return -1; }
    if (s == QDMI_JOB_STATUS_DONE) return 1;
    if (s == QDMI_JOB_STATUS_FAILED || s == QDMI_JOB_STATUS_CANCELED) {
        snprintf(err, errlen, "QDMI job %s %s", job_id, s == QDMI_JOB_STATUS_FAILED ? "failed" : "was canceled");
        return -1;
    }
    return 0;
}

/* each program's shots as integers, bit j = classical bit j; returns the shots per program */
int qqdmi_results(qqdmi *b, const char *job_id, int count, uint64_t **samples, char *err, size_t errlen)
{
    int k = find(b, job_id), shots = -1;
    if (k < 0) { snprintf(err, errlen, "no job %s", job_id); return -1; }
    for (int i = 0; i < count && i < b->jobs[k].count; i++) {
        size_t n = 0;
        int rc = b->job_get_results(b->jobs[k].job, (size_t)i, QDMI_JOB_RESULT_SHOTS, 0, NULL, &n);
        if (rc != QDMI_SUCCESS || !n) { snprintf(err, errlen, "QDMI job %s, program %d: no shots (%s)", job_id, i, code(rc)); return -1; }
        char *text = calloc(1, n + 1);
        b->job_get_results(b->jobs[k].job, (size_t)i, QDMI_JOB_RESULT_SHOTS, n, text, NULL);
        int m = 1;
        for (char *p = text; *p; p++) m += *p == ',';
        samples[i] = calloc((size_t)m, sizeof **samples);
        int s = 0, nb = b->jobs[k].nbits[i];
        for (char *p = text; *p && s < m; s++) {
            size_t len = strcspn(p, ",");
            uint64_t v = 0;
            for (size_t j = 0; j < len && j < 64; j++) {
                int bit = b->lsb_first ? (int)j : (int)(len - 1 - j);
                if (p[j] == '1') v |= (uint64_t)1 << bit;
            }
            if (nb && (int)len != nb) {
                snprintf(err, errlen, "QDMI job %s, program %d: a shot of %d bits, the program has %d", job_id, i,
                         (int)len, nb);
                free(text);
                return -1;
            }
            samples[i][s] = v;
            p += len;
            if (*p == ',') p++;
        }
        free(text);
        if (shots < 0 || s < shots) shots = s;
    }
    return shots;
}

int qqdmi_session(qqdmi *b, int open, char *err, size_t errlen)
{
    (void)b; (void)open;
    snprintf(err, errlen, "QDMI has no sessions of jobs; each job queues on its own");
    return 0;
}
