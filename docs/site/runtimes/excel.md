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

**A real quantum computer from a cell.** The backend is the last argument of each function, so the same formula runs
on an IBM quantum computer when it says `ibm`:

```
=QCOUNTS("h 0; cx 0 1", 1000, "ibm")            a Bell pair measured on IBM hardware
=QRAND(4, 4, "ibm")                             random numbers from measured qubits
=QENERGY(A6:B11, D6:F8, -2.9184, 4000, "ibm")   H2's energy at one angle, measured on a device
```

Excel talks to IBM Quantum's REST API itself. There is no Python, no Qiskit, no Jupyter, and no server in between:
the add-in compiles the circuit for the device, sends the job and reads back the measurements. Put your IBM
Quantum API key in `config.json` beside the add-in (see [Backends](#backends)), and any cell can use the hardware.

It is for people who work in spreadsheets and want to try quantum computing without code: teaching, demos, and
finance or engineering users who want to see what a circuit or a variational algorithm does. Every function runs on
this computer by default, and only a cell that says `ibm` or `qdmi` sends work to a quantum computer.

## Download

**[Download QNative for Excel (qnative-excel.zip)](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-excel.zip)**

It is the latest release's add-in, for 64-bit Excel on Windows. The zip holds `qnative.xll` (the add-in),
`QNative-demo.xlsx` (the demo workbook), `README.md` and `config.example.json`. Earlier versions are on the
[releases page](https://github.com/quantag/cpu-qpu/releases). Then follow [Install](#install).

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

1. [Download qnative-excel.zip](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-excel.zip) and unzip it. You can also build the add-in yourself
   (see [Build it](#build-it)).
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

### IBM Quantum from Excel

1. Get an API key and the name of your instance from your IBM Quantum account.
2. Copy `config.example.json` to `config.json`, in the same folder as `qnative.xll`, and fill it in:

   ```json
   {
     "backend": "ibm",
     "shots": 1024,
     "options": {
       "ibm_token": "your IBM Quantum API key",
       "instance": "your instance (CRN or name)",
       "device": "ibm_aachen"
     }
   }
   ```

   Name the device: the add-in does not pick one for you. It needs a device with IBM's Heron gate set (`cz`, `rz`,
   `sx`), such as `ibm_aachen`, `ibm_fez`, `ibm_torino`, `ibm_marrakesh` or `ibm_kingston`. Instead of writing the
   key into the file, `"ibm_token": "env:IBM_TOKEN"` reads it from that environment variable.
3. Restart Excel, so that the add-in reads the file, and check with `=QNATIVE("ibm")`: it names the device.
4. Use `"ibm"` as the backend of a cell, or choose `ibm` in a Backend cell of the demo workbook.

Each call is one job on IBM's queue, and it uses your account's quantum time. Start with small shot counts and one
cell at a time.

### Settings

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

## How it works

**On `exact` and `simulator` no quantum computer is involved.** Your PC simulates the circuit in ordinary memory. A
quantum computer is used only when a cell says `ibm` or `qdmi`.

### Excel loads the add-in

`qnative.xll` is an ordinary Windows DLL with another extension. When it is added, Excel loads it and calls its
`xlAutoOpen` function. That function registers each worksheet function with Excel: its name, how many arguments it
takes, and the help text of each. This is why Excel knows `=QCOUNTS` from then on, and shows its arguments in the
Function Arguments dialog.

### A formula calls the add-in

For `=QCOUNTS("h 0; cx 0 1", 1000)`, Excel calls the `QCOUNTS` function inside the DLL directly. It passes the text,
the number 1000, and a "missing" marker for the backend that was left out. A range such as `A7:C11` arrives as a grid
of values.

### Cells become a circuit

The add-in reads the text or the cells and builds a gate list: H on qubit 0, then CNOT from qubit 0 to qubit 1. The
list uses the 16-byte gate layout that the QISA specification fixes, the same that a QISA program in C uses. A
Hamiltonian becomes a list of Pauli terms in the same way, and an ansatz a list of operations. Anything that does
not fit, such as an unknown gate or a missing qubit, stops here, and the cell shows the reason.

### libqarm runs it

The add-in hands the list to [libqarm](libqarm.md), the QISA runtime, which is compiled into the same DLL.

- **`exact`.** libqarm keeps the whole quantum state as a list of 2<sup>n</sup> complex numbers, the state vector:
  four for two qubits. Each gate is a small matrix applied to those numbers. H on qubit 0 makes |00⟩ an equal
  mix of |00⟩ and |01⟩, and CNOT makes that an equal mix of |00⟩ and |11⟩. The probability of each outcome is the
  squared size of its number, 50% for `00` and 50% for `11`. libqarm then draws 1000 outcomes with those
  probabilities, which is why the counts come out near 500 and 500. This is exact arithmetic on the CPU, and it is
  why a circuit has at most 24 qubits here: 2<sup>24</sup> amplitudes already take hundreds of megabytes.
- **`simulator`.** The same state vector, but energies are also estimated from sampled measurements, so they have
  the shot noise a device would give.
- **`ibm`.** libqarm compiles the circuit for the device named in `config.json`, using its own
  [device compiler](transpiler.md). It rewrites the gates into the device's own gates, places the qubits on
  physically connected ones (inserting SWAPs where needed), and merges and resynthesizes two-qubit blocks to use as
  few CZ gates as possible. It sends the result as OpenQASM 3 to IBM Quantum's REST API over HTTPS. On Windows that
  goes through WinHTTP, which is part of Windows, so nothing has to be installed, and Windows' proxy settings apply.
  libqarm then polls the job until it is done and reads back the measured bits. These are measurements of real
  qubits, with their real noise. For energies it also runs readout-calibration circuits in the same job and corrects
  the counts with them.
- **`qdmi`.** The same, through a QDMI driver to a device of the Munich Quantum Software Stack.

### The result goes back

The add-in builds the result as a table of Excel values (outcome, count) and returns it. Excel fills the cells, and
afterwards calls the add-in's `xlAutoFree12` to release the memory.

### The other functions

- **`QENERGY`** prepares the ansatz state for each set of parameters and computes the energy ⟨ψ|H|ψ⟩ from the Pauli
  terms. On `exact` that is a direct calculation. On a device the terms are grouped into a few measurement bases,
  each basis is one circuit, and all circuits of all parameter rows go in one job.
- **`QVQE`** puts that inside an optimizer. On `exact` it uses L-BFGS with exact gradients, which is how it finds
  −1.137306 Ha for H₂. On measured backends it uses SPSA, whose steps tolerate shot noise, with one job per step.
- **`QEVOLVE`** applies e<sup>−iHt</sup> to the initial state, exactly or in small steps. It picks the method and
  the step count so that every value stays within the accuracy asked for, then measures the observable.
- **`QRAND`** on `exact` and `simulator` gives ordinary pseudo-random numbers. On `ibm` it puts 8 qubits into
  superposition, measures them once per byte, and builds each number from 8 bytes.

### What it is, and what it is not

On `exact` and `simulator` the add-in is a classical simulation that gives the results a perfect quantum computer
would give: good for learning, for demos, and for checking results before using hardware. The quantum part becomes
physical with `ibm` or `qdmi`. At the sizes a worksheet uses, a device is slower and noisier than the simulation,
so this is no speed-up. What it gives is direct access: the same cells, unchanged, run on a real quantum computer
when the backend changes.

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
