# QNATIVE: what is loaded

The versions of what is loaded, what a backend is, and the configuration file in use. It computes nothing and
sends nothing: it is the call to make first, and the one to make when something is not as expected.

```
QNATIVE([backend])
```

## Arguments

| argument | what it is | when left out |
| --- | --- | --- |
| `backend` | the backend to describe: `exact`, `simulator`, `ibm` or `qdmi` | `exact` |

## Result

One line of text:

```
QNative for Excel 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none
```

| part | what it says |
| --- | --- |
| `QNative for Excel 1.1` | the platform, and the version of the functions. The version is the core's, so it is the same on every platform |
| `, release 1.8.0` | the QNative release the add-in was built for; only in builds for a release, and in the Excel add-in from the release after v1.7.0 on |
| `libqarm 1.0.0, QISA 1.4` | the runtime under the functions, and the instruction set it implements |
| `backend exact: ...` | the backend you asked about, and what it is |
| `config: ...` | the configuration file in use, or `none` |

With `ibm` or `qdmi` the text names the device the calls will use, such as
`backend ibm: ibm ibm_fez, quantum hardware`. No job is sent. It is the way to check a configuration file before
the first job.

## On each platform

| platform | the call | the result |
| --- | --- | --- |
| Excel | `=QNATIVE(backend)` | a cell of text |
| PostgreSQL | `SELECT qnative(backend)` | text |
| JavaScript | `q.QNATIVE(backend)` | a string |

### Excel

```
=QNATIVE()                      QNative for Excel 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none
=QNATIVE("simulator")           ...; backend simulator: measurements sampled on this computer; config: none
=QNATIVE("ibm")                 the IBM device of config.json
```

The cell shows `#NAME?` when the add-in is not loaded. `config:` ends with the path of the `config.json` that was
found beside the add-in.

### PostgreSQL

```sql
SELECT qnative();
--  QNative for PostgreSQL 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none

SELECT qnative('simulator');
SELECT qnative('ibm');           -- the IBM device, once a superuser has allowed the backend
```

When no backend is given, the text describes the one of the setting `qnative.backend`. `config:` is the file of
the setting `qnative.config`.

### JavaScript

```js
q.QNATIVE()
// QNative for JavaScript 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: exact results on this computer; config: none

q.QNATIVE("simulator")
// QNative for JavaScript 1.1 (libqarm 1.0.0, QISA 1.4); backend simulator: measurements sampled on this computer; config: none
```

The module has no configuration file and no device backends, so `config:` is always `none`.

## What can go wrong

```
backend "cloud": exact, simulator, ibm or qdmi
```
