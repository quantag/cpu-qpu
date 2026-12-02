/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: IBM Quantum over its REST API (https://quantum.cloud.ibm.com/docs/api/qiskit-runtime-rest).
 *
 * The service runs only ISA circuits: the device's own gates on physically connected qubits. So the circuits are
 * transpiled here: the circuit's qubits placed on the device so that qubits which interact are neighbours (on the
 * chain of n connected qubits with the lowest readout and CZ errors, or anywhere on the lattice; see "placement and
 * routing" below); SWAPs along couplers, chosen with a look at the gates that follow, for a two-qubit gate between
 * qubits that are not neighbours; pairs of equal two-qubit gates with nothing between them removed; each run of
 * gates on one pair rewritten with the fewest CZ it needs (qarm_resynth.c); CX as H CZ H;
 * the one-qubit gates between two CZs fused into rz sx rz sx rz. Devices with the CZ gate set (Heron: Fez, Torino, Aachen, Marrakesh, Kingston).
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
typedef struct { double r, i; } cx;
static cx cmul(cx a, cx b) { return (cx){a.r * b.r - a.i * b.i, a.r * b.i + a.i * b.r}; }
static double cabs_(cx a) { return hypot(a.r, a.i); }
static double carg_(cx a) { return atan2(a.i, a.r); }
typedef struct { cx m[4]; } mat;                          /* [[m0, m1], [m2, m3]] */

static mat mmul(mat a, mat b)
{
    mat r;
    for (int i = 0; i < 2; i++)
        for (int j = 0; j < 2; j++) {
            cx s = cmul(a.m[2 * i], b.m[j]), t = cmul(a.m[2 * i + 1], b.m[2 + j]);
            r.m[2 * i + j] = (cx){s.r + t.r, s.i + t.i};
        }
    return r;
}

static mat gate_matrix(int kind, double a)
{
    const double h = 0.70710678118654752440;
    double c = cos(a / 2), s = sin(a / 2);
    switch (kind) {
    case G_X: return (mat){{{0, 0}, {1, 0}, {1, 0}, {0, 0}}};
    case G_H: return (mat){{{h, 0}, {h, 0}, {h, 0}, {-h, 0}}};
    case G_S: return (mat){{{1, 0}, {0, 0}, {0, 0}, {0, 1}}};
    case G_SDG: return (mat){{{1, 0}, {0, 0}, {0, 0}, {0, -1}}};
    case G_SX: return (mat){{{.5, .5}, {.5, -.5}, {.5, -.5}, {.5, .5}}};
    case G_RY: return (mat){{{c, 0}, {-s, 0}, {s, 0}, {c, 0}}};
    default: return (mat){{{c, -s}, {0, 0}, {0, 0}, {c, s}}};    /* G_RZ */
    }
}

static double wrap(double a)
{
    a = fmod(a, 2 * M_PI);
    if (a > M_PI) a -= 2 * M_PI;
    if (a <= -M_PI) a += 2 * M_PI;
    return a;
}

/* U = U3(theta, phi, lambda) up to phase = rz(lambda) sx rz(theta + pi) sx rz(phi + pi) in time order */
static void emit_1q(qbuf *o, mat u, int phys)
{
    double a00 = cabs_(u.m[0]), a10 = cabs_(u.m[2]);
    double theta = 2 * atan2(a10, a00), phi, lam;
    if (a10 < 1e-10) {                                        /* diagonal: one rz */
        double z = wrap(carg_(u.m[3]) - carg_(u.m[0]));
        if (fabs(z) > 1e-10) qb_printf(o, "rz(%.17g) $%d;\n", z, phys);
        return;
    }
    if (a00 < 1e-10) { lam = 0; phi = carg_(u.m[2]) - carg_((cx){-u.m[1].r, -u.m[1].i}); }
    else {
        double g = carg_(u.m[0]);
        phi = carg_(u.m[2]) - g;
        lam = carg_((cx){-u.m[1].r, -u.m[1].i}) - g;
    }
    double r1 = wrap(lam), r2 = wrap(theta + M_PI), r3 = wrap(phi + M_PI);
    if (fabs(r1) > 1e-10) qb_printf(o, "rz(%.17g) $%d;\n", r1, phys);
    qb_printf(o, "sx $%d;\n", phys);
    if (fabs(r2) > 1e-10) qb_printf(o, "rz(%.17g) $%d;\n", r2, phys);
    qb_printf(o, "sx $%d;\n", phys);
    if (fabs(r3) > 1e-10) qb_printf(o, "rz(%.17g) $%d;\n", r3, phys);
}


#include <curl/curl.h>

#define API_VERSION "2026-04-15"

struct qibm {
    char apikey[1024], iam[512], crn[512], base[512], dev[128], session[128], token[8192];
    double expiry;
    int n, *chain, nq;
    int *deg, (*adj)[8];                     /* the device's coupling graph, without qubits and couplers that fail */
    double *ro, (*edge)[8];                  /* readout error per qubit, CZ error per coupler */
    unsigned char *dist;                     /* couplers between two qubits, nq x nq (255: not connected) */
    int *sig, nsig, cached[64];              /* the two-qubit gates of the last circuit placed, and its placement */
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

/* the chain of n connected qubits with the lowest sum of readout and CZ errors */
typedef struct { int nq, *deg, (*adj)[8]; double *ro, (*edge)[8]; long visits; double best; int *path, *bestp; } search;
#define VISITS_PER_START 20000
#define FAILED 0.5                                   /* a readout or CZ error from which a qubit or coupler is unused */

static void dfs(search *s, int depth, int n, double score, char *used)
{
    if (score >= s->best || ++s->visits > VISITS_PER_START) return;
    if (depth == n) { s->best = score; memcpy(s->bestp, s->path, sizeof(int) * (size_t)n); return; }
    int last = s->path[depth - 1];
    for (int i = 0; i < s->deg[last]; i++) {
        int q = s->adj[last][i];
        if (used[q]) continue;
        used[q] = 1;
        s->path[depth] = q;
        dfs(s, depth + 1, n, score + s->ro[q] + s->edge[last][i], used);
        used[q] = 0;
    }
}

/* the device's graph (qubits, couplers, errors, distances) into b, and the chain */
static int choose_chain(qibm *b, const qj *conf, const qj *props, char *err, size_t errlen)
{
    int nq = b->nq;
    b->deg = calloc((size_t)nq, sizeof *b->deg);
    b->adj = calloc((size_t)nq, sizeof *b->adj);
    b->ro = calloc((size_t)nq, sizeof *b->ro);
    b->edge = calloc((size_t)nq, sizeof *b->edge);
    b->dist = malloc((size_t)nq * (size_t)nq);
    const qj *cm = qj_get(conf, "coupling_map");
    for (int i = 0; i < qj_len(cm); i++) {
        int a = (int)qj_num(qj_at(qj_at(cm, i), 0), -1), c = (int)qj_num(qj_at(qj_at(cm, i), 1), -1);
        if (a < 0 || c < 0 || a >= nq || c >= nq || a == c) continue;
        for (int pass = 0; pass < 2; pass++) {
            int dup = 0;
            for (int k = 0; k < b->deg[a]; k++) dup |= b->adj[a][k] == c;
            if (!dup && b->deg[a] < 8) { b->edge[a][b->deg[a]] = 0.01; b->adj[a][b->deg[a]++] = c; }
            int t = a; a = c; c = t;
        }
    }
    for (int q = 0; q < nq; q++) {
        b->ro[q] = 0.05;
        const qj *pq = qj_at(qj_get(props, "qubits"), q);
        for (int k = 0; k < qj_len(pq); k++)
            if (!strcmp(qj_str(qj_get(qj_at(pq, k), "name"), ""), "readout_error"))
                b->ro[q] = qj_num(qj_get(qj_at(pq, k), "value"), 0.05);
    }
    const qj *gates = qj_get(props, "gates");
    for (int i = 0; i < qj_len(gates); i++) {
        const qj *g = qj_at(gates, i);
        if (strcmp(qj_str(qj_get(g, "gate"), ""), "cz")) continue;
        const qj *qs = qj_get(g, "qubits"), *ps = qj_get(g, "parameters");
        int a = (int)qj_num(qj_at(qs, 0), -1), c = (int)qj_num(qj_at(qs, 1), -1);
        double e = 0.01;
        for (int k = 0; k < qj_len(ps); k++)
            if (!strcmp(qj_str(qj_get(qj_at(ps, k), "name"), ""), "gate_error")) e = qj_num(qj_get(qj_at(ps, k), "value"), 0.01);
        for (int pass = 0; pass < 2 && a >= 0 && c >= 0 && a < nq && c < nq; pass++) {
            for (int k = 0; k < b->deg[a]; k++)
                if (b->adj[a][k] == c) b->edge[a][k] = e;
            int t = a; a = c; c = t;
        }
    }
    for (int q = 0; q < nq; q++) {                             /* drop failed couplers and qubits */
        int k = 0;
        for (int i = 0; i < b->deg[q]; i++) {
            int x = b->adj[q][i];
            if (b->edge[q][i] >= FAILED || b->ro[q] >= FAILED || b->ro[x] >= FAILED) continue;
            b->adj[q][k] = x; b->edge[q][k] = b->edge[q][i]; k++;
        }
        b->deg[q] = k;
    }
    int *queue = malloc(sizeof(int) * (size_t)nq);
    memset(b->dist, 255, (size_t)nq * (size_t)nq);
    for (int q = 0; q < nq; q++) {                             /* breadth first from every qubit */
        unsigned char *d = b->dist + (size_t)q * (size_t)nq;
        int h = 0, t = 0;
        d[q] = 0;
        queue[t++] = q;
        while (h < t) {
            int u = queue[h++];
            for (int i = 0; i < b->deg[u]; i++)
                if (d[b->adj[u][i]] == 255 && d[u] < 254) { d[b->adj[u][i]] = (unsigned char)(d[u] + 1); queue[t++] = b->adj[u][i]; }
        }
    }
    free(queue);
    search s = {0};
    s.nq = nq; s.deg = b->deg; s.adj = b->adj; s.ro = b->ro; s.edge = b->edge;
    s.best = 1e300;
    s.path = calloc((size_t)b->n, sizeof *s.path);
    s.bestp = calloc((size_t)b->n, sizeof *s.bestp);
    char *used = calloc((size_t)nq, 1);
    for (int q = 0; q < nq; q++) {
        if (s.ro[q] >= FAILED) continue;
        s.path[0] = q;
        used[q] = 1;
        if (b->n == 1) { if (s.ro[q] < s.best) { s.best = s.ro[q]; s.bestp[0] = q; } }
        else { s.visits = 0; dfs(&s, 1, b->n, s.ro[q], used); }
        used[q] = 0;
    }
    int ok = s.best < 1e299;
    if (ok) { b->chain = s.bestp; s.bestp = NULL; }
    else snprintf(err, errlen, "%s has no chain of %d connected qubits", b->dev, b->n);
    free(used); free(s.path); free(s.bestp);
    return ok;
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
    b->n = qubits;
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
    b->nq = (int)qj_num(qj_get(conf, "n_qubits"), 0);
    const qj *basis = qj_get(conf, "basis_gates");
    int have = 0;
    for (int i = 0; i < qj_len(basis); i++) {
        const char *g = qj_str(qj_at(basis, i), "");
        have |= (!strcmp(g, "cz")) << 0 | (!strcmp(g, "rz")) << 1 | (!strcmp(g, "sx")) << 2;
    }
    if (have != 7) { snprintf(err, errlen, "%s: libqarm needs the gates cz, rz and sx (a Heron device)", b->dev); qj_free(conf); goto fail; }
    if (b->nq < qubits) { snprintf(err, errlen, "%d qubits, %s has %d", qubits, b->dev, b->nq); qj_free(conf); goto fail; }
    snprintf(path, sizeof path, "/backends/%s/properties", b->dev);
    char perr[300];
    qj *props = api(b, "GET", path, NULL, perr, sizeof perr);     /* without them every qubit counts the same */
    int ok = choose_chain(b, conf, props, err, errlen);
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
    free(b->chain); free(b->deg); free(b->adj); free(b->ro); free(b->edge); free(b->dist); free(b->sig);
    free(b);
}

const char *qibm_device(const qibm *b) { return b->dev; }

/* ---- placement and routing on the device ----
 * A circuit is placed (which physical qubit each of its qubits starts on) and routed: SWAPs along couplers for a
 * two-qubit gate between qubits that are not neighbours, chosen by the cost of the gates that follow. A SWAP with a
 * qubit no circuit qubit is on (still |0>) is a move: two CX. Then pairs of equal two-qubit gates with nothing
 * between them on their qubits are removed, and each run of gates on one pair is rewritten with the fewest CZ it
 * needs (qarm_resynth.c; so a SWAP next to a gate on the same pair costs at most 3 CZ together). Two families of placements are routed and the best kept (fewest
 * two-qubit gates, then the lowest sum of their CZ errors and the readout errors measured):
 *  - on the chain (n connected qubits with the lowest errors): the order given, then every order for up to 6
 *    qubits, else orders grown from the interactions and improved by exchanging two qubits;
 *  - on the lattice: grown from good qubits, each next qubit (the one with the most gates with those placed) on the
 *    free qubit nearest its partners, then improved by exchanges and by moves to free qubits.
 * A circuit without two-qubit gates stays on the chain in the order given. The placement found is kept for the next
 * circuit with the same two-qubit gates (a batch's circuits differ only in one-qubit gates). */
#define LOOKAHEAD 12
#define EXHAUSTIVE_PLACEMENT 6
#define SEEDS 16
#define FORWARD_BACK 3

static int two_q(const qgate *g) { return (g->kind == G_CX || g->kind == G_CZ) && g->q0 != g->q1; }
static int dist(const qibm *b, int p, int q) { return b->dist[(size_t)p * (size_t)b->nq + (size_t)q]; }
static double edge_err(const qibm *b, int p, int q)
{
    for (int i = 0; i < b->deg[p]; i++) if (b->adj[p][i] == q) return b->edge[p][i];
    return FAILED;
}

/* the cost of the next LOOKAHEAD two-qubit gates after gate i with qubit -> physical qubit pos: the SWAPs they
 * would need, nearer gates weighted more */
static double ahead(const qibm *b, const qcirc *c, int i, const int *pos)
{
    double cost = 0, w = 1;
    for (int j = i + 1, k = 0; j < c->n && k < LOOKAHEAD; j++) {
        if (!two_q(&c->g[j])) continue;
        cost += w * (dist(b, pos[c->g[j].q0], pos[c->g[j].q1]) - 1);
        w *= 0.8;
        k++;
    }
    return cost;
}

/* does gate g act on qubit q */
static int touches(const qgate *g, int q)
{
    if (g->kind == G_PARITY) return 0;
    return g->q0 == q || ((g->kind == G_CX || g->kind == G_CZ) && g->q1 == q);
}

/* remove pairs of equal unconditioned two-qubit gates with no gate on either qubit between them; returns the
 * number of two-qubit gates left */
static int cancel_pairs(qcirc *r)
{
    char *gone = calloc((size_t)r->n + 1, 1);
    for (int again = 1; again;) {
        again = 0;
        for (int i = 0; i < r->n; i++) {
            const qgate *a = &r->g[i];
            if (gone[i] || !two_q(a) || a->cond) continue;
            int j = i + 1;
            while (j < r->n && (gone[j] || !(touches(&r->g[j], a->q0) || touches(&r->g[j], a->q1)))) j++;
            if (j == r->n) continue;
            const qgate *b = &r->g[j];
            int same = b->kind == a->kind && !b->cond &&
                       ((b->q0 == a->q0 && b->q1 == a->q1) || (a->kind == G_CZ && b->q0 == a->q1 && b->q1 == a->q0));
            if (same) { gone[i] = gone[j] = 1; again = 1; }
        }
    }
    int k = 0, twoq = 0;
    for (int i = 0; i < r->n; i++)
        if (!gone[i]) { twoq += two_q(&r->g[i]); r->g[k++] = r->g[i]; }
    r->n = k;
    free(gone);
    return twoq;
}

/* c routed from the placement start (qubit -> physical qubit) into r (gates on physical qubits); final[q] = the
 * physical qubit of qubit q at the end; returns the two-qubit gates in r, and in *errs the sum of their CZ errors
 * and the readout errors of the qubits measured; -1 when a gate's qubits are not connected at all */
static int route(const qibm *b, const qcirc *c, const int *start, qcirc *r, int *final, double *errs)
{
    int n = c->qubits, pos[64], *occ = malloc(sizeof(int) * (size_t)b->nq);
    for (int p = 0; p < b->nq; p++) occ[p] = -1;
    for (int q = 0; q < n; q++) { pos[q] = start[q]; occ[start[q]] = q; }
    memset(r, 0, sizeof *r);
    r->qubits = b->nq;
    r->clbits = c->clbits;
    *errs = 0;
    for (int i = 0; i < c->n; i++) {
        const qgate *g = &c->g[i];
        if (g->kind == G_MEASURE) { qc_add_if(r, G_MEASURE, pos[g->q0], g->q1, 0, g->cond); *errs += b->ro[pos[g->q0]]; continue; }
        if (g->kind == G_PARITY) { qc_add_parity(r, g->q0, g->mask, g->cond); continue; }   /* no qubits */
        if (!two_q(g)) { qc_add_if(r, g->kind, pos[g->q0], 0, g->a, g->cond); continue; }
        if (dist(b, pos[g->q0], pos[g->q1]) == 255) { free(occ); return -1; }
        while (dist(b, pos[g->q0], pos[g->q1]) > 1) {
            /* one step along a coupler that brings one of the two qubits closer to the other, whichever leaves the
             * gates that follow closest (the SWAPs run in every shot, even for a conditioned gate) */
            int from = -1, to = -1, save[64];
            double bc = 0;
            for (int side = 0; side < 2; side++) {
                int mv = side ? g->q1 : g->q0, p = pos[mv], o = pos[side ? g->q0 : g->q1];
                for (int k = 0; k < b->deg[p]; k++) {
                    int x = b->adj[p][k], there = occ[x];
                    if (dist(b, x, o) >= dist(b, p, o)) continue;
                    memcpy(save, pos, sizeof(int) * (size_t)n);
                    save[mv] = x;
                    if (there >= 0) save[there] = p;
                    double cost = ahead(b, c, i, save) + (there < 0 ? 0 : 0.5) + b->edge[p][k];
                    if (from < 0 || cost < bc) { bc = cost; from = p; to = x; }
                }
            }
            int la = occ[from], lb = occ[to];
            if (lb < 0) {                                      /* a move into |0>: two CX */
                qc_add(r, G_CX, from, to, 0); qc_add(r, G_CX, to, from, 0);
            } else {
                /* a SWAP as three CX; the first in the direction of the last two-qubit gate on these qubits, so
                 * that the two cancel when that gate was a CX */
                int x = from, y = to;
                for (int j = r->n - 1; j >= 0; j--) {
                    const qgate *h = &r->g[j];
                    if (!(touches(h, from) || touches(h, to))) continue;
                    if (h->kind == G_CX && !h->cond && ((h->q0 == from && h->q1 == to) || (h->q0 == to && h->q1 == from))) {
                        x = h->q0;
                        y = h->q1;
                    }
                    break;
                }
                qc_add(r, G_CX, x, y, 0); qc_add(r, G_CX, y, x, 0); qc_add(r, G_CX, x, y, 0);
            }
            occ[from] = lb; occ[to] = la; pos[la] = to;
            if (lb >= 0) pos[lb] = from;
        }
        qc_add_if(r, g->kind, pos[g->q0], pos[g->q1], 0, g->cond);
    }
    for (int q = 0; q < n; q++) final[q] = pos[q];
    if (!c->clbits) for (int q = 0; q < n; q++) *errs += b->ro[pos[q]];
    free(occ);
    cancel_pairs(r);
    qc_resynth(r);                                             /* two-qubit blocks with the fewest CZ */
    int twoq = 0;
    for (int i = 0; i < r->n; i++) twoq += two_q(&r->g[i]);
    for (int i = 0; i < r->n; i++)
        if (two_q(&r->g[i])) *errs += edge_err(b, r->g[i].q0, r->g[i].q1);
    return twoq;
}

/* an order of the qubits along the chain that puts qubits which interact next to each other: grown from qubit s at
 * both ends, each time adding the qubit with the most two-qubit gates with an end qubit */
static void grow_order(int n, int (*w)[64], int s, int *start)
{
    int seq[128], lo = 64, hi = 64;
    char used[64] = {0};
    seq[lo] = s;
    used[s] = 1;
    for (int k = 1; k < n; k++) {
        int bu = -1, bend = 1, bw = -1;
        for (int end = 0; end < 2; end++) {
            int e = seq[end ? hi : lo];
            for (int u = 0; u < n; u++) {
                if (used[u]) continue;
                int wt = w[e][u] * 1000;
                for (int v = 0; v < n && wt == 0; v++) if (used[v]) wt += w[v][u];   /* else: ties to the rest */
                if (wt > bw) { bw = wt; bu = u; bend = end; }
            }
        }
        used[bu] = 1;
        if (bend) seq[++hi] = bu; else seq[--lo] = bu;
    }
    for (int i = lo; i <= hi; i++) start[seq[i]] = i - lo;
}

/* a placement on the lattice grown from physical qubit seed: the qubit with the most gates first, then each time the
 * unplaced qubit with the most gates with those placed, on the free qubit with the lowest sum of gates x distance
 * to them (then the lowest errors); 0 when there is no room */
static int grow_lattice(const qibm *b, int n, int (*w)[64], int seed, int *start)
{
    char placed[64] = {0}, *busy = calloc((size_t)b->nq, 1);
    int first = 0, tw[64] = {0};
    for (int u = 0; u < n; u++) { for (int v = 0; v < n; v++) tw[u] += w[u][v]; if (tw[u] > tw[first]) first = u; }
    start[first] = seed; placed[first] = 1; busy[seed] = 1;
    for (int k = 1; k < n; k++) {
        int u = -1, uw = -1;
        for (int x = 0; x < n; x++) {
            if (placed[x]) continue;
            int wt = 0;
            for (int v = 0; v < n; v++) if (placed[v]) wt += w[x][v];
            wt = wt * 1000 + tw[x];
            if (wt > uw) { uw = wt; u = x; }
        }
        int bp = -1;
        double bcost = 0;
        for (int p = 0; p < b->nq; p++) {
            if (busy[p] || !b->deg[p]) continue;
            double cost = 0;
            int reach = 1;
            for (int v = 0; v < n && reach; v++) {
                if (!placed[v]) continue;
                int d = dist(b, p, start[v]);
                if (d == 255) reach = 0;
                cost += (w[u][v] ? w[u][v] * 100.0 : 1.0) * d;       /* near its partners, then near the rest */
            }
            if (!reach) continue;
            cost += b->ro[p];
            if (bp < 0 || cost < bcost) { bcost = cost; bp = p; }
        }
        if (bp < 0) { free(busy); return 0; }
        start[u] = bp; placed[u] = 1; busy[bp] = 1;
    }
    free(busy);
    return 1;
}

char *qibm_qasm(qibm *b, const qcirc *c, int *final, int *twoq)
{
    int n = c->qubits, start[64] = {0}, (*w)[64] = calloc(64, sizeof *w), interacts = 0, nsig = 0;
    int *sig = malloc(sizeof(int) * (size_t)(c->n + 1) * 2);
    for (int i = 0; i < c->n; i++)
        if (two_q(&c->g[i])) {
            w[c->g[i].q0][c->g[i].q1]++; w[c->g[i].q1][c->g[i].q0]++; interacts = 1;
            sig[nsig++] = c->g[i].q0 * 64 + c->g[i].q1;
        }
    sig[nsig++] = n;
    for (int q = 0; q < n; q++) start[q] = b->chain[q];      /* the chain, in the order given */
    qcirc r = {0};
    double berr = 0;
    int best = route(b, c, start, &r, final, &berr), best_start[64], improved = 0;
    memcpy(best_start, start, sizeof start);
#define TRY(st) do { qcirc t_; double e_; int f_[64], k_ = route(b, c, st, &t_, f_, &e_);                           \
        if (k_ >= 0 && (best < 0 || k_ < best || (k_ == best && e_ < berr - 1e-12))) {                              \
            best = k_; berr = e_; memcpy(best_start, st, sizeof(int) * 64); qc_free(&r); r = t_;                     \
            memcpy(final, f_, sizeof(int) * (size_t)n); improved = 1; }                                              \
        else qc_free(&t_); } while (0)
    int same = interacts && b->sig && b->nsig == nsig && !memcmp(b->sig, sig, sizeof(int) * (size_t)nsig);
    if (same) {                                                /* the placement found for these gates before */
        memcpy(start, b->cached, sizeof start);
        TRY(start);
    } else if (interacts) {
        int order[64];
        /* on the chain */
        if (n <= EXHAUSTIVE_PLACEMENT) {                       /* every order: at most 6! = 720 routings */
            int perm[64], cnt[64] = {0}, i = 1;
            for (int q = 0; q < n; q++) perm[q] = q;
            while (i < n) {                                    /* Heap's algorithm */
                if (cnt[i] < i) {
                    int j = i % 2 ? cnt[i] : 0, t = perm[j];
                    perm[j] = perm[i]; perm[i] = t;
                    for (int q = 0; q < n; q++) start[q] = b->chain[perm[q]];
                    TRY(start);
                    cnt[i]++;
                    i = 1;
                } else cnt[i++] = 0;
            }
        } else
            for (int s = 0; s < n; s++) {                      /* orders grown from each qubit */
                grow_order(n, w, s, order);
                for (int q = 0; q < n; q++) start[q] = b->chain[order[q]];
                TRY(start);
            }
        /* on the lattice, from the SEEDS qubits with the lowest readout and coupler errors; each placement then
         * routed forwards and back (SABRE's placement): the two-qubit gates in reverse from where the circuit ends
         * give a placement that suits the circuit's start */
        qcirc rev = {0};
        rev.qubits = n;
        for (int i = c->n - 1; i >= 0; i--)
            if (two_q(&c->g[i])) qc_add(&rev, G_CZ, c->g[i].q0, c->g[i].q1, 0);
        double *score = malloc(sizeof(double) * (size_t)b->nq);
        char *taken = calloc((size_t)b->nq, 1);
        for (int p = 0; p < b->nq; p++) {
            score[p] = b->ro[p];
            for (int k = 0; k < b->deg[p]; k++) score[p] += b->edge[p][k] / b->deg[p];
            if (!b->deg[p]) score[p] = 1e9;
        }
        for (int k = 0; k < SEEDS; k++) {
            int p = -1;
            for (int x = 0; x < b->nq; x++) if (!taken[x] && (p < 0 || score[x] < score[p])) p = x;
            if (p < 0 || score[p] >= 1e9) break;
            taken[p] = 1;
            if (!grow_lattice(b, n, w, p, start)) continue;
            TRY(start);
            for (int pass = 0; pass < FORWARD_BACK; pass++) {
                int mid[64];
                double e;
                qcirc t;
                if (route(b, c, start, &t, mid, &e) < 0) break;
                qc_free(&t);
                if (route(b, &rev, mid, &t, start, &e) < 0) break;
                qc_free(&t);
                TRY(start);
            }
        }
        free(score);
        qc_free(&rev);
        /* improve the best: exchange two qubits, or move one to a free neighbour of where it is */
        for (int round = 0, again = 1; again && best > 0 && round < 20; round++) {
            again = 0;
            for (int i = 0; i < n; i++) {
                for (int j = i + 1; j < n; j++) {
                    memcpy(start, best_start, sizeof start);
                    int t = start[i]; start[i] = start[j]; start[j] = t;
                    improved = 0;
                    TRY(start);
                    again |= improved;
                }
                memset(taken, 0, (size_t)b->nq);
                for (int q = 0; q < n; q++) taken[best_start[q]] = 1;
                int p = best_start[i];
                for (int k = 0; k < b->deg[p]; k++) {
                    if (taken[b->adj[p][k]]) continue;
                    memcpy(start, best_start, sizeof start);
                    start[i] = b->adj[p][k];
                    improved = 0;
                    TRY(start);
                    again |= improved;
                }
            }
        }
        free(taken);
        free(b->sig);
        b->sig = sig; sig = NULL;
        b->nsig = nsig;
        memcpy(b->cached, best_start, sizeof b->cached);
    }
#undef TRY
    free(sig);
    free(w);
    qbuf o = {0};
    qb_printf(&o, "OPENQASM 3.0;\ninclude \"stdgates.inc\";\nbit[%d] c;\n", c->clbits ? c->clbits : n);
    mat *m = malloc(sizeof *m * (size_t)b->nq);
    char *pending = calloc((size_t)b->nq, 1);
    const mat id = {{{1, 0}, {0, 0}, {0, 0}, {1, 0}}};
    for (int q = 0; q < b->nq; q++) m[q] = id;
    *twoq = 0;
#define APPLY(p, k, a) (m[p] = mmul(gate_matrix(k, a), m[p]), pending[p] = 1)
#define FLUSH(p) do { if (pending[p]) emit_1q(&o, m[p], p); m[p] = id; pending[p] = 0; } while (0)
    for (int i = 0; i < r.n; i++) {
        const qgate *g = &r.g[i];
        if (g->kind == G_PARITY) {                     /* classical, in the shot: OpenQASM 3's bit XOR */
            int nb = g->cond ? (int)QARM_COND_N(g->cond) : 0, lo = (int)QARM_COND_LO(g->cond), v = (int)QARM_COND_V(g->cond);
            for (int j = 0; j < nb; j++) qb_printf(&o, "if (c[%d] == %s) { ", lo + j, (v >> j) & 1 ? "true" : "false");
            qb_printf(&o, "c[%d] =", g->q0);
            const char *sep = " ";
            for (int k = 0; k < 64; k++)
                if (g->mask >> k & 1) { qb_printf(&o, "%sc[%d]", sep, k); sep = " ^ "; }
            qb_printf(&o, ";");
            for (int j = 0; j < nb; j++) qb_printf(&o, " }");
            qb_printf(&o, "\n");
            continue;
        }
        if (g->kind == G_MEASURE || g->kind == G_RESET || g->cond) {
            /* a dynamic operation (QDCIRC): the pending 1-qubit gates first, then the operation inside nested ifs on
             * its condition's bits (OpenQASM 3's if on single bits; IBM's dynamic circuits) */
            int two = g->kind == G_CX || g->kind == G_CZ;
            FLUSH(g->q0);
            if (two) FLUSH(g->q1);
            int nb = g->cond ? (int)QARM_COND_N(g->cond) : 0, lo = (int)QARM_COND_LO(g->cond), v = (int)QARM_COND_V(g->cond);
            for (int j = 0; j < nb; j++) qb_printf(&o, "if (c[%d] == %s) { ", lo + j, (v >> j) & 1 ? "true" : "false");
            if (g->kind == G_MEASURE) qb_printf(&o, "c[%d] = measure $%d;", g->q1, g->q0);
            else if (g->kind == G_RESET) qb_printf(&o, "reset $%d;", g->q0);
            else if (two) {
                if (g->kind == G_CX) emit_1q(&o, gate_matrix(G_H, 0), g->q1);
                qb_printf(&o, "cz $%d, $%d;", g->q0, g->q1);
                if (g->kind == G_CX) emit_1q(&o, gate_matrix(G_H, 0), g->q1);
                ++*twoq;
            } else
                emit_1q(&o, gate_matrix(g->kind, g->a), g->q0);
            for (int j = 0; j < nb; j++) qb_printf(&o, " }");
            qb_printf(&o, "\n");
            continue;
        }
        if (g->kind == G_CX || g->kind == G_CZ) {
            if (g->kind == G_CX) APPLY(g->q1, G_H, 0);
            FLUSH(g->q0);
            FLUSH(g->q1);
            qb_printf(&o, "cz $%d, $%d;\n", g->q0, g->q1);
            ++*twoq;
            if (g->kind == G_CX) APPLY(g->q1, G_H, 0);
        } else
            APPLY(g->q0, g->kind, g->a);
    }
    for (int p = 0; p < b->nq; p++) FLUSH(p);
    if (!c->clbits)
        for (int q = 0; q < n; q++) qb_printf(&o, "c[%d] = measure $%d;\n", q, final[q]);
#undef APPLY
#undef FLUSH
    free(m);
    free(pending);
    qc_free(&r);
    return o.s;
}

char *qibm_cal_qasm(const qibm *b, const int *phys, int count, int ones)
{
    (void)b;
    qbuf o = {0};
    qb_printf(&o, "OPENQASM 3.0;\ninclude \"stdgates.inc\";\nbit[%d] c;\n", count);
    for (int i = 0; ones && i < count; i++) qb_printf(&o, "x $%d;\n", phys[i]);
    for (int i = 0; i < count; i++) qb_printf(&o, "c[%d] = measure $%d;\n", i, phys[i]);
    return o.s;
}

int qibm_submit(qibm *b, char **qasm, int count, int shots, char *job_id, size_t idlen, char *err, size_t errlen)
{
    qbuf body = {0};
    qb_add(&body, "{\"program_id\": \"sampler\", \"backend\": ");
    qb_json_str(&body, b->dev);
    if (b->session[0]) { qb_add(&body, ", \"session_id\": "); qb_json_str(&body, b->session); }
    qb_add(&body, ", \"params\": {\"version\": 2, \"options\": {}, \"pubs\": [");
    for (int i = 0; i < count; i++) {
        qb_add(&body, i ? ", [" : "[");
        qb_json_str(&body, qasm[i]);
        qb_printf(&body, ", null, %d]", shots);
    }
    qb_add(&body, "]}}");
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
    const qj *res = qj_get(v, "results");
    int shots = -1;
    if (qj_len(res) != count) snprintf(err, errlen, "%d results for %d circuits", qj_len(res), count);
    else
        for (int i = 0; i < count; i++) {
            const qj *smp = qj_path(qj_at(res, i), "data.c.samples");
            int ns = qj_len(smp);
            if (!smp || (shots >= 0 && ns != shots)) {
                snprintf(err, errlen, "result %d: no data.c.samples", i);
                shots = -1;
                break;
            }
            shots = ns;
            samples[i] = malloc(sizeof **samples * (size_t)(ns ? ns : 1));
            for (int s = 0; s < ns; s++) samples[i][s] = strtoull(qj_str(qj_at(smp, s), "0"), NULL, 16);
        }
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
