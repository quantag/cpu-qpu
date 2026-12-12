/* SPDX-License-Identifier: Apache-2.0
 * Copyright 2026 Quantag IT Solutions GmbH
 *
 * libqarm: gate lists, the state vector, and small utilities. */
#if !defined(_WIN32) && !defined(_POSIX_C_SOURCE) && !defined(__APPLE__)
#define _POSIX_C_SOURCE 200809L
#endif
#include "qarm_internal.h"
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#ifdef _WIN32
#include <windows.h>
#else
#endif

void qc_add_if(qcirc *c, int kind, int q0, int q1, double a, uint32_t cond)
{
    if (c->n == c->cap) {
        c->cap = c->cap ? 2 * c->cap : 64;
        c->g = realloc(c->g, sizeof *c->g * (size_t)c->cap);
    }
    c->g[c->n++] = (qgate){kind, q0, q1, a, cond, 0, NULL, 0, 0};
}

void qc_add_parity(qcirc *c, int dst, uint64_t mask, uint32_t cond)
{
    qc_add_if(c, G_PARITY, dst, 0, 0, cond);
    c->g[c->n - 1].mask = mask;
}

void qc_add_table(qcirc *c, int kind, int x, int y, int in, int out, const uint64_t *f, uint32_t cond)
{
    qc_add_if(c, kind, x, y, 0, cond);
    qgate *g = &c->g[c->n - 1];
    g->f = f; g->in = in; g->out = out;
}

int qc_tables(const qcirc *c)
{
    int k = 0;
    for (int i = 0; i < c->n; i++) k += c->g[i].kind == G_ORACLE || c->g[i].kind == G_PHASE;
    return k;
}

void qc_add(qcirc *c, int kind, int q0, int q1, double a) { qc_add_if(c, kind, q0, q1, a, 0); }

void qc_free(qcirc *c) { free(c->g); c->g = NULL; c->n = c->cap = 0; }

int qsv_probabilities(const qcirc *c, double *p, char *err, size_t errlen)
{
    int n = c->qubits;
    if (n > 24) { snprintf(err, errlen, "%d qubits: the state vector takes up to 24", n); return -1; }
    long N = 1L << n;
    double *re = calloc((size_t)N, sizeof *re), *im = calloc((size_t)N, sizeof *im);
    if (!re || !im) { free(re); free(im); snprintf(err, errlen, "out of memory for %d qubits", n); return -1; }
    re[0] = 1;
    const double r2 = 0.70710678118654752440;
    for (int i = 0; i < c->n; i++) {
        const qgate *g = &c->g[i];
        if (g->kind == G_ORACLE || g->kind == G_PHASE) {    /* y XOR f(x) is an involution: swap each pair once */
            uint64_t mx = (1ULL << g->in) - 1;
            for (long b = 0; b < N; b++) {
                uint64_t v = g->f[((uint64_t)b >> g->q0) & mx];
                if (g->kind == G_PHASE) {
                    if (v & 1) { re[b] = -re[b]; im[b] = -im[b]; }
                    continue;
                }
                long o = (long)((uint64_t)b ^ (v << g->q1));
                if (o > b) { double t = re[b]; re[b] = re[o]; re[o] = t; t = im[b]; im[b] = im[o]; im[o] = t; }
            }
            continue;
        }
        long m0 = 1L << g->q0, m1 = 1L << g->q1;
        double cs = cos(g->a / 2), sn = sin(g->a / 2), t, u;
        for (long b = 0; b < N; b++) {
            long o = b | m0;
            switch (g->kind) {
            case G_X:
                if (b & m0) break;
                t = re[b]; re[b] = re[o]; re[o] = t;
                t = im[b]; im[b] = im[o]; im[o] = t;
                break;
            case G_H:
                if (b & m0) break;
                t = re[b]; re[b] = r2 * (t + re[o]); re[o] = r2 * (t - re[o]);
                t = im[b]; im[b] = r2 * (t + im[o]); im[o] = r2 * (t - im[o]);
                break;
            case G_S:                                   /* |1> -> i|1> */
            case G_SDG:                                 /* |1> -> -i|1> */
                if (!(b & m0)) break;
                t = re[b];
                if (g->kind == G_S) { re[b] = -im[b]; im[b] = t; } else { re[b] = im[b]; im[b] = -t; }
                break;
            case G_SX: {                                /* (1/2) [[1+i, 1-i], [1-i, 1+i]] */
                if (b & m0) break;
                double ar = re[b], ai = im[b], br = re[o], bi = im[o];
                re[b] = 0.5 * ((ar - ai) + (br + bi)); im[b] = 0.5 * ((ar + ai) + (bi - br));
                re[o] = 0.5 * ((ar + ai) + (br - bi)); im[o] = 0.5 * ((ai - ar) + (br + bi));
                break;
            }
            case G_RY:
                if (b & m0) break;
                t = re[b]; u = re[o]; re[b] = cs * t - sn * u; re[o] = sn * t + cs * u;
                t = im[b]; u = im[o]; im[b] = cs * t - sn * u; im[o] = sn * t + cs * u;
                break;
            case G_RZ: {                                /* exp(-i a Z / 2) */
                double s2 = (b & m0) ? sn : -sn;
                t = re[b]; re[b] = cs * t - s2 * im[b]; im[b] = s2 * t + cs * im[b];
                break;
            }
            case G_CX:
                if (!(b & m0) || (b & m1)) break;
                o = b | m1;
                t = re[b]; re[b] = re[o]; re[o] = t;
                t = im[b]; im[b] = im[o]; im[o] = t;
                break;
            case G_CZ:
                if ((b & m0) && (b & m1)) { re[b] = -re[b]; im[b] = -im[b]; }
                break;
            }
        }
    }
    for (long b = 0; b < N; b++) p[b] = re[b] * re[b] + im[b] * im[b];
    free(re);
    free(im);
    return 0;
}

