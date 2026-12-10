# Excel add-in

QNative for Excel puts quantum computing into worksheet cells. The add-in, `qnative.xll`, has libqarm built into
it. A formula such as `=QCOUNTS("h 0; cx 0 1", 1000)` runs a circuit and fills the cells with outcomes and counts. A
chart over those cells is a histogram of the measurement. It is one file, with no macros and nothing else to install.

```
=QRAND()                                        a random number from 0 to 1
=QCOUNTS("h 0; cx 0 1", 1000)                   a circuit run 1000 times: each outcome and its count
=QENERGY(A6:B11, D6:F8, H6:H38)                 the energy of a Hamiltonian, for each set of parameters
=QVQE(A6:B11, D6:F8)                            the lowest energy (VQE) and the parameters that give it
=QEVOLVE(A7:B13, D7:E10, G7:G37)                an observable at each time, evolving under a Hamiltonian
=QNATIVE()                                      what is loaded
```

It is for people who work in spreadsheets and want to try quantum computing without code: teaching, demos, and
finance or engineering users who want to see what a circuit or a variational algorithm does. Every function runs on
this computer by default. A cell can also send its circuit to an IBM quantum computer or to a QDMI device.

## The demo workbook

`QNative-demo.xlsx` shows every function, and each sheet has its inputs in yellow cells:

| sheet | what it shows |
| --- | --- |
| Start | how to load the add-in; what the backends are |
| Random | `QRAND`: one number, a die, a table of numbers |
| Circuit | `QCOUNTS`: three entangled qubits (a GHZ state), one gate per row, with a bar chart of the outcomes; add gates in the empty rows |
| Molecule | `QENERGY` and `QVQE`: the hydrogen molecule's energy against the angle of its circuit, as a chart, and its minimum, −1.137306 Ha |
| Dynamics | `QEVOLVE`: four spins after a field is switched on, the magnetization against time, as a chart |

## Install

The add-in needs 64-bit Excel on Windows: Excel 2010 or newer, and Microsoft 365, which is 64-bit by default.

1. Take `qnative.xll` and `QNative-demo.xlsx` from the `excel` folder of a release's Windows zip, or build the add-in
   (below).
2. If the file was downloaded, unblock it: right-click `qnative.xll`, choose **Properties**, tick **Unblock** and press
   **OK**. Excel does not load add-ins that Windows has marked as coming from the internet.
3. In Excel, go to **File > Options > Add-ins > Manage: Excel Add-ins > Go > Browse**, and choose `qnative.xll`. The
   list then shows "QNative: quantum functions (Quantag)".
4. Type `=QNATIVE()` in a cell. It shows the add-in's version.
5. Open `QNative-demo.xlsx` and press **Ctrl+Alt+F9**.

`#NAME?` in a cell means Excel did not know the function when it read the formula. If the add-in was loaded after
the workbook was opened, close the workbook and open it again.

## The functions

Arguments in brackets can be left out.

| function | result |
| --- | --- |
| `QRAND([rows], [columns], [backend])` | numbers from 0 to 1: one, or a table |
| `QCOUNTS(circuit, [shots], [backend], [outcomes])` | a table of outcome and count. With `outcomes` (cells such as `00` and `11`), the counts of those, in the same shape |
| `QENERGY(hamiltonian, ansatz, parameters, [shots], [backend])` | the energy for each row of parameters |
| `QVQE(hamiltonian, ansatz, [start], [backend], [iterations])` | one row: the lowest energy found, then its parameters |
| `QEVOLVE(hamiltonian, observable, times, [initial], [accuracy], [backend])` | the observable's value at each time |
| `QNATIVE([backend])` | the add-in's version, and what the backend is |

A function that returns a table fills several cells. In Microsoft 365 the table spills by itself. In older versions,
select the cells first and enter the formula with **Ctrl+Shift+Enter**. An array formula is edited the same way: change
it, then press Ctrl+Shift+Enter, or Excel says "You can't change part of an array".

When a call cannot run, the cell shows the reason as text, for example
`#QNATIVE! circuit: unknown gate "hh" (x y z h s sdg t tdg sx rx ry rz cx cz swap ccx)`.

## Writing circuits and Hamiltonians

**A circuit** is text, or a range of cells with one gate in each row:

| as text | as a range |
| --- | --- |
| `"h 0; cx 0 1; ry 1 pi/2"` | `h` · `0` <br> `cx` · `0` · `1` <br> `ry` · `1` · `=PI()/2` |

| gates | operands |
| --- | --- |
| `x y z h s sdg t tdg sx` | a qubit |
| `rx ry rz` | a qubit and an angle: a number, or text such as `pi/2`, `-pi/4`, `2*pi` |
| `cx` (`cnot`), `cz`, `swap` | two qubits; for `cx` the control first |
| `ccx` (`toffoli`) | three qubits: two controls, then the target |

Qubits are numbered from 0, and every qubit is measured at the end. Empty rows and a heading row are skipped. On
`exact` and `simulator` a circuit has up to 24 qubits.

