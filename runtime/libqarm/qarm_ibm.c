/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: IBM Quantum over its REST API (https://quantum.cloud.ibm.com/docs/api/qiskit-runtime-rest).
 *
 * The service runs only ISA circuits: the device's own gates on physically connected qubits. So the circuits are
 * transpiled here, by qarm_target.c: placed, routed, two-qubit blocks rewritten, in cz, rz and sx. Devices with the CZ gate set (Heron: Fez, Torino, Aachen, Marrakesh, Kingston).
 * HTTPS: libcurl, or on Windows the system's WinHTTP (nothing to install; -DQARM_USE_CURL selects libcurl there too).
 * Built with -DQARM_CURL_DLOPEN (Linux, macOS), libcurl is not linked: the system's is loaded when the backend is
 * first used, so a library built here runs where there is none, and says so when the ibm backend is asked for.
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
    snprintf(err, errlen, "libqarm was built without libcurl or another HTTP client (QARM_NO_CURL): no ibm backend");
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
#if defined(_WIN32) && !defined(QARM_USE_CURL)
#define QARM_WINHTTP 1
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <winhttp.h>
#ifdef _MSC_VER
#pragma comment(lib, "winhttp.lib")
#endif
#ifndef WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY
#define WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY 4
#endif
#elif defined(QARM_CURL_DLOPEN)
/* libcurl without its header and without linking it: the few functions http() calls, found in the system's library
 * at run time. The numbers are libcurl's ABI (curl/curl.h), the same since 7.x; curl_easy_setopt and
 * curl_easy_getinfo are variadic, and are called as such */
#include <dlfcn.h>
typedef void CURL;
typedef int CURLcode;
struct curl_slist;
#define CURLE_OK 0
#define CURL_GLOBAL_DEFAULT 3L
#define CURLOPT_WRITEDATA 10001
#define CURLOPT_URL 10002
#define CURLOPT_TIMEOUT 13
#define CURLOPT_POSTFIELDS 10015
#define CURLOPT_USERAGENT 10018
#define CURLOPT_HTTPHEADER 10023
#define CURLOPT_CUSTOMREQUEST 10036
#define CURLOPT_WRITEFUNCTION 20011
#define CURLINFO_RESPONSE_CODE 0x200002
static struct {
    void *lib;
    int (*global_init)(long);
    CURL *(*easy_init)(void);
    int (*easy_setopt)(CURL *, int, ...);
    int (*easy_perform)(CURL *);
    int (*easy_getinfo)(CURL *, int, ...);
    void (*easy_cleanup)(CURL *);
    const char *(*easy_strerror)(int);
    struct curl_slist *(*slist_append)(struct curl_slist *, const char *);
    void (*slist_free_all)(struct curl_slist *);
} qc;
#define curl_global_init qc.global_init
#define curl_easy_init qc.easy_init
#define curl_easy_setopt qc.easy_setopt
#define curl_easy_perform qc.easy_perform
#define curl_easy_getinfo qc.easy_getinfo
#define curl_easy_cleanup qc.easy_cleanup
#define curl_easy_strerror qc.easy_strerror
#define curl_slist_append qc.slist_append
#define curl_slist_free_all qc.slist_free_all

/* the system's libcurl, once: 1, or 0 with what to do about it. QARM_LIBCURL names another file */
static int qc_load(char *err, size_t errlen)
{
#ifdef __APPLE__
    static const char *const names[] = {"/usr/lib/libcurl.4.dylib", "libcurl.4.dylib", "libcurl.dylib"};
#else
    static const char *const names[] = {"libcurl.so.4", "libcurl-gnutls.so.4", "libcurl-nss.so.4", "libcurl.so"};
#endif
    if (qc.lib) return 1;
    const char *own = qarm_env("QARM_LIBCURL");
    void *lib = own && *own ? dlopen(own, RTLD_NOW | RTLD_LOCAL) : NULL;
    for (size_t i = 0; !lib && !(own && *own) && i < sizeof names / sizeof *names; i++) lib = dlopen(names[i], RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        snprintf(err, errlen, "the ibm backend needs libcurl, and %s was not found: install it (Debian, Ubuntu: "
                 "apt install libcurl4; Fedora: dnf install libcurl; Alpine: apk add libcurl), or name the file in "
                 "QARM_LIBCURL", own && *own ? own : names[0]);
        return 0;
    }
#define QC_SYM(field, name) (*(void **)&qc.field = dlsym(lib, name))
    if (!QC_SYM(global_init, "curl_global_init") || !QC_SYM(easy_init, "curl_easy_init") ||
        !QC_SYM(easy_setopt, "curl_easy_setopt") || !QC_SYM(easy_perform, "curl_easy_perform") ||
        !QC_SYM(easy_getinfo, "curl_easy_getinfo") || !QC_SYM(easy_cleanup, "curl_easy_cleanup") ||
        !QC_SYM(easy_strerror, "curl_easy_strerror") || !QC_SYM(slist_append, "curl_slist_append") ||
        !QC_SYM(slist_free_all, "curl_slist_free_all")) {
        snprintf(err, errlen, "the libcurl that was found lacks a function the ibm backend calls");
        dlclose(lib);
        return 0;
    }
#undef QC_SYM
    qc.lib = lib;
    return 1;
}
#else
#include <curl/curl.h>
#endif

#define API_VERSION "2026-04-15"

struct qibm {
    char apikey[1024], iam[512], crn[512], base[512], dev[128], session[128], token[8192];
    double expiry;
    qtarget t;                               /* the device as a compilation target (qarm_target.c) */
};

#ifdef QARM_WINHTTP
/* UTF-8 to a new UTF-16 string (free it) */
static wchar_t *wide(const char *s, int n)
{
    int k = MultiByteToWideChar(CP_UTF8, 0, s, n, NULL, 0);
    wchar_t *w = (wchar_t *)calloc((size_t)k + 1, sizeof *w);
    if (w) MultiByteToWideChar(CP_UTF8, 0, s, n, w, k);
    return w;
}

static void winhttp_error(const char *method, const char *url, const char *step, char *err, size_t errlen)
{
    DWORD code = GetLastError();
    char msg[256] = "";
    FormatMessageA(FORMAT_MESSAGE_FROM_HMODULE | FORMAT_MESSAGE_IGNORE_INSERTS, GetModuleHandleA("winhttp.dll"), code, 0,
                   msg, sizeof msg, NULL);
    size_t n = strlen(msg);
    while (n && (msg[n - 1] == '\n' || msg[n - 1] == '\r' || msg[n - 1] == '.')) msg[--n] = 0;
    snprintf(err, errlen, "%s %s: %s failed: WinHTTP error %lu%s%s", method, url, step, (unsigned long)code,
             n ? ": " : "", msg);
}

/* one request with WinHTTP; returns the HTTP status, or -1 (err) */
static long http(const char *method, const char *url, const char *body, const char *type, const char *auth,
                 const char *crn, qbuf *resp, char *err, size_t errlen)
{
    static HINTERNET session;
    long status = -1;
    HINTERNET con = NULL, req = NULL;
    wchar_t *wurl = wide(url, -1), *wmethod = wide(method, -1), *whost = NULL, *wpath = NULL, *whead = NULL;
    resp->n = 0;
    if (resp->s) resp->s[0] = 0;
    if (!session) {
        session = WinHttpOpen(L"libqarm/1", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY, WINHTTP_NO_PROXY_NAME,
                              WINHTTP_NO_PROXY_BYPASS, 0);
        if (!session)                         /* before Windows 8.1: the proxy of netsh winhttp */
            session = WinHttpOpen(L"libqarm/1", WINHTTP_ACCESS_TYPE_DEFAULT_PROXY, WINHTTP_NO_PROXY_NAME,
                                  WINHTTP_NO_PROXY_BYPASS, 0);
        if (!session) { winhttp_error(method, url, "WinHttpOpen", err, errlen); goto done; }
        WinHttpSetTimeouts(session, 30000, 30000, 120000, 120000);
    }
    URL_COMPONENTS u;
    memset(&u, 0, sizeof u);
    u.dwStructSize = sizeof u;
    u.dwHostNameLength = u.dwUrlPathLength = u.dwExtraInfoLength = (DWORD)-1;
    if (!wurl || !wmethod || !WinHttpCrackUrl(wurl, 0, 0, &u)) { winhttp_error(method, url, "WinHttpCrackUrl", err, errlen); goto done; }
    whost = (wchar_t *)calloc(u.dwHostNameLength + 1, sizeof *whost);
    wpath = (wchar_t *)calloc(u.dwUrlPathLength + u.dwExtraInfoLength + 2, sizeof *wpath);
    if (!whost || !wpath) { snprintf(err, errlen, "%s %s: out of memory", method, url); goto done; }
    memcpy(whost, u.lpszHostName, u.dwHostNameLength * sizeof *whost);
    if (u.dwUrlPathLength) memcpy(wpath, u.lpszUrlPath, u.dwUrlPathLength * sizeof *wpath);
    else wpath[0] = L'/';
    if (u.dwExtraInfoLength) memcpy(wpath + wcslen(wpath), u.lpszExtraInfo, u.dwExtraInfoLength * sizeof *wpath);
    con = WinHttpConnect(session, whost, u.nPort, 0);
    if (!con) { winhttp_error(method, url, "WinHttpConnect", err, errlen); goto done; }
    req = WinHttpOpenRequest(con, wmethod, wpath, NULL, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES,
                             u.nScheme == INTERNET_SCHEME_HTTPS ? WINHTTP_FLAG_SECURE : 0);
    if (!req) { winhttp_error(method, url, "WinHttpOpenRequest", err, errlen); goto done; }
    {
        qbuf h = {0};
        qb_add(&h, "Accept: application/json\r\n");
        if (type) qb_printf(&h, "Content-Type: %s\r\n", type);
        if (auth) qb_printf(&h, "Authorization: Bearer %s\r\n", auth);
        if (crn) qb_printf(&h, "Service-CRN: %s\r\nIBM-API-Version: " API_VERSION "\r\n", crn);
        whead = wide(h.s, -1);
        qb_free(&h);
    }
    DWORD len = body ? (DWORD)strlen(body) : 0;
    if (!whead || !WinHttpSendRequest(req, whead, (DWORD)-1L, body ? (LPVOID)body : WINHTTP_NO_REQUEST_DATA, len, len, 0)) {
        winhttp_error(method, url, "sending the request", err, errlen);
        goto done;
    }
    if (!WinHttpReceiveResponse(req, NULL)) { winhttp_error(method, url, "receiving the answer", err, errlen); goto done; }
    DWORD code = 0, size = sizeof code;
    if (!WinHttpQueryHeaders(req, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, WINHTTP_HEADER_NAME_BY_INDEX,
                             &code, &size, WINHTTP_NO_HEADER_INDEX)) {
        winhttp_error(method, url, "reading the status", err, errlen);
        goto done;
    }
    for (;;) {
        DWORD avail = 0, got = 0;
        if (!WinHttpQueryDataAvailable(req, &avail)) { winhttp_error(method, url, "reading the answer", err, errlen); goto done; }
        if (!avail) break;
        char chunk[16384];
        if (avail > sizeof chunk) avail = sizeof chunk;
        if (!WinHttpReadData(req, chunk, avail, &got)) { winhttp_error(method, url, "reading the answer", err, errlen); goto done; }
        if (!got) break;
        qb_addn(resp, chunk, got);
    }
    status = (long)code;
done:
    if (req) WinHttpCloseHandle(req);
    if (con) WinHttpCloseHandle(con);
    free(wurl); free(wmethod); free(whost); free(wpath); free(whead);
    if (!resp->s) qb_add(resp, "");
    return status;
}
#else
static size_t on_data(char *p, size_t size, size_t n, void *ud)
{
    qb_addn((qbuf *)ud, p, size * n);
    return size * n;
}

/* one request with libcurl; returns the HTTP status, or -1 (err) */
static long http(const char *method, const char *url, const char *body, const char *type, const char *auth,
                 const char *crn, qbuf *resp, char *err, size_t errlen)
{
    static int inited;
#ifdef QARM_CURL_DLOPEN
    if (!qc_load(err, errlen)) {
        if (!resp->s) qb_add(resp, "");
        return -1;
    }
#endif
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
#endif

/* percent-encoding of a form value: everything but RFC 3986's unreserved characters (as curl_easy_escape) */
static void qb_add_escaped(qbuf *b, const char *s)
{
    for (const unsigned char *p = (const unsigned char *)s; *p; p++) {
        if ((*p >= 'A' && *p <= 'Z') || (*p >= 'a' && *p <= 'z') || (*p >= '0' && *p <= '9') || strchr("-._~", *p))
            qb_addn(b, (const char *)p, 1);
        else
            qb_printf(b, "%%%02X", *p);
    }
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
    qbuf body = {0}, resp = {0};
    qb_add(&body, "grant_type=urn%3Aibm%3Aparams%3Aoauth%3Agrant-type%3Aapikey&apikey=");
    qb_add_escaped(&body, b->apikey);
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

/* the device's graph from IBM's configuration and calibration, then the chain */
static int choose_chain(qibm *b, const qj *conf, const qj *props, char *err, size_t errlen)
{
    qtarget *t = &b->t;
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
    return qt_finish(t, b->dev, err, errlen);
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
    if (!strncmp(key, "env:", 4)) key = qarm_env(key + 4) ? qarm_env(key + 4) : "";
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
    int nq = (int)qj_num(qj_get(conf, "n_qubits"), 0);
    const qj *basis = qj_get(conf, "basis_gates");
    int have = 0;
    for (int i = 0; i < qj_len(basis); i++) {
        const char *g = qj_str(qj_at(basis, i), "");
        have |= (!strcmp(g, "cz")) << 0 | (!strcmp(g, "rz")) << 1 | (!strcmp(g, "sx")) << 2;
    }
    if (have != 7) { snprintf(err, errlen, "%s: libqarm needs the gates cz, rz and sx (a Heron device)", b->dev); qj_free(conf); goto fail; }
    if (nq < qubits) { snprintf(err, errlen, "%d qubits, %s has %d", qubits, b->dev, nq); qj_free(conf); goto fail; }
    if (!qt_alloc(&b->t, nq, qubits)) { snprintf(err, errlen, "out of memory"); qj_free(conf); goto fail; }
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
