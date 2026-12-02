/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: IBM Quantum over its REST API (https://quantum.cloud.ibm.com/docs/api/qiskit-runtime-rest).
 *
 * The service runs only ISA circuits: the device's own gates on physically connected qubits. So the circuits are
 * transpiled here, by qarm_target.c: placed, routed, two-qubit blocks rewritten, in cz, rz and sx. Devices with the CZ gate set (Heron: Fez, Torino, Aachen, Marrakesh, Kingston).
 * Built with -DQARM_NO_CURL the ibm backend is absent. */
#include "qarm_internal.h"
#include "qarm_isa.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

/* ---- IBM's JSON, shared with the qrmi backend (QRMI's IBM resources speak it too) ---- */

/* the target from IBM's backend configuration and properties: needs cz, rz and sx; errors from the calibration */
int qibm_target_json(qtarget *t, const qj *conf, const qj *props, int qubits, const char *dev, char *err, size_t errlen)
{
    int nq = (int)qj_num(qj_get(conf, "n_qubits"), 0), have = 0;
    const qj *basis = qj_get(conf, "basis_gates");
    for (int i = 0; i < qj_len(basis); i++) {
        const char *g = qj_str(qj_at(basis, i), "");
        have |= (!strcmp(g, "cz")) << 0 | (!strcmp(g, "rz")) << 1 | (!strcmp(g, "sx")) << 2;
    }
    if (have != 7) { snprintf(err, errlen, "%s: libqarm needs the gates cz, rz and sx (a Heron device)", dev); return 0; }
    if (nq < qubits) { snprintf(err, errlen, "%d qubits, %s has %d", qubits, dev, nq); return 0; }
    if (!qt_alloc(t, nq, qubits)) { snprintf(err, errlen, "out of memory"); return 0; }
    const qj *cm = qj_get(conf, "coupling_map");
    for (int i = 0; i < qj_len(cm); i++)
        qt_couple(t, (int)qj_num(qj_at(qj_at(cm, i), 0), -1), (int)qj_num(qj_at(qj_at(cm, i), 1), -1));
    for (int q = 0; q < t->nq; q++) {
        const qj *pq = qj_at(qj_get(props, "qubits"), q);
        for (int k = 0; k < qj_len(pq); k++)
            if (!strcmp(qj_str(qj_get(qj_at(pq, k), "name"), ""), "readout_error"))
                t->ro[q] = qj_num(qj_get(qj_at(pq, k), "value"), 0.05);
    }
    const qj *gates = qj_get(props, "gates");
    for (int i = 0; i < qj_len(gates); i++) {
        const qj *g = qj_at(gates, i);
        if (strcmp(qj_str(qj_get(g, "gate"), ""), "cz")) continue;
        const qj *qs = qj_get(g, "qubits"), *ps = qj_get(g, "parameters");
        double e = 0.01;
        for (int k = 0; k < qj_len(ps); k++)
            if (!strcmp(qj_str(qj_get(qj_at(ps, k), "name"), ""), "gate_error")) e = qj_num(qj_get(qj_at(ps, k), "value"), 0.01);
        qt_coupler_error(t, (int)qj_num(qj_at(qs, 0), -1), (int)qj_num(qj_at(qs, 1), -1), e);
    }
    return qt_finish(t, dev, err, errlen);
}

/* a Sampler V2 job's params: every circuit a pub with the shots */
void qibm_sampler_params(qbuf *b, char **qasm, int count, int shots)
{
    qb_add(b, "{\"version\": 2, \"options\": {}, \"pubs\": [");
    for (int i = 0; i < count; i++) {
        qb_add(b, i ? ", [" : "[");
        qb_json_str(b, qasm[i]);
        qb_printf(b, ", null, %d]", shots);
    }
    qb_add(b, "]}");
}

/* each pub's data.c.samples (hex strings) as integers; returns the shots, or -1 */
int qibm_results_json(const qj *v, int count, uint64_t **samples, char *err, size_t errlen)
{
    const qj *res = qj_get(v, "results");
    int shots = -1;
    if (qj_len(res) != count) { snprintf(err, errlen, "%d results for %d circuits", qj_len(res), count); return -1; }
    for (int i = 0; i < count; i++) {
        const qj *smp = qj_path(qj_at(res, i), "data.c.samples");
        int ns = qj_len(smp);
        if (!smp || (shots >= 0 && ns != shots)) { snprintf(err, errlen, "result %d: no data.c.samples", i); return -1; }
        shots = ns;
        samples[i] = malloc(sizeof **samples * (size_t)(ns ? ns : 1));
        for (int s = 0; s < ns; s++) samples[i][s] = strtoull(qj_str(qj_at(smp, s), "0"), NULL, 16);
    }
    return shots;
}

#ifdef QARM_NO_CURL
struct qibm { int unused; };
qibm *qibm_open(const qj *opts, int qubits, char *err, size_t errlen)
{
    (void)opts; (void)qubits;
    snprintf(err, errlen, "libqarm was built without libcurl (QARM_NO_CURL): no ibm backend");
    return NULL;
}
void qibm_close(qibm *b) { (void)b; }
const char *qibm_device(const qibm *b) { (void)b; return "none"; }
char *qibm_qasm(qibm *b, const qcirc *c, int *final, int *twoq) { (void)b; (void)c; (void)final; *twoq = 0; return NULL; }
char *qibm_cal_qasm(const qibm *b, const int *phys, int count, int ones) { (void)b; (void)phys; (void)count; (void)ones; return NULL; }
int qibm_submit(qibm *b, char **q, int n, int s, char *id, size_t il, char *e, size_t el) { (void)b; (void)q; (void)n; (void)s; (void)id; (void)il; snprintf(e, el, "no libcurl"); return 0; }
int qibm_status(qibm *b, const char *id, char *e, size_t el) { (void)b; (void)id; snprintf(e, el, "no libcurl"); return -1; }
int qibm_results(qibm *b, const char *id, int n, uint64_t **s, char *e, size_t el) { (void)b; (void)id; (void)n; (void)s; snprintf(e, el, "no libcurl"); return -1; }
int qibm_session(qibm *b, int open, char *e, size_t el) { (void)b; (void)open; snprintf(e, el, "no libcurl"); return 0; }
#else
#include <curl/curl.h>

#define API_VERSION "2026-04-15"

struct qibm {
    char apikey[1024], iam[512], crn[512], base[512], dev[128], session[128], token[8192];
    double expiry;
    qtarget t;                               /* the device as a compilation target (qarm_target.c) */
};

static size_t on_data(char *p, size_t size, size_t n, void *ud)
{
    qb_addn((qbuf *)ud, p, size * n);
    return size * n;
}

/* one request; returns the HTTP status, or -1 (err) */
static long http(const char *method, const char *url, const char *body, const char *type, const char *auth,
                 const char *crn, qbuf *resp, char *err, size_t errlen)
{
    static int inited;
    if (!inited) { curl_global_init(CURL_GLOBAL_DEFAULT); inited = 1; }
    CURL *h = curl_easy_init();
    struct curl_slist *hd = NULL;
    char line[9000];
    hd = curl_slist_append(hd, "Accept: application/json");
    if (type) { snprintf(line, sizeof line, "Content-Type: %s", type); hd = curl_slist_append(hd, line); }
    if (auth) { snprintf(line, sizeof line, "Authorization: Bearer %s", auth); hd = curl_slist_append(hd, line); }
    if (crn) {
        snprintf(line, sizeof line, "Service-CRN: %s", crn); hd = curl_slist_append(hd, line);
        hd = curl_slist_append(hd, "IBM-API-Version: " API_VERSION);
    }
    resp->n = 0;
    if (resp->s) resp->s[0] = 0;
    curl_easy_setopt(h, CURLOPT_URL, url);
    curl_easy_setopt(h, CURLOPT_CUSTOMREQUEST, method);
    if (body) curl_easy_setopt(h, CURLOPT_POSTFIELDS, body);
    curl_easy_setopt(h, CURLOPT_HTTPHEADER, hd);
    curl_easy_setopt(h, CURLOPT_WRITEFUNCTION, on_data);
    curl_easy_setopt(h, CURLOPT_WRITEDATA, resp);
    curl_easy_setopt(h, CURLOPT_TIMEOUT, 120L);
    curl_easy_setopt(h, CURLOPT_USERAGENT, "libqarm/1");
    CURLcode rc = curl_easy_perform(h);
    long status = -1;
    if (rc != CURLE_OK) snprintf(err, errlen, "%s %s: %s", method, url, curl_easy_strerror(rc));
    else curl_easy_getinfo(h, CURLINFO_RESPONSE_CODE, &status);
    curl_slist_free_all(hd);
    curl_easy_cleanup(h);
    if (!resp->s) qb_add(resp, "");
    return status;
}

/* an error message from a failed response */
static void api_error(const char *what, long status, const qbuf *resp, char *err, size_t errlen)
{
    char e[300];
    qj *v = qj_parse(resp->s, e, sizeof e);
    const char *msg = qj_str(qj_path(v, "errors.0.message"), NULL);
    if (!msg) msg = qj_str(qj_get(v, "message"), NULL);
    if (!msg) msg = qj_str(qj_get(v, "errorMessage"), NULL);
    snprintf(err, errlen, "%s: HTTP %ld%s%.300s", what, status, msg || resp->n ? ": " : "", msg ? msg : resp->s);
    qj_free(v);
}

static int authenticate(qibm *b, char *err, size_t errlen)
{
    if (b->token[0] && qarm_now() < b->expiry - 120) return 1;
    CURL *h = curl_easy_init();
    char *key = curl_easy_escape(h, b->apikey, 0);
    qbuf body = {0}, resp = {0};
    qb_printf(&body, "grant_type=urn%%3Aibm%%3Aparams%%3Aoauth%%3Agrant-type%%3Aapikey&apikey=%s", key);
    curl_free(key);
    curl_easy_cleanup(h);
    char url[600];
    snprintf(url, sizeof url, "%s/identity/token", b->iam);
    long st = http("POST", url, body.s, "application/x-www-form-urlencoded", NULL, NULL, &resp, err, errlen);
    qb_free(&body);
    int ok = 0;
    if (st == 200) {
        char e[200];
        qj *v = qj_parse(resp.s, e, sizeof e);
        const char *tok = qj_str(qj_get(v, "access_token"), NULL);
        if (tok && strlen(tok) < sizeof b->token) {
            snprintf(b->token, sizeof b->token, "%s", tok);
            b->expiry = qarm_now() + qj_num(qj_get(v, "expires_in"), 3600);
            ok = 1;
        } else
            snprintf(err, errlen, "IBM Cloud IAM: no access token in the answer");
        qj_free(v);
    } else if (st > 0)
        api_error("IBM Cloud IAM (is ibm_token in config.json an IBM Quantum API key?)", st, &resp, err, errlen);
    qb_free(&resp);
    return ok;
}

/* a GET or POST to the Qiskit Runtime API; the parsed answer, or NULL (err) */
static qj *api(qibm *b, const char *method, const char *path, const char *body, char *err, size_t errlen)
{
    if (!authenticate(b, err, errlen)) return NULL;
    char url[1024];
    snprintf(url, sizeof url, "%s%s", b->base, path);
    qbuf resp = {0};
    long st = http(method, url, body, body ? "application/json" : NULL, b->token, b->crn, &resp, err, errlen);
    qj *v = NULL;
    if (st >= 200 && st < 300) {
        char e[200];
        v = qj_parse(resp.n ? resp.s : "{}", e, sizeof e);
        if (!v) snprintf(err, errlen, "%s %s: the answer is not JSON (%s)", method, path, e);
    } else if (st > 0) {
        char what[300];
        snprintf(what, sizeof what, "%s %s", method, path);
        api_error(what, st, &resp, err, errlen);
    }
    qb_free(&resp);
    return v;
}

static int find_crn(qibm *b, const char *instance, const char *search, char *err, size_t errlen)
{
    if (!strncmp(instance, "crn:", 4)) { snprintf(b->crn, sizeof b->crn, "%s", instance); return 1; }
    if (!authenticate(b, err, errlen)) return 0;
    char url[600], cursor[2048] = "";
    snprintf(url, sizeof url, "%s/v3/resources/search?limit=100", search);
    for (int page = 0; page < 20; page++) {
        qbuf body = {0}, resp = {0};
        qb_add(&body, "{\"query\": \"service_name:quantum-computing\", \"fields\": [\"crn\", \"name\"]");
        if (cursor[0]) { qb_add(&body, ", \"search_cursor\": "); qb_json_str(&body, cursor); }
        qb_add(&body, "}");
        long st = http("POST", url, body.s, "application/json", b->token, NULL, &resp, err, errlen);
        qb_free(&body);
        if (st != 200) {
            if (st > 0) api_error("IBM Cloud Global Search (the instance's CRN)", st, &resp, err, errlen);
            qb_free(&resp);
            return 0;
        }
        char e[200];
        qj *v = qj_parse(resp.s, e, sizeof e);
        qb_free(&resp);
        const qj *items = qj_get(v, "items");
        for (int i = 0; i < qj_len(items); i++) {
            const qj *it = qj_at(items, i);
            if (!strcmp(qj_str(qj_get(it, "name"), ""), instance)) {
                snprintf(b->crn, sizeof b->crn, "%s", qj_str(qj_get(it, "crn"), ""));
                qj_free(v);
                return 1;
            }
        }
        const char *next = qj_str(qj_get(v, "search_cursor"), NULL);
        int more = next && qj_len(items) == 100;
        if (more) snprintf(cursor, sizeof cursor, "%s", next);
        qj_free(v);
        if (!more) break;
    }
    snprintf(err, errlen, "no IBM Quantum instance named \"%s\" in this account (use its CRN in \"instance\")", instance);
    return 0;
}

static const char *opt(const qj *o, const char *a, const char *b2, const char *dflt)
{
    const char *v = qj_str(qj_get(o, a), NULL);
    if (!v && b2) v = qj_str(qj_get(o, b2), NULL);
    return v ? v : dflt;
}

qibm *qibm_open(const qj *opts, int qubits, char *err, size_t errlen)
{
    qibm *b = calloc(1, sizeof *b);
    const char *key = opt(opts, "ibm_token", "token", "");
    if (!strncmp(key, "env:", 4)) key = getenv(key + 4) ? getenv(key + 4) : "";
    const char *instance = opt(opts, "instance", NULL, ""), *dev = opt(opts, "device", "backend", "");
    if (!*key) { snprintf(err, errlen, "no ibm_token in config.json's options"); goto fail; }
    if (!*instance) { snprintf(err, errlen, "no instance (a CRN or a name) in config.json's options"); goto fail; }
    if (!*dev || !strcmp(dev, "least_busy")) { snprintf(err, errlen, "name the device in config.json's options (\"device\": \"ibm_aachen\"); libqarm does not pick one"); goto fail; }
    snprintf(b->apikey, sizeof b->apikey, "%s", key);
    snprintf(b->dev, sizeof b->dev, "%s", dev);
    snprintf(b->iam, sizeof b->iam, "%s", opt(opts, "iam_url", NULL, "https://iam.cloud.ibm.com"));
    if (!find_crn(b, instance, opt(opts, "search_url", NULL, "https://api.global-search-tagging.cloud.ibm.com"), err, errlen))
        goto fail;
    const char *url = opt(opts, "url", NULL, NULL);
    if (url) snprintf(b->base, sizeof b->base, "%s", url);
    else {                                                     /* the region: the 6th field of the CRN */
        char region[64] = "us-east";
        const char *p = b->crn;
        for (int f = 0; f < 5 && p; f++) p = strchr(p, ':') ? strchr(p, ':') + 1 : NULL;
        if (p) { size_t n = strcspn(p, ":"); if (n && n < sizeof region) { memcpy(region, p, n); region[n] = 0; } }
        if (!strcmp(region, "us-east")) snprintf(b->base, sizeof b->base, "https://quantum.cloud.ibm.com/api/v1");
        else snprintf(b->base, sizeof b->base, "https://%s.quantum.cloud.ibm.com/api/v1", region);
    }
    char path[300];
    snprintf(path, sizeof path, "/backends/%s/configuration", b->dev);
    qj *conf = api(b, "GET", path, NULL, err, errlen);
    if (!conf) goto fail;
    snprintf(path, sizeof path, "/backends/%s/properties", b->dev);
    char perr[300];
    qj *props = api(b, "GET", path, NULL, perr, sizeof perr);     /* without them every qubit counts the same */
    int ok = qibm_target_json(&b->t, conf, props, qubits, b->dev, err, errlen);
    qj_free(conf);
    qj_free(props);
    if (!ok) goto fail;
    return b;
fail:
    qibm_close(b);
    return NULL;
}

void qibm_close(qibm *b)
{
    if (!b) return;
    qt_free(&b->t);
    free(b);
}

const char *qibm_device(const qibm *b) { return b->dev; }

char *qibm_qasm(qibm *b, const qcirc *c, int *final, int *twoq) { return qt_qasm(&b->t, c, final, twoq); }

char *qibm_cal_qasm(const qibm *b, const int *phys, int count, int ones) { return qt_cal_qasm(&b->t, phys, count, ones); }

int qibm_submit(qibm *b, char **qasm, int count, int shots, char *job_id, size_t idlen, char *err, size_t errlen)
{
    qbuf body = {0};
    qb_add(&body, "{\"program_id\": \"sampler\", \"backend\": ");
    qb_json_str(&body, b->dev);
    if (b->session[0]) { qb_add(&body, ", \"session_id\": "); qb_json_str(&body, b->session); }
    qb_add(&body, ", \"params\": ");
    qibm_sampler_params(&body, qasm, count, shots);
    qb_add(&body, "}");
    qj *v = api(b, "POST", "/jobs", body.s, err, errlen);
    qb_free(&body);
    const char *id = qj_str(qj_get(v, "id"), NULL);
    if (v && !id) snprintf(err, errlen, "POST /jobs: no job id in the answer");
    if (id) snprintf(job_id, idlen, "%s", id);
    qj_free(v);
    return id != NULL;
}

int qibm_status(qibm *b, const char *job_id, char *err, size_t errlen)
{
    char path[300];
    snprintf(path, sizeof path, "/jobs/%s", job_id);
    qj *v = api(b, "GET", path, NULL, err, errlen);
    if (!v) return -1;
    const qj *st = qj_get(v, "state");
    const char *s = qj_str(qj_get(st, "status"), qj_str(qj_get(v, "status"), ""));
    int r = 0;
    if (!strcmp(s, "Completed") || !strcmp(s, "COMPLETED")) r = 1;
    else if (!strcmp(s, "Failed") || !strcmp(s, "Cancelled") || !strcmp(s, "FAILED") || !strcmp(s, "CANCELLED")) {
        snprintf(err, errlen, "%s: %s", s, qj_str(qj_get(st, "reason"), "no reason given"));
        r = -1;
    }
    qj_free(v);
    return r;
}

int qibm_results(qibm *b, const char *job_id, int count, uint64_t **samples, char *err, size_t errlen)
{
    char path[300];
    snprintf(path, sizeof path, "/jobs/%s/results", job_id);
    qj *v = api(b, "GET", path, NULL, err, errlen);
    if (!v) return -1;
    int shots = qibm_results_json(v, count, samples, err, errlen);
    qj_free(v);
    return shots;
}

int qibm_session(qibm *b, int open, char *err, size_t errlen)
{
    if (!open) {
        if (!b->session[0]) { snprintf(err, errlen, "no session open"); return 1; }
        char path[300], e[300];
        snprintf(path, sizeof path, "/sessions/%s", b->session);
        qj_free(api(b, "PATCH", path, "{\"accepting_jobs\": false}", e, sizeof e));
        snprintf(err, errlen, "session %s closed", b->session);
        b->session[0] = 0;
        return 1;
    }
    if (b->session[0]) { snprintf(err, errlen, "session %s already open", b->session); return 1; }
    qbuf body = {0};
    qb_add(&body, "{\"mode\": \"dedicated\", \"backend\": ");
    qb_json_str(&body, b->dev);
    qb_add(&body, "}");
    char e[400];
    qj *v = api(b, "POST", "/sessions", body.s, e, sizeof e);
    qb_free(&body);
    const char *id = qj_str(qj_get(v, "id"), NULL);
    if (id) {
        snprintf(b->session, sizeof b->session, "%s", id);
        snprintf(err, errlen, "session %s on %s", id, b->dev);
    } else
        snprintf(err, errlen, "no session (%s); each job queues on its own", v ? "no id in the answer" : e);
    qj_free(v);
    return id != NULL;
}
#endif
