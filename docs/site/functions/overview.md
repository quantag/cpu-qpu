# QNative functions

The QNative functions put quantum computing into the tools people already work in: a spreadsheet, a database, a
web page. They are the same functions everywhere. There is one implementation of them, the **core**, and each
platform has a small adapter to it.

```
=QCOUNTS("h 0; cx 0 1", 1000)                     Excel
SELECT * FROM qcounts('h 0; cx 0 1', 1000);       PostgreSQL
q.QCOUNTS("h 0; cx 0 1", 1000)                    JavaScript
```

Each of the three lines runs the same circuit 1000 times and gives each outcome with its count.

## The functions

| function | what it does |
| --- | --- |
| [`QRAND([rows], [columns], [backend])`](qrand.md) | random numbers from 0 to 1 |
| [`QCOUNTS(circuit, [shots], [backend], [outcomes])`](qcounts.md) | runs a circuit and measures every qubit: each outcome and its count |
| [`QENERGY(hamiltonian, ansatz, parameters, [shots], [backend])`](qenergy.md) | the energy of a Hamiltonian in the state a circuit prepares |
| [`QVQE(hamiltonian, ansatz, [start], [backend], [iterations])`](qvqe.md) | the lowest energy and the parameters that give it (VQE) |
| [`QEVOLVE(hamiltonian, observable, times, [initial], [accuracy], [backend])`](qevolve.md) | time evolution: the value of an observable at each time |
| [`QAOA(cost, [layers], [shots], [backend], [iterations])`](qaoa.md) | looks for the bits that make a cost small (QAOA): optimization over yes-or-no choices |
| [`QNATIVE([backend])`](qnative.md) | what is loaded: the versions, the backend, the configuration file |

Arguments in brackets can be left out. Circuits, Hamiltonians, ansätze and costs are written in one small
language, which is the same on every platform: [Circuits and Hamiltonians](language.md).

Each function's page has its arguments, its defaults, its result, and the call on each platform.

## One core, several platforms

```
  Excel formula            SQL query               JavaScript call
  =QCOUNTS(...)            qcounts(...)            q.QCOUNTS(...)
        |                       |                        |
  Excel adapter         PostgreSQL adapter       JavaScript adapter
  bindings/excel         bindings/postgres          bindings/js
        |                       |                        |
        +-----------------------+------------------------+
                                |
                     the core: bindings/core
        names, arguments, defaults, limits, the language, messages
                                |
                    libqarm, the QISA runtime
               exact  ·  simulator  ·  ibm  ·  qdmi
```

**The core** (`bindings/core/qnative_core.c`) is where the functions are. It has their names, their arguments and
the order of the arguments, the defaults, the limits, the language of circuits and Hamiltonians, and the text of
every error. It calls [libqarm](../runtimes/libqarm.md), which computes on this computer or sends the work to a
quantum computer.

**An adapter** does three things. It turns the platform's values (cells, SQL values, JavaScript values) into the
core's values. It calls the core. It turns the result into what the platform returns: cells, rows or arrays. An
adapter has a few hundred lines and no quantum code.

| platform | what you install | its page |
| --- | --- | --- |
| Excel | the add-in `qnative.xll` | [Excel add-in](../runtimes/excel.md) |
| PostgreSQL | the extension `qnative` | [PostgreSQL extension](../runtimes/postgres.md) |
| JavaScript | the module `libqarm.wasm`, for browsers and Node.js | [WebAssembly](../runtimes/webassembly.md) |

