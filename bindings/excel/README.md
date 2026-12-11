# QNative for Excel

`qnative.xll` is an Excel add-in that adds quantum computing functions to worksheet cells. The functions run on
libqarm, the QISA runtime, which is built into the add-in. It is one file. There are no macros and nothing else
to install.

```
=QRAND()                                        a random number from 0 to 1
=QCOUNTS("h 0; cx 0 1", 1000)                   a circuit run 1000 times: each outcome and its count
=QENERGY(A6:B11, D6:F8, H6:H38)                 the energy of a Hamiltonian for each set of parameters
=QVQE(A6:B11, D6:F8)                            the lowest energy and the parameters that give it
=QEVOLVE(A7:B13, D7:E10, G7:G37)                an observable at each time, evolving under a Hamiltonian
=QAOA(A6:C26)                                   the bits that make a cost smallest (QAOA)
=QNATIVE()                                      what is loaded
```

The same formulas run on an IBM quantum computer when their last argument says so: `=QCOUNTS("h 0; cx 0 1", 1000,
"ibm")`. Excel then talks to IBM Quantum's REST API itself, with no Python, Qiskit or server in between. The add-in
compiles the circuit for the device, sends the job and reads back the measurements. The documentation's
[Excel add-in](https://quantag.github.io/cpu-qpu/runtimes/excel.html) page describes the setup, and how it works.

`QNative-demo.xlsx` shows them at work: random numbers, an entangled circuit with a chart of its outcomes, the
hydrogen molecule's energy curve with its minimum found by VQE, and a chain of spins evolving in time.

[`QNative-usecases.xlsx`](../../examples/excel) answers six business questions with `QAOA`: which assets to hold, the shortest delivery
round, the loads of two vans, which depots to open, a timetable of courses, which power units to run. Each sheet has
its data in yellow cells, the cost table that ordinary formulas compute from them, the decision `QAOA` finds, and
every choice with its cost to check it against. The data are samples; the Recipes sheet shows how to write the cost
table of a problem of your own.

## Load it

Windows, 64-bit Excel (2010 or newer; Microsoft 365 is 64-bit by default).

1. [Download qnative-excel.zip](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-excel.zip) (the latest release's add-in) and unzip it, or build the add-in (below).
2. If the file was downloaded, unblock it first: right-click it, **Properties**, tick **Unblock**, **OK**. Excel
   does not load add-ins that Windows has marked as coming from the internet.
3. In Excel: **File > Options > Add-ins > Manage: Excel Add-ins > Go > Browse**, and choose `qnative.xll`.
4. Open `QNative-demo.xlsx` and press **Ctrl+Alt+F9**.

`=QNATIVE()` in any cell shows the version. `#NAME?` means the add-in is not loaded.

## The functions

Arguments in brackets can be left out.

| function | result |
|---|---|
| `QRAND([rows], [columns], [backend])` | numbers from 0 to 1; one, or a table |
| `QCOUNTS(circuit, [shots], [backend], [outcomes])` | a table of outcome and count; with `outcomes` (cells such as `00`, `11`), the counts of those, in the same shape |
| `QENERGY(hamiltonian, ansatz, parameters, [shots], [backend])` | the energy for each row of parameters |
| `QVQE(hamiltonian, ansatz, [start], [backend], [iterations])` | a row: the lowest energy found, then its parameters |
| `QEVOLVE(hamiltonian, observable, times, [initial], [accuracy], [backend])` | the observable's value at each time |
| `QAOA(cost, [layers], [shots], [backend], [iterations])` | a row: the bits with the lowest cost found, their cost, their share of the shots, the mean cost. The cost: rows `i`, `j`, `w` for w·x_i·x_j (`i`, `w` for w·x_i), or rows of a string of `I` and `Z` and its coefficient |
| `QNATIVE([backend])` | the add-in's version, and what the backend is |

A function that returns a table fills several cells. In Microsoft 365 it spills by itself. In older versions,
select the cells first and enter the formula with Ctrl+Shift+Enter.

**A circuit** is text, or a range with one gate in each row.

```
"h 0; cx 0 1; ry 1 pi/2"            or            h     0
                                                  cx    0     1
                                                  ry    1     =PI()/2
```

The gates are `x y z h s sdg t tdg sx` (a qubit), `rx ry rz` (a qubit and an angle), `cx cz swap` (two qubits) and
`ccx` (three). `cnot` and `toffoli` also work. An angle is a number or text such as `pi/2`, `-pi/4` or `2*pi`. In
text, use a decimal point. Every qubit is measured at the end. Empty rows and a heading row are skipped.

**An outcome** is written with qubit 0 last: `011` means qubits 0 and 1 gave 1.

**A Hamiltonian** (and an observable) is a range with a Pauli string and a coefficient in each row, such as `ZZ`
and `0.5`. The last character of the string is qubit 0. A single string such as `"ZIII"` also works.

**An ansatz** is a circuit whose rotations name a parameter instead of an angle:
`ry 0 p0; x 1; cx 0 1`. Its operations are `x q`, `h q`, `cx a b`, `cz a b`, `ry q p [scale]`, `rz q p [scale]`
and `rot PAULI p [scale]` (a rotation about a Pauli string).

**Parameters** for `QENERGY` are one row for each energy, with one column for each parameter. With a single
parameter the cells can have any shape, and the result has that shape.

When a call cannot run, the cell shows the reason as text: `#QNATIVE! circuit: unknown gate "hh" ...`.

## Backends

The last argument of each function names where it runs. Left out, it is `exact`.

| backend | |
|---|---|
| `exact` | exact results, computed on this computer |
| `simulator` | measurements sampled on this computer, with shot noise |
| `ibm` | an IBM quantum computer |
| `qdmi` | a device behind QDMI (Munich Quantum Software Stack) |

`ibm` and `qdmi` read their settings from **`config.json` in the same folder as `qnative.xll`** (not the
workbook's folder), or from the file that the environment variable `QARM_CONFIG` names. Copy `config.example.json`
there as `config.json` and fill in the section of your device:

```json
{
  "shots": 1024,
  "ibm": { "ibm_token": "env:IBM_TOKEN", "instance": "your instance (CRN or name)", "device": "ibm_fez" },
  "qdmi": { "driver": "C:\\QDMI\\your_driver.dll", "device": "your-device", "hardware": true }
}
```

The IBM device must be named and must have IBM's Heron gate set (`cz`, `rz`, `sx`). `env:IBM_TOKEN` reads the API
key from that environment variable; the key itself works too. The add-in reads the file when Excel loads it, so
restart Excel after a change. `=QNATIVE()` shows which file it found, and `=QNATIVE("ibm")` the device. The file's
own `"backend"` is not used: a workbook sends nothing to a quantum computer unless a cell's backend argument says
`ibm` or `qdmi`. The [Excel add-in](https://quantag.github.io/cpu-qpu/runtimes/excel.html#configuration) page has
the details.

Things to know before using a quantum computer from a worksheet:

- **Excel waits while a job runs.** A job can sit in a device's queue for minutes.
- **The functions are not volatile.** Excel calls one again only when its inputs change, or on Ctrl+Alt+F9. Each
  call sends its job again.
- **Nothing is sent while the Function Arguments or Replace dialog is open**, because Excel calls a function at
  every keystroke there.
- **`QVQE` needs its `iterations`** on `ibm` and `qdmi`, where each step of the optimizer is a job. A practical
  way is to find the parameters with `QVQE` on `exact`, then measure that one point with `QENERGY` on the device.
- **`QRAND`** on `exact` and `simulator` gives pseudo-random numbers. On `ibm` and `qdmi` each number comes from 8
  bytes measured on qubits in superposition.

On `exact` and `simulator`, a circuit has up to 24 qubits.

## Build it

```
cmake -S bindings/excel -B build/excel
cmake --build build/excel --config Release          # build\excel\Release\qnative.xll
```

On Windows with Visual Studio this gives the 64-bit add-in. libqarm is linked in statically, with the C runtime
and without OpenMP, so the file needs only DLLs that are part of Windows. Excel's C API is declared in
`excel_capi.h`, so the Excel XLL SDK is not needed.

| file | |
|---|---|
| `qnative_xll.c` | the add-in: Excel's values to the functions and back, and their registration with Excel |
| `../core/qnative_core.c` | the functions themselves, and reading circuits and tables; shared with [PostgreSQL](../postgres/README.md) |
| `excel_capi.h` | the part of Excel's C API an XLL of functions needs |
| `mock_excel.c` | a stand-in for Excel, for the tests |
| `make_demo.py` | writes `QNative-demo.xlsx` (needs openpyxl) |
| `make_usecases.py` | writes `examples/excel/QNative-usecases.xlsx` (needs openpyxl) |

## Status

`tests/test_excel_xll.py` runs the add-in on Linux, macOS and Windows under `mock_excel`, which does Excel's
part: it loads the add-in, lets it register its functions, calls them with values as Excel passes them and frees
the results. It also runs every formula of the demo workbook with the workbook's own cells. On Windows it checks
that the real `qnative.xll` exports what an XLL must and imports only Windows' own DLLs.

`tests/test_excel_usecases.py` checks the use-case workbook: `QAOA`, called through the add-in under `mock_excel`,
finds the best choice of all on each sheet's cost table, and LibreOffice, where it is installed, calculates the
workbook's ordinary formulas: the cost tables, the decisions and the checks.

The add-in has not been run in Excel itself by these tests: CI's machines have no Excel.