**An outcome** is written with qubit 0 last, as Qiskit writes it: `011` means qubits 0 and 1 gave 1 and qubit 2
gave 0.

**A Hamiltonian** and an observable are ranges with a Pauli string and a coefficient in each row:

| | |
| --- | --- |
| `ZZ` | `-1` |
| `XI` | `0.5` |
| `IX` | `0.5` |

The last character of a Pauli string is qubit 0, and a term of only `I` is a constant. A single string such as `"ZIII"`
also works as an observable.

**An ansatz** is a circuit whose rotations name a parameter instead of an angle, such as `ry 0 p0; x 1; cx 0 1`. Its
operations are `x q`, `h q`, `cx a b`, `cz a b`, `ry q p [scale]`, `rz q p [scale]`, and `rot PAULI p [scale]`, which is
a rotation about a Pauli string. The parameters are `p0`, `p1` and so on, and an operation's angle is the parameter
times its scale.

**Parameters** for `QENERGY` are one row for each energy, with one column for each parameter. With a single parameter
the cells can have any shape, and the result has the same shape: a column of angles gives a column of energies, ready
for a chart.

**`QVQE`** starts from `start` (zeros when left out) and minimizes the energy. On `exact` it uses L-BFGS with exact
gradients. On `simulator`, `ibm` and `qdmi` it uses SPSA, which tolerates shot noise. The result is one row: the
energy, then each parameter.

**`QEVOLVE`** starts from `initial`, a bit pattern such as `0101` (all zeros when left out). The runtime chooses the
method that keeps every value within `accuracy` of the exact one (default 0.001): exact evolution, a product formula,
or qDRIFT. See [Time evolution](../qarm/evolution.md).

## Backends

The last argument of each function says where it runs. When it is left out, it is `exact`.

| backend | |
| --- | --- |
| `exact` | exact results, computed on this computer |
| `simulator` | measurements sampled on this computer, with shot noise |
| `ibm` | an IBM quantum computer |
| `qdmi` | a device behind QDMI (Munich Quantum Software Stack) |

The demo workbook has a Backend cell on each sheet with a list of the four, so one change moves a whole sheet to
another backend.

`ibm` and `qdmi` read their settings, such as the API key and the device, from `config.json` in the folder of
`qnative.xll`, or from the file that the environment variable `QARM_CONFIG` names. `config.example.json` shows the
format; see [Configuration](../reference/configuration.md). The file's own `"backend"` is not used, so a workbook sends
nothing to a quantum computer unless a cell's backend argument says `ibm` or `qdmi`.

Before you use a quantum computer from a worksheet:

- **Excel waits while a job runs.** A job can sit in a device's queue for minutes.
- **Each calculation sends the job again.** The functions are not volatile: Excel calls one again only when its
  inputs change, or on Ctrl+Alt+F9.
- **Nothing is sent while the Function Arguments or Replace dialog is open.** Excel calls a function at every
  keystroke there.
- **`QVQE` needs `iterations` on `ibm` and `qdmi`**, because each step of its optimizer is a job. A practical way is
  to find the parameters with `QVQE` on `exact`, then measure that one point with `QENERGY` on the device.
- **`QRAND`** gives pseudo-random numbers on `exact` and `simulator`. On `ibm` and `qdmi` each number comes from 8
  bytes measured on qubits in superposition.

## Build it

```
cmake -S bindings/excel -B build/excel
cmake --build build/excel --config Release          # build\excel\Release\qnative.xll
```

On Windows with Visual Studio this gives the 64-bit add-in. libqarm is linked in statically, with the C runtime and
without OpenMP, so the file needs only DLLs that are part of Windows: `kernel32`, `user32` and `winhttp`. Excel's C API
is declared in `bindings/excel/excel_capi.h`, so the Excel XLL SDK is not needed. `make_demo.py` writes the demo
workbook (it needs openpyxl).

| file in `bindings/excel` | |
| --- | --- |
| `qnative_xll.c` | the add-in: the worksheet functions, and reading circuits and tables from cells |
| `excel_capi.h` | the part of Excel's C API an XLL of functions needs |
| `mock_excel.c` | a stand-in for Excel, for the tests |
| `make_demo.py` | writes `QNative-demo.xlsx` |

## How it is tested

CI's machines have no Excel. `tests/test_excel_xll.py` runs the add-in on Linux, macOS and Windows under
`mock_excel`, which does Excel's part of the C API. It loads the add-in, lets it register its functions, calls them
with values as Excel passes them (numbers, text, arrays, missing arguments), and frees the results the way Excel
does. It also runs every formula of the demo workbook with the workbook's own cells as arguments. On Windows it checks
that `qnative.xll` exports what an add-in must and imports only Windows' own DLLs.

The add-in has also been loaded in Excel for Microsoft 365 on Windows, where `=QNATIVE()` and `=QRAND()` returned
their results.
