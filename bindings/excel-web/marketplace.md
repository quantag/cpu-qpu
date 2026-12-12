# QNative for Excel in Microsoft Marketplace

What to enter in Partner Center for the offer (Marketplace offers > New offer > Office Add-in), publisher
**Quantag IT Solutions GmbH** (the manifest's `ProviderName`). Partner Center's form states the limits; the texts
below are written to fit the usual ones (summary up to 100 characters, description up to 4000).

## Offer setup

| Field | Value |
| --- | --- |
| Offer name | QNative |
| Manifest | `manifest.xml` (https://quantag.github.io/cpu-qpu/excel-web/manifest.xml) |
| Products | Excel |
| Categories | Productivity; Data Analytics; Education |
| Industries | Financial Services; Education |
| Pricing | Free |
| Support URL | https://quantag.github.io/cpu-qpu/excel-web/support.html |
| Privacy policy URL | https://quantag.github.io/cpu-qpu/excel-web/privacy.html |
| Terms of use / EULA | https://quantag.github.io/cpu-qpu/excel-web/terms.html |
| Logo | `icon-300.png` (the same design as the manifest's icons) |
| Search keywords | quantum computing; QAOA optimization; quantum simulator |

## Summary

Quantum computing in Excel cells: run circuits, VQE and QAOA optimization, on your device.

## Description

QNative brings quantum computing into the spreadsheet. Type a formula, and a quantum circuit runs and fills the
cells with its results, which you can chart, sort and reference like any other numbers. No code, no Python, no
account and no cloud service: every calculation is simulated on your device, inside Excel.

**Functions**

- `=QCOUNTS("h 0; cx 0 1", 1000)`: runs a circuit 1000 times and lists each outcome with its count. Two entangled qubits
  give only 00 and 11.
- `=QRAND(rows, columns)`: random numbers from 0 to 1.
- `=QENERGY(hamiltonian, ansatz, parameters)`: the energy of a Hamiltonian in the state a circuit prepares.
- `=QVQE(hamiltonian, ansatz)`: the variational quantum eigensolver: the lowest energy and the parameters that
  give it, for example the ground state of the H2 molecule.
- `=QEVOLVE(hamiltonian, observable, times)`: how an observable changes in time under a Hamiltonian.
- `=QAOA(cost)`: the quantum approximate optimization algorithm: the choice of bits that makes a cost smallest,
  for problems such as portfolio selection, graph cuts, routing and scheduling.
- `=QNATIVE()`: what is loaded.

Circuits and Hamiltonians are plain text such as "h 0; cx 0 1" or ranges with one gate or one Pauli term in each
row, so a model lives in ordinary cells and updates when you change them.

**Get started in one click.** Open QNative on the Home tab and select "Add a demo sheet": a Bell pair, random
numbers, the H2 molecule's ground-state energy, a QAOA graph cut and a spin in a magnetic field, each computed by
one formula.

**Who it is for.** Teachers and students learning quantum computing; analysts in finance, logistics and energy
who want to see what quantum optimization does with their own data; anyone preparing a demo of quantum algorithms.

**Private by design.** The add-in collects no data. Your workbook never leaves your device; the calculations run
in WebAssembly in Excel's add-in runtime.

**Same formulas everywhere.** QNative runs in Excel on the web, on Mac and on Windows, with the same formulas as
the QNative add-in for Windows desktop (`qnative.xll`), which can also send circuits to IBM Quantum hardware. It is
open source (Apache-2.0): github.com/quantag/cpu-qpu.

Results are simulations for learning, demonstration and research, not financial or professional advice.

## Notes for the reviewer (Testing instructions)

QNative adds seven worksheet functions (custom functions) and a task pane. No account, sign-in, license key or
external service is needed, and no data leaves the device.

1. Install the add-in and open a blank workbook.
2. Home tab > **QNative**: the task pane opens. Its first line shows what is loaded, for example
   "QNative for Excel (JavaScript) 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: ...".
3. Select **Add a demo sheet**. A sheet "QNative demo" is added; after a moment (cells show #BUSY! while they run)
   every result appears:
   - D6: `=QCOUNTS(B5, 1000)`: the outcomes 00 and 11 and their counts, which add up to 1000;
   - A10: `=QRAND(1, 4)`: four numbers from 0 to 1;
   - F14: `=QVQE(A14:B18, D14)`: about -1.857 and an angle; F20 adds the nuclear repulsion: about -1.137 Ha, the
     H2 ground state;
   - E24: `=QAOA(A24:C31)`: the bits 0101 or 1010 with cost -4;
   - A35: `=QEVOLVE("X 1", "Z", A34:D34)`: 1, 0.540, -0.416, -0.990 (cos 2t).
4. Each function can also be checked in an empty cell, or with the task pane's **Insert** buttons:
   - `=QNATIVE()`: the version text;
   - `=QRAND(2, 3)`: two rows of three numbers;
   - `=QCOUNTS("h 0; cx 0 1", 1000)`: 00 and 11 with counts;
   - `=QENERGY("ZZ 0.5; XI 0.2", "ry 0 p0; cx 0 1", 0.4)`: 0.5;
   - `=QVQE("ZZ 1; XI 0.5; IX 0.5", "ry 0 p0; ry 1 p1; cx 0 1")`: about -1.414 and two angles;
   - `=QEVOLVE("X 1", "Z", {0, 0.5, 1})`: 1, 0.540, -0.416;
   - `=QAOA({0,1,2; 0,0,-1; 1,1,-1})`: 10 or 01 with cost -1.
5. An invalid argument returns a readable message instead of failing: `=QCOUNTS("hh 0")` shows
   `#QNATIVE! circuit: unknown gate "hh" ...`.

The functions have no namespace prefix (`=QCOUNTS`, not `=QNATIVE.QCOUNTS`) because the manifest declares the
equivalent XLL add-in `qnative.xll`, and Excel then gives the custom functions the XLL's names. The backends `ibm`
and `qdmi`, named in the functions' help, send work to a quantum computer and need that Windows XLL add-in; in this
add-in a cell that asks for them shows `#QNATIVE! the ibm backend sends work to a quantum computer, which needs the
QNative add-in for Windows desktop (qnative.xll); here, use exact or simulator`.

## Screenshots

PNG, 1366 x 768 or larger, of the add-in in Excel: the demo sheet with the task pane open; a workbook using
`QCOUNTS` with a chart of the counts; a `QAOA` sheet. Take them in Excel on the web with this release of the add-in.