/* ---------------------------------------------------------------- settings and reports (qarm_lib_set, ...) */
static struct { char name[64]; char *value; } settings[64];
static int nsettings;
unsigned qarm_seed_generation;

const char *qarm_env(const char *name)
{
    for (int i = 0; i < nsettings; i++)
        if (!strcmp(settings[i].name, name)) return settings[i].value;
    return getenv(name);
}

int qarm_env_set(const char *name, const char *value)
{
    int i = 0;
    while (i < nsettings && strcmp(settings[i].name, name)) i++;
    if (!value) {                                         /* back to the environment */
        if (i < nsettings) {
            free(settings[i].value);
            settings[i] = settings[--nsettings];
        }
        return 0;
    }
    if (strlen(name) >= sizeof settings[0].name) return -1;
    char *copy = malloc(strlen(value) + 1);
    if (!copy) return -1;
    strcpy(copy, value);
    if (i == nsettings) {
        if (nsettings == (int)(sizeof settings / sizeof settings[0])) { free(copy); return -1; }
        snprintf(settings[nsettings++].name, sizeof settings[0].name, "%s", name);
    } else
        free(settings[i].value);
    settings[i].value = copy;
    if (!strcmp(name, "QARM_SEED") || !strcmp(name, "QCPU_SEED")) qarm_seed_generation++;
    return 0;
}

static qarm_note_fn note_fn;
static void *note_user;
static char last_note[1024];

void qarm_note_to(qarm_note_fn fn, void *user)
{
    note_fn = fn;
    note_user = user;
}

const char *qarm_note_last(void) { return last_note; }

void qarm_note(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(last_note, sizeof last_note, fmt, ap);
    va_end(ap);
    if (note_fn) { note_fn(last_note, note_user); return; }
    const char *q = qarm_env("QARM_QUIET");
    if (q && *q && strcmp(q, "0")) return;
    fprintf(stderr, "[qarm: %s]\n", last_note);
}

double qarm_now(void)
{
#ifdef _WIN32
    return (double)GetTickCount64() / 1000.0;
#else
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + t.tv_nsec / 1e9;
#endif
}

void qarm_sleep(double seconds)
{
#ifdef _WIN32
    Sleep((DWORD)(seconds * 1000));
#else
    struct timespec t = {(time_t)seconds, (long)((seconds - (double)(time_t)seconds) * 1e9)};
    nanosleep(&t, NULL);
#endif
}