The [Android library](../runtimes/android.md) and the [iOS library](../runtimes/ios.md) have the core in them
too. They have no syntax of their own: an app calls the functions in C, as in [Another platform](#another-platform)
below.

Two things follow from this design:

- **A call computes the same thing on every platform.** An energy from Excel, from SQL and from JavaScript is the
  same number. The tests compare them.
- **A function added to the core is a function on every platform.** Each adapter needs only a few lines for it:
  the ones that register it and give its result the platform's shape.

## What differs between platforms

Only what the platform itself has, never what a function computes.

| | Excel | PostgreSQL | JavaScript |
| --- | --- | --- | --- |
| a call | `=QCOUNTS(...)` | `SELECT * FROM qcounts(...)` | `q.QCOUNTS(...)` |
| a circuit or a Hamiltonian | text, or a range of cells | text | text, or an array of rows |
| a list of numbers | a range of cells | an array: `ARRAY[0, 0.5]` | an array: `[0, 0.5]` |
| an argument left out | nothing between the commas | `NULL`, or name the others: `backend => 'simulator'` | `undefined` or `null` |
| a result of several values | fills cells | rows | an array of rows |
| a call that cannot run | the cell shows `#QNATIVE!` and the reason | an SQL error with the reason | throws a `QarmError` with the reason |
| backends | all four | `exact`, `simulator`; `ibm` and `qdmi` after a superuser allows them | `exact`, `simulator` |
| settings of a quantum computer | `config.json` beside the add-in | the setting `qnative.config` | none |

On every platform, the arguments at the end of a call can simply be left off.

## Backends

Every function has a `backend` argument, which says where the call runs. When it is left out, it is `exact`.

| backend | where it runs |
| --- | --- |
| `exact` | this computer, with exact results. The default |
| `simulator` | this computer, with measurements sampled as on a device, so results have shot noise |
| `ibm` | an IBM quantum computer |
| `qdmi` | a device behind QDMI (Munich Quantum Software Stack) |

**Nothing goes to a quantum computer unless a call says `ibm` or `qdmi`.** The core does not take the backend from
the environment or from the configuration file. In PostgreSQL the setting `qnative.backend` is the backend of the
calls that name none, and it too can only name a backend that a superuser has allowed.

On `ibm` and `qdmi` each call is a job that uses your account's time on the device. `ibm` and `qdmi` read the
device and its API key from a configuration file; [Excel](../runtimes/excel.md#configuration) and
[PostgreSQL](../runtimes/postgres.md#backends-and-settings) say where each looks for it. A web page has no place
to keep an API key secret, so the JavaScript module has the two local backends only.
[Backends](../runtimes/backends.md) describes what each backend does.

## Limits

The limits are in the core, so they are the same on every platform.

| | limit |
| --- | --- |
| numbers in one `QRAND`, energies in one `QENERGY`, times in one `QEVOLVE` | 4096 |
| shots | 1 to 1,000,000 |
| qubits of a circuit on `exact` and `simulator` | 24 |
| parameters of an ansatz | 256 |
| characters of a Pauli string | 64 |
| variables of a `QAOA` cost | 20; 24 when the backend trains the angles |
| layers of a `QAOA` circuit | 32 |

## Errors

A call that cannot run says why. The reason is the core's text, so it is the same on every platform. Only the way
it is shown differs:

```
#QNATIVE! circuit: unknown gate "hh" (x y z h s sdg t tdg sx rx ry rz cx cz swap ccx)     Excel: the text of the cell
ERROR:  circuit: unknown gate "hh" (x y z h s sdg t tdg sx rx ry rz cx cz swap ccx)       PostgreSQL: an SQL error
circuit: unknown gate "hh" (x y z h s sdg t tdg sx rx ry rz cx cz swap ccx)               JavaScript: a QarmError's message
```

## Another platform

A new platform needs an adapter and nothing else. The core's interface is four calls
(`bindings/core/qnative_core.h`): `qn_init` once, then `qn_call` and `qn_free` for each call, and the table
`qn_functions[]`, from which a host registers the functions with their arguments and their help. A value is
nothing, a number or a text, and an argument is one value or a grid of them.

```c
#include <stdio.h>
#include "qnative_core.h"

int main(void)
{
    qn_init("MyHost", NULL, NULL);                       /* once: the name in QNATIVE's text, no config file */

    qn_cell circuit = {QN_TEXT, 0, "h 0; cx 0 1"}, shots = {QN_NUM, 1000, NULL};
    qn_arg a0 = {&circuit, 1, 1, 0}, a1 = {&shots, 1, 1, 0};
    const qn_arg *args[QN_MAX_ARGS] = {&a0, &a1};        /* backend and outcomes are left out */

    qn_result r;
    if (qn_call(QN_F_COUNTS, args, &r))                  /* rows of (outcome, count) */
        for (int i = 0; i < r.rows; i++) printf("%s %g\n", r.c[2 * i].text, r.c[2 * i + 1].num);
    else
        printf("failed: %s\n", r.error);
    qn_free(&r);
    return 0;
}
```

```
00 490
11 510
```

The program is built from `bindings/core/qnative_core.c` and libqarm (`runtime/libqarm`), as the adapters in
`bindings/excel` and `bindings/postgres` are.
