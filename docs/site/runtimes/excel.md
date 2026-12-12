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
=QAOA(A6:C26)                                   the bits that make a cost smallest (QAOA): a portfolio, a graph's cut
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
Quantum API key in `config.json` beside the add-in (see [Configuration](#configuration)), and any cell can use the hardware.

It is for people who work in spreadsheets and want to try quantum computing without code: teaching, demos, and
finance or engineering users who want to see what a circuit or a variational algorithm does. Every function runs on
this computer by default, and only a cell that says `ibm` or `qdmi` sends work to a quantum computer.

For people new to quantum computing there is a separate page, [Quantum in Excel](https://quantag.github.io/cpu-qpu/excel-web/):
how to use these functions with your own data, with no quantum knowledge needed.

The same functions are in SQL too, in the [PostgreSQL extension](postgres.md), and in JavaScript, in browsers and
Node.js ([WebAssembly](webassembly.md)). Excel on the web and on Mac cannot load `qnative.xll`; a second add-in
brings the functions there: [Excel on the web and on Mac](#excel-on-the-web-and-on-mac).

## Download and install

**[Download QNative for Excel (qnative-excel.zip)](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-excel.zip)**

The latest release's add-in, for 64-bit Excel on Windows (Excel 2010 or newer; Microsoft 365 is 64-bit by
default). The zip holds `qnative.xll` (the add-in), `QNative-demo.xlsx` (the demo workbook), `README.md` and
`config.example.json`; after v1.7.0 also `QNative-usecases.xlsx` ([The use-case workbook](#the-use-case-workbook)), and
after v1.8.0 the folder `algorithms` ([The algorithm workbooks](#the-algorithm-workbooks)). Earlier versions are on the [releases page](https://github.com/quantag/cpu-qpu/releases), and
you can also build the add-in yourself ([Build it](#build-it)).

1. Unzip it into a folder of your own, such as `C:\Users\you\QNative-Excel`.
2. Unblock the add-in: right-click `qnative.xll`, choose **Properties**, tick **Unblock** and press **OK**. Excel does
   not load add-ins that Windows has marked as coming from the internet.
3. In Excel, go to **File > Options > Add-ins > Manage: Excel Add-ins > Go > Browse**, and choose `qnative.xll`. The
   list then shows "QNative 1.8.0: quantum functions (Quantag)", with the release of the add-in.
4. Type `=QNATIVE()` in a cell. It shows the add-in's version.
5. Open `QNative-demo.xlsx`. Every result is computed on this computer.

`#NAME?` in a cell means Excel did not know the function when it read the formula. If the add-in was loaded after
the workbook was opened, close the workbook and open it again.

**Which version is installed.** From the release after v1.7.0 on, the add-in names its release in three places:
`=QNATIVE()` (`QNative for Excel 1.1, release 1.8.0 (...`), the Add-ins dialog, and the file's **Properties >
Details** (File version and Product version). Earlier add-ins do not; tell them apart by `=QNATIVE()`:

| `=QNATIVE()` begins with | release |
| --- | --- |
| `QNative for Excel 1.1 (` | v1.7.0: has `QAOA` |
| `QNative for Excel 1.0 (` | v1.5.0 or v1.6.0: no `QAOA` |
| `#NAME?` in the cell | the add-in is not loaded |

To replace the add-in, close Excel first: while Excel runs, `qnative.xll` is in use and cannot be overwritten.

## Excel on the web and on Mac

`qnative.xll` is native Windows code, and Excel on the web and Excel on Mac load no native add-ins. For them there is
**QNative for Excel on the web**, an Office add-in with the same functions, running libqarm compiled to WebAssembly
inside Excel's browser page. Nothing is installed on the computer and nothing is sent anywhere: the calculations run
in the browser.

**[manifest.xml](https://quantag.github.io/cpu-qpu/excel-web/manifest.xml)** is the whole add-in for Excel: it
tells Excel where the add-in's files are, on this site.

1. Download `manifest.xml` (right-click the link, **Save link as**).
2. In Excel on the web, open a workbook and go to **Home > Add-ins > More Add-ins** (in some versions **Advanced...**)
   **> My Add-ins > Upload My Add-in**, and choose `manifest.xml`.
3. The Home tab gets a **QNative** button. Its task pane says what is loaded, adds a demo sheet (a Bell pair, random
   numbers, H2's lowest energy, a graph cut with QAOA, a spin in a field), and lists the functions with an example
   of each to insert.
4. Or type a formula, the same as with `qnative.xll`: `=QCOUNTS("h 0; cx 0 1", 1000)`.

On a Mac, copy `manifest.xml` into `~/Library/Containers/com.microsoft.Excel/Data/Documents/wef` and open Excel
again; the add-in is then under **Home > Add-ins**. An organization can give it to everyone from the Microsoft 365
admin center (**Settings > Integrated apps > Upload custom apps**).

**What is the same, and what is not.**

| | `qnative.xll` | QNative for Excel on the web |
| --- | --- | --- |
| Excel | 64-bit Excel on Windows | Excel on the web, on Mac, and on Windows with Microsoft 365 |
| a formula | `=QCOUNTS("h 0; cx 0 1", 1000)` | the same: `=QCOUNTS("h 0; cx 0 1", 1000)`, so a workbook works with either |
| functions, arguments, results, messages | | the same: both are adapters of the same core |
| backends | `exact`, `simulator`, `ibm`, `qdmi` | `exact`, `simulator`; a cell that says `ibm` or `qdmi` shows the reason it cannot |
| while it calculates | Excel waits | the cell shows `#BUSY!`, and Excel goes on |
| `=QNATIVE()` | `QNative for Excel 1.1, release ...` | `QNative for Excel (JavaScript) 1.1 (...` |

The manifest names `qnative.xll` as the equivalent add-in on Windows. That is why the web add-in's functions have the
XLL's names, with no prefix (an add-in's custom functions otherwise get its name first, `QNATIVE.QCOUNTS`). Where
`qnative.xll` is installed, Excel on Windows uses it, with every backend. Microsoft documents that a workbook written with the XLL's functions, opened and
saved where both add-ins are installed, is then stored so that it also works with the web add-in on the web and on Mac.

The add-in's source is `bindings/excel-web` ([README](https://github.com/quantag/cpu-qpu/tree/main/bindings/excel-web)).
Its files are served from `https://quantag.github.io/cpu-qpu/excel-web/`; to serve them from a site of your own,
copy that folder and change the address in `manifest.xml`.

## Quick start: IBM Quantum from Excel

1. **Install the add-in** as in [Download and install](#download-and-install), and keep the folder where
   `qnative.xll` is: the settings go there.
2. **Get an API key.** On IBM Quantum Platform (quantum.cloud.ibm.com), create an API key, and copy your instance's
   CRN or name.
3. **Write it into `config.json`.** In the same folder as `qnative.xll`, copy `config.example.json` to `config.json`
   and fill in the `"ibm"` section: the key, your instance, and a device such as `ibm_fez`.

   ```json
   {
     "shots": 1024,
     "ibm": {
       "ibm_token": "your API key",
       "instance": "your instance (CRN or name)",
       "device": "ibm_fez"
     }
   }
   ```

4. **Restart Excel**, so that the add-in reads the file. `=QNATIVE("ibm")` now shows
   `backend ibm: ibm ibm_fez, quantum hardware`, and no job is sent yet.
5. **Open `QNative-demo.xlsx`**, go to the **Circuit** sheet, set **Shots** (B4) to `100`, and choose `ibm` in
   **Backend** (B3). Excel sends the circuit to IBM (two jobs: the table of gates, and the same circuit as text),
   waits for them, and fills the counts and the chart with measurements of real qubits. Next to `000` and `111` a few
   other outcomes now appear: the device's noise.

Any cell can do the same: `=QCOUNTS("h 0; cx 0 1", 100, "ibm")`. Each call is a job that uses your account's
quantum time. [Configuration](#configuration) has the details, and how to keep the key out of the file.

## The demo workbook

`QNative-demo.xlsx` shows every function, and each sheet has its inputs in yellow cells:

| sheet | what it shows |
| --- | --- |
| Start | how to load the add-in; what the backends are |
| Random | `QRAND`: one number, a die, a table of numbers |
| Circuit | `QCOUNTS`: three entangled qubits (a GHZ state), one gate per row, with a bar chart of the outcomes; add gates in the empty rows |
| Molecule | `QENERGY` and `QVQE`: the hydrogen molecule's energy against the angle of its circuit, as a chart, and its minimum, −1.137306 Ha |
| Dynamics | `QEVOLVE`: four spins after a field is switched on, the magnetization against time, as a chart |
| Portfolio | `QAOA`: three of six assets, chosen for a high return and a low risk; the cost is a table of rows (from v1.7.0 on) |

## The use-case workbook

`QNative-usecases.xlsx` answers six business questions with `QAOA`. It comes with the add-in in releases after
v1.7.0, and it is in the repository, in `examples/excel`: [download QNative-usecases.xlsx](https://github.com/quantag/cpu-qpu/raw/main/examples/excel/QNative-usecases.xlsx).

| sheet | the question | bits |
| --- | --- | --- |
| Portfolio | finance: which three of eight assets to hold, from two years of monthly returns | 8 |
| Route | logistics: the shortest round from a depot through four stops, drawn as a chart | 16 |
| Loading | logistics: ten consignments on two vans, the loads as equal as they can be | 10 |
| Depots | supply chain: which depot sites to open, so that every customer area has one, at the lowest cost | 8 |
| Timetable | planning: ten courses on two days, so that few people have two courses on one day | 10 |
| Power | energy: which units to run to meet the demand at the lowest cost | 10 |
| Recipes | how wishes become rows of a cost table: "exactly k of these", "at least one of two", "close to a target" | |

A sheet reads from left to right:

1. **The data** in yellow cells, and the settings of `QAOA`: backend, layers, shots. The data are samples,
   invented for the workbook; type your own over them.
2. **The decision**: the bits `QAOA` gives, and what they mean: the assets held with the portfolio's return and
   volatility, the round with its length, the two loads.
3. **The cost table**: rows of bit `i`, bit `j` and cost `w`, which ordinary formulas compute from the data, with
   a note on each row. This is the range the `QAOA` formula takes.
4. **Every choice with its cost**, by ordinary formulas (on Route: every order of the stops). From it the sheet
   says whether `QAOA` found the best choice.

Change a number and the cost table, the decision and the check follow. A penalty cell holds a formula that sets
it from the data; a number typed over it replaces that.

The sheets show how a question becomes a cost that a quantum computer can work on. They do not show an advantage:
problems of this size are solved faster, and with certainty, by trying every choice, which is what part 4 does.
With the sample data `QAOA` finds the best choice on every sheet. On 25 other sets of data (other returns asked
for, places, weights, costs, bookings and demands) it found the best choice for 23; for the other two, 2 and 5 of
the 1024 choices were better than its own. The Route sheet has 16 bits and takes some seconds at every change.

## The algorithm workbooks

Six workbooks teach quantum algorithms by running them: each algorithm has a sheet, and every circuit on it is
computed by the add-in. They are in the repository, in
[`examples/excel/algorithms`](https://github.com/quantag/cpu-qpu/tree/main/examples/excel/algorithms), and in
the add-in's zip after v1.8.0, in its folder `algorithms`: **[qnative-excel.zip](https://github.com/quantag/cpu-qpu/releases/latest/download/qnative-excel.zip)** (latest release).

| workbook | sheets |
| --- | --- |
| `QNative-fundamental-algorithms.xlsx` | QFT, phase estimation, Shor (15 = 3 x 5), Deutsch-Jozsa, Bernstein-Vazirani, Simon, Grover, amplitude amplification, amplitude estimation, quantum walk |
| `QNative-optimization-algorithms.xlsx` | QAOA, VQE, variational algorithms, annealing, adiabatic computing, minimum finding, interior-point methods, SDP, applications (QUBO) |
| `QNative-quantum-machine-learning.xlsx` | kernel estimation, QSVM, QKNN, clustering, VQC, QNN, QGAN, Boltzmann machine, QPCA, linear regression |
| `QNative-numerical-algorithms.xlsx` | HHL, quantum linear solvers, QSP, QSVT, quantum Monte Carlo, mean estimation, quantum counting, arithmetic, differential equations |
| `QNative-simulation-and-chemistry.xlsx` | VQE for H2's energy curve, Trotter-Suzuki, qubitization, QITE, quantum Metropolis, ADAPT-VQE, qEOM, quantum Krylov |
| `QNative-finance.xlsx` | option pricing by IQAE, Monte Carlo integration, portfolio optimization, VaR and CVaR, Bayesian inference |

A sheet reads like a lesson. The left half says what the algorithm is for and the idea in plain words, then has
the inputs (yellow), the results (green) with the classical answer beside them, things to try with what you
should see, and what to notice. The right half has the circuit, a block of gates in each row with what it does,
built from the inputs by ordinary formulas; the add-in's formula (`QCOUNTS`, `QENERGY`, `QVQE`, `QEVOLVE`, `QAOA`)
runs it. Each workbook starts with a Start sheet (the lessons and an order to read them) and ends with a Glossary.

The circuits are small enough to run on this computer (1 to 12 qubits). Their Backend cell takes `ibm` or `qdmi`
too: the same circuit then runs on a quantum computer, and the results show its noise.

## The functions

Each function has a page of its own, with its arguments, its defaults and its call on every platform:
[QNative functions](../functions/overview.md).

Arguments in brackets can be left out.

| function | result |
| --- | --- |
| `QRAND([rows], [columns], [backend])` | numbers from 0 to 1: one, or a table |
| `QCOUNTS(circuit, [shots], [backend], [outcomes])` | a table of outcome and count. With `outcomes` (cells such as `00` and `11`), the counts of those, in the same shape |
| `QENERGY(hamiltonian, ansatz, parameters, [shots], [backend])` | the energy for each row of parameters |
| `QVQE(hamiltonian, ansatz, [start], [backend], [iterations])` | one row: the lowest energy found, then its parameters |
| `QEVOLVE(hamiltonian, observable, times, [initial], [accuracy], [backend])` | the observable's value at each time |
| `QAOA(cost, [layers], [shots], [backend], [iterations])` | one row: the bits with the lowest cost found, their cost, their share of the shots, the mean cost. See [Optimization with QAOA](#optimization-with-qaoa) |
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

## Optimization with QAOA

`QAOA` looks for the bits x0, x1, … (each 0 or 1) that make a cost as small as possible: which assets to hold, on
which side of a cut each vertex of a graph goes, which items to take. It is in releases from v1.7.0 on.

**The cost** is a range with one term in each row, or text with semicolons between the rows:

| row | what it adds to the cost |
| --- | --- |
| `i` · `j` · `w` | `w` when bits `i` and `j` are both 1 |
| `i` · `w`, or `i` · `i` · `w` | `w` when bit `i` is 1 |
| a string of `I` and `Z` · its coefficient | the coefficient times +1 or −1: each `Z` stands for 1 − 2x of its bit, and the last character is bit 0 |

The first two forms are a QUBO, the third is an Ising model. Bits are numbered from 0, and `3`, `x3` and `q3` name
the same bit. Rows that name the same bits add up. Heading rows above the first term are skipped.

```
=QAOA(A6:C26)                          3 layers, 1000 shots, on this computer
=QAOA(A6:C26, 4, 2000)                 4 layers, 2000 shots
=QAOA("0 1 2; 0 -1; 1 -1")             the cost as text
```

**The result** is one row of four cells: the best bits found, as text with bit 0 last; their cost; the share of the
shots that gave them; and the mean cost of all shots.

**An example: the largest cut of a graph.** For an edge between vertices `i` and `j`, the rows `i j 2`, `i -1` and
`j -1` add −1 to the cost when the edge is cut, and nothing when it is not. For the edges 0–1, 1–2, 2–3, 3–0 and
0–2 that is `"0 1 2; 1 2 2; 2 3 2; 3 0 2; 0 2 2; 0 -3; 1 -2; 2 -3; 3 -2"`, and `QAOA` gives `0101`, −4, about
0.5 and about −3.99: vertices 0 and 2 on one side cut four of the five edges. The mirror image `1010` is as good
and comes as often.

**A constraint goes into the cost as a penalty.** "Exactly three of the assets" is `P (x0 + x1 + … − 3)²`, written
out as rows: `P (1 − 2·3)` for each bit and `2P` for each pair. The Portfolio sheet of the demo workbook is this
example, and the Recipes sheet of [the use-case workbook](#the-use-case-workbook) lists the rows of other wishes.

**How it runs.** The circuit has `layers` layers (3 when left out, up to 32), with two angles each. The angles are
found on this computer, by simulating the circuit. Then the backend prepares the trained circuit and measures it
`shots` times (1000 when left out). On `ibm` and `qdmi` a call is therefore one job. With `iterations`, the backend
trains the angles from its own measurements instead (SPSA): a job for each iteration, and three more.

**Limits.** A cost has up to 20 bits, or 24 when a backend trains it with `iterations`. The time doubles with each
bit. With 3 layers and a term for every pair of bits, 12 bits took 0.4 seconds, 16 bits 5 seconds, 18 bits half a
minute and 20 bits a little over two minutes on the machine it was tested on. Excel waits meanwhile.

**It is a heuristic.** The result is the best of the bits that were measured, not a proven minimum. Measured on
`exact` with 3 layers, against a search of every x: the true minimum for 47 of 48 costs of 6 to 12 bits; for all 34
graph cuts and random costs of 14 to 16 bits; and for 10 of 17 portfolio costs with a count constraint of 14 to 16
bits, where in the other 7 a few of the 16,000 to 65,000 choices were better. On real hardware, noise lowers the
share of good outcomes; that has not been measured here.

## Configuration

Two things decide where a function runs: the **backend argument** of the cell, and, for a quantum computer, the
**configuration file** that holds your account's settings.

### 1. The backend: in each cell

The last argument of each function says where it runs. When it is left out, it is `exact`.

| backend | where it runs | needs |
| --- | --- | --- |
| `exact` | this computer: exact results | nothing |
| `simulator` | this computer: measurements sampled, with shot noise | nothing |
| `ibm` | an IBM quantum computer | the configuration file |
| `qdmi` | a device behind QDMI (Munich Quantum Software Stack) | the configuration file |

```
=QCOUNTS("h 0; cx 0 1", 1000)                   exact, on this computer
=QCOUNTS("h 0; cx 0 1", 1000, "simulator")      sampled, on this computer
=QCOUNTS("h 0; cx 0 1", 1000, "ibm")            on IBM Quantum hardware
=QCOUNTS("h 0; cx 0 1", 1000, $B$3)             wherever cell B3 says
```

The workbook itself holds no settings, only these arguments. To switch a whole sheet, point its formulas at one
cell, as the demo workbook does: each of its sheets has a yellow **Backend** cell (B3) with a list of the four, and
every formula on the sheet refers to it.

Nothing goes to a quantum computer unless a cell says `ibm` or `qdmi`. The configuration file cannot change that:
its own `"backend"` key is ignored by the add-in.

### 2. The configuration file: beside the add-in

`ibm` and `qdmi` read their settings (an API key, the device) from a file named **`config.json` in the same folder
as `qnative.xll`**. It is not looked for beside the workbook: one file serves every workbook.

```
C:\Users\you\QNative-Excel\
    qnative.xll              the add-in, as added in Excel
    config.json              your settings: here
    config.example.json      a template
    QNative-demo.xlsx        workbooks can be anywhere
    QNative-usecases.xlsx
    algorithms\              the learning workbooks
```

To keep the file somewhere else, set the environment variable `QARM_CONFIG` to its full path (Windows: Settings >
System > About > Advanced system settings > Environment Variables) and start Excel after setting it. When
`QARM_CONFIG` is set, the file beside the add-in is not read.

**The add-in reads the file when Excel loads it.** After you create or change `config.json`, close Excel completely
and start it again.

**Check what it found** with `=QNATIVE()`, which ends with `config:` and the file's path, or `config: none`.
`=QNATIVE("ibm")` names the IBM device it will use, without sending a job.

### 3. What goes in the file

A section for each device backend, with the shots used when a function's `shots` is left out:

```json
{
  "shots": 1024,
  "ibm": {
    "ibm_token": "env:IBM_TOKEN",
    "instance": "your instance (CRN or name)",
    "device": "ibm_fez"
  },
  "qdmi": {
    "driver": "C:\\QDMI\\my_driver.dll",
    "device": "my-device",
    "hardware": true
  }
}
```

The Excel zip's `config.example.json` is this file: copy it to `config.json` and fill it in. Only the sections you use
are needed; for IBM alone, leave out `"qdmi"`. (The other tools' `config.example.json` has one `"options"` section
instead. The add-in reads that too, but then gives the same options to `ibm` and `qdmi`, so use it for one device
only.)

| key | in | meaning |
| --- | --- | --- |
| `shots` | the top | measurements per circuit when a function's `shots` is left out (default 1024). `QCOUNTS` has its own default, 1000 |
| `ibm_token` | `ibm` | your IBM Quantum API key, or `env:NAME` to read it from that environment variable |
| `instance` | `ibm` | your IBM Quantum instance: its CRN, or its name |
| `device` | `ibm` | the device, such as `ibm_fez`. It must be named, and it must have IBM's Heron gate set (`cz`, `rz`, `sx`): `ibm_aachen`, `ibm_fez`, `ibm_torino`, `ibm_marrakesh`, `ibm_kingston` |
| `driver` | `qdmi` | the QDMI driver library (`.dll`), as a full path |
| `device` | `qdmi` | the device's name, when the driver has more than one |
| `token` | `qdmi` | the device's token, or `env:NAME` |
| `hardware` | `qdmi` | `true` when the device is quantum hardware: `QNATIVE` and `QRAND` then say so |
| `readout_mitigation` | either | readout correction of energies, from calibration circuits in the same job (default `true`) |
| `poll_seconds` | either | how often a job's status is asked for (default 5) |

All keys are described in [Configuration](../reference/configuration.md).

### Keep the API key safe

The file is yours, not the workbook's, so sharing a workbook does not share the key. Do not put `config.json` in a
shared folder. To keep the key out of the file, put it in an environment variable `IBM_TOKEN` (Settings > System >
About > Advanced system settings > Environment Variables > New) and write `"ibm_token": "env:IBM_TOKEN"`; then
restart Excel.

If something is missing, a cell says what, for example `#QNATIVE! QCIRC refused: ibm: no ibm_token in config.json's
options`.

### Before you use a quantum computer from a worksheet

- **Each call is a job** on the device's queue, and it uses your account's quantum time. Start with small shot
  counts and one cell at a time.
- **Excel waits while a job runs.** A job can sit in a device's queue for minutes.
- **Each calculation sends the job again.** The functions are not volatile: Excel calls one again only when its
  inputs change, or on Ctrl+Alt+F9. To keep a device's result, copy the cells and paste them as values.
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
- **`QAOA`** turns the cost into a sum of Z terms and builds the circuit: a Hadamard gate on every qubit, then for
  each layer a rotation for every term and an X rotation on every qubit. It simulates that circuit here to train
  the angles, from four starting points, once for the mean cost and once for the mean of the best tenth of the
  outcomes, and keeps the angles whose best tenth is lowest. The backend then measures the trained circuit, and
  the cost of each outcome is computed from its bits.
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

On Windows with Visual Studio this gives the 64-bit add-in. `-DQNATIVE_RELEASE=1.8.0` builds it for a release, as
`packaging/build_windows.py --version` does: `QNATIVE()`, the Add-ins dialog and the file's version resource then
name it; without it they say nothing of a release. libqarm is linked in statically, with the C runtime and
without OpenMP, so the file needs only DLLs that are part of Windows: `kernel32`, `user32` and `winhttp`. Excel's C API
is declared in `bindings/excel/excel_capi.h`, so the Excel XLL SDK is not needed. `make_demo.py` writes the demo
workbook, `make_usecases.py` the use-case workbook and `make_algorithms.py` the algorithm workbooks (they need
openpyxl).

| file in `bindings/excel` | |
| --- | --- |
| `qnative_xll.c` | the add-in: Excel's values to the functions and back, and their registration with Excel |
| `../core/qnative_core.c` | the functions themselves, and reading circuits and tables; shared with the [PostgreSQL extension](postgres.md) |
| `excel_capi.h` | the part of Excel's C API an XLL of functions needs |
| `mock_excel.c` | a stand-in for Excel, for the tests |
| `make_demo.py` | writes `QNative-demo.xlsx` |
| `make_usecases.py` | writes `examples/excel/QNative-usecases.xlsx` |
| `make_algorithms.py`, `algorithms/` | write `examples/excel/algorithms/*.xlsx`, a module per workbook |
