# Quantum in Excel

<div class="hero">
<p class="lead">Learn quantum computing in a spreadsheet. With the QNative add-in, a formula such as
<code>=QCOUNTS("h 0; cx 0 1", 1000)</code> runs a quantum circuit and fills the cells with what it measured. You
change a cell, and the experiment runs again. There is no code to write and nothing to install besides the
add-in, and everything runs on your own computer.</p>
<p class="cta"><a class="btn" href="#install-the-add-in">Install the add-in</a>
<a class="btn alt" href="#lesson-1-one-qubit">Start with lesson 1</a>
<span class="ver">Excel on the web, Mac and Windows · free · Apache-2.0 · Quantag IT Solutions GmbH</span></p>
</div>

This page is a short course in nine lessons. Each lesson is a few formulas to type into an empty sheet, what
they show, and a question to try on your own. You need no physics and no programming: if you can type a formula in
Excel, you can follow it. The numbers on this page come from the add-in itself. Where a result is measured, yours
will differ a little, as a real experiment's would.

![A QAOA portfolio in Excel: the cost table on the left, the best choice of assets on the right](../images/excel-qaoa-portfolio.png)

## Install the add-in

**Excel on the web** (Microsoft 365, in any browser):

1. Download the add-in's manifest:
   [manifest.xml](https://quantag.github.io/cpu-qpu/excel-web/manifest.xml) (right-click, **Save link as**).
2. Open a workbook at [office.com](https://www.office.com) and go to **Home > Add-ins > More Add-ins** (in some
   versions **Advanced...**) **> My Add-ins > Upload My Add-in**. Choose `manifest.xml`.
3. The **Home** tab now has a **QNative** button. It opens a pane that says what is loaded, adds a demo sheet, and
   lists every function with an example to insert.

**Excel on a Mac:** copy `manifest.xml` into `~/Library/Containers/com.microsoft.Excel/Data/Documents/wef` and
open Excel again. **Excel on Windows:** the same upload works in Microsoft 365, or install the Windows add-in
`qnative.xll`, which can also run circuits on real IBM quantum computers ([Excel add-in](runtimes/excel.md)).

QNative has been submitted to Microsoft Marketplace; once it is listed there, it installs from Excel's own
**Add-ins** button with one click, and this page will say so.

**One thing to know first.** The examples are written with commas between arguments, as in English Excel. If your
Excel uses semicolons (German, French, Ukrainian and many other settings), type `;` instead:
`=QCOUNTS("h 0; cx 0 1"; 1000)`. The semicolons *inside* the quotes stay as they are.

To check that everything works, type in any cell:

```
=QNATIVE()
```

It shows a line such as `QNative for Excel (JavaScript) 1.1 (libqarm 1.0.0, QISA 1.4); backend exact: ...`.

## How a circuit is written

A quantum computer works on **qubits**. A program for it is a **circuit**: a list of **gates**, each acting on one
or two qubits. In QNative a circuit is a piece of text, one gate after another with semicolons between them:

```
h 0; cx 0 1
```

reads "a Hadamard gate on qubit 0, then a controlled-X gate from qubit 0 to qubit 1". Every qubit starts at 0,
and every qubit is measured at the end. Running the circuit many times (the **shots**) and counting what comes out
is what `QCOUNTS` does:

```
=QCOUNTS(circuit, shots)
```

It fills two columns: each **outcome** that was measured, and how many times it came. An outcome is written with
**qubit 0 last**, as most quantum software writes it: `10` means qubit 1 gave 1 and qubit 0 gave 0.

The gates used in this course:

| gate | what it does |
| --- | --- |
| `x q` | flips qubit `q`: 0 becomes 1 and 1 becomes 0 (the quantum NOT) |
| `h q` | the Hadamard gate: puts qubit `q` into an equal superposition of 0 and 1 |
| `z q` | flips the sign (the phase) of the 1 part of qubit `q`, which a measurement alone cannot see |
| `ry q angle` | turns qubit `q` by an angle, in radians: `ry 0 pi/2` |
| `cx a b` | controlled X: flips qubit `b` when qubit `a` is 1 |
| `cz a b` | controlled Z: flips the phase when both qubits are 1 |

The full list is in [Circuits and Hamiltonians](functions/language.md).

## Lesson 1: one qubit

Type these three formulas into three cells, with a few empty columns between them, since each fills a small table:

```
=QCOUNTS("x 0", 1000)
=QCOUNTS("h 0", 1000)
=QCOUNTS("h 0; h 0", 1000)
```

| formula | result | what it means |
| --- | --- | --- |
| `"x 0"` | `1` 1000 times | an ordinary bit flip: the qubit is 1 every time |
| `"h 0"` | `0` about 500 times, `1` about 500 times | a **superposition**: each shot is 0 or 1 at random, half and half |
| `"h 0; h 0"` | `0` 1000 times | a second Hadamard undoes the first |

The last line is the first surprise. If `h 0` simply made the qubit "0 or 1 at random", a second random step
would leave it random. Instead the two halves of the superposition meet again and **interfere**: the paths to 1
cancel, and the paths to 0 add up. This is what makes quantum computers different from coins.

To run a circuit again, change its number of shots (1000 to 1001) and press Enter: the counts of `h 0` change each
time, the other two never do.

**Try it:** what does `"h 0; z 0; h 0"` give? (Every shot is `1`: the `z` flips the sign of one path, and now the
paths to 0 cancel instead.)

## Lesson 2: turning a qubit by an angle

`h` and `x` are special cases of turning a qubit. `ry` turns it by any angle, and the angle sets the chance of
measuring 1: it is sin²(angle/2).

Make a small table, one row for each angle. Each row is a circuit of one gate, written in cells: the gate in C,
the qubit in D and the angle in E. Put angles in column A, from 0 to `=PI()` (for example 0, 0.5, 1, 1.5, 2, 2.5,
3 and `=PI()`), and fill these formulas down:

| | A: angle | B: share of 1s | C: gate | D: qubit | E: angle |
| --- | --- | --- | --- | --- | --- |
| 2 | 0 | `=QCOUNTS(C2:E2, 1000, , "1")/1000` | `ry` | `0` | `=A2` |
| 3 | 0.5 | `=QCOUNTS(C3:E3, 1000, , "1")/1000` | `ry` | `0` | `=A3` |
| ... | ... | ... | ... | ... | ... |

The fourth argument of `QCOUNTS`, `"1"`, asks for the count of that one outcome only, so B is the measured share
of 1s.

Add column F with `=SIN(A2/2)^2`, the probability the theory predicts, and make a chart of B and F against A. The
measured points scatter around the curve, closer with more shots: try 100 shots, then 10000.

**Why rows instead of text?** Writing `"ry 0 "&A2` would turn the number into text with your Excel's decimal
separator, and `1,5` in German Excel is read as two numbers. A circuit in cells is always read right.

**The exact value, without shots:** `=QENERGY("Z", "ry 0 p0", A2)` gives the average of Z, which is
1 − 2 × (chance of 1): `1` at angle 0, `0.5` at π/3, `0` at π/2 and `-1` at π. `QENERGY` computes it exactly
instead of sampling, so it does not change when you press F9.

## Lesson 3: entanglement

```
=QCOUNTS("h 0; cx 0 1", 1000)
```

The result is `00` about 500 times and `11` about 500 times, and never `01` or `10`. Each qubit alone is random,
but the two always agree. This is a **Bell pair**: two **entangled** qubits.

To see all four outcomes, including those that never came, ask for them by name:

```
=QCOUNTS("h 0; cx 0 1", 1000, , {"00","01","10","11"})
```

gives a row such as `502  0  0  498`.

Agreement alone could come from two coins glued together. What is quantum is that they also agree when measured
in another direction. `QENERGY` gives the average of a product of measurements:

```
=QENERGY("ZZ", "h 0; cx 0 1")     1: always equal, read as 0 or 1
=QENERGY("XX", "h 0; cx 0 1")     1: always equal, read in X too
```

Two glued coins cannot do both. Two qubits that are simply both 0 (`"x 0; x 0"`, which flips qubit 0 twice and so
does nothing) agree in Z, `ZZ` = 1, but not in X: `XX` = 0. Two independent random qubits, `"h 0; h 1"`, give
`ZZ` = 0. Only the entangled pair gives 1 for both.

**Try it:** three entangled qubits. `"h 0; cx 0 1; cx 1 2"` gives only `000` and `111` (a GHZ state).

## Lesson 4: circuits in cells

Longer circuits are easier to read as a table, one gate per row:

| | A | B | C |
| --- | --- | --- | --- |
| 1 | gate | qubit | qubit |
| 2 | h | 0 | |
| 3 | cx | 0 | 1 |
| 4 | cx | 1 | 2 |

```
=QCOUNTS(A1:C4, 1000)
```

A row that starts with `gate` is a heading and is skipped; an empty cell is skipped too. Change a cell, and the
result follows. This is how the demo sheets are built.

## Lesson 5: searching with Grover's algorithm

Four boxes, labelled `00`, `01`, `10` and `11`, and one of them holds a prize. A classical search opens boxes until
it finds it: on average more than two tries. Grover's algorithm finds it with one query. This circuit looks for
`11`:

```
=QCOUNTS("h 0; h 1; cz 0 1; h 0; h 1; x 0; x 1; cz 0 1; x 0; x 1; h 0; h 1", 1000)
```

It gives `11` all 1000 times. Read the circuit in three parts:

1. `h 0; h 1`: all four boxes at once, in equal superposition.
2. `cz 0 1`: the **oracle**. It marks the box `11` by flipping its sign; nothing is measured.
3. `h 0; h 1; x 0; x 1; cz 0 1; x 0; x 1; h 0; h 1`: the **diffusion** step, which turns the sign flip into
   a higher chance. With four boxes, one round makes it certain.

**Try it:** to look for `10` instead, mark that box: put `x 0;` before and after the first `cz 0 1`, so the
oracle becomes `x 0; cz 0 1; x 0`. The result is `10` every time.

## Lesson 6: quantum random numbers

```
=QRAND(2, 3)
```

fills two rows of three random numbers from 0 to 1. Each comes from measured qubits. On this computer they are
simulated, and so only pseudo-random; with the Windows add-in, `=QRAND(2, 3, "ibm")` measures real qubits on an IBM
quantum computer.

## Lesson 7: the energy of a molecule (VQE)

Chemistry is one of the problems quantum computers are expected to help with. The energy of a molecule is written
as a **Hamiltonian**: a sum of terms, each a **Pauli string** (one letter `I`, `X`, `Y` or `Z` per qubit) and a
coefficient. For the hydrogen molecule H2 at its usual bond length, two qubits are enough:

| | A: Pauli string | B: coefficient |
| --- | --- | --- |
| 1 | II | -1.0524 |
| 2 | IZ | 0.3979 |
| 3 | ZI | -0.3979 |
| 4 | ZZ | -0.0113 |
| 5 | XX | 0.1809 |

The **variational quantum eigensolver** (VQE) tries a circuit with a free angle `p0`, measures the energy, and
turns the angle until the energy is lowest. In D1 put the circuit `ry 0 p0; x 1; cx 0 1`, then:

```
=QVQE(A1:B5, D1)
```

It gives two cells: the lowest energy, about **-1.857**, and the angle that gives it, about -2.92. Add the
repulsion between the two nuclei, 0.72, and you have **-1.137 Hartree**: the ground-state energy of H2, as chemistry
textbooks give it.

To see what VQE searched, put angles from -3.14 to 3.14 in a column H and compute the energy at each:
`=QENERGY(A1:B5, D1, H1:H33)`. Chart it: the lowest point of the curve is what `QVQE` found.

![The energy of H2 against the angle of the circuit, in Excel](../images/excel-h2-energy.png)

## Lesson 8: watching a qubit move (time evolution)

A Hamiltonian also says how a quantum system changes in time. Put times in A1:E1 (0, 0.5, 1, 1.5, 2) and:

```
=QEVOLVE("X 1", "Z", A1:E1)
```

gives `1  0.540  -0.416  -0.990  -0.654`: a single spin in a field turns, and its Z value is cos(2t). With more
qubits the motion stops being simple. The demo workbook's **Dynamics** sheet has four coupled spins in a field,
and their average magnetization decays and recovers in a way no single formula predicts.

![Four spins after a field is switched on: the magnetization against time, in Excel](../images/excel-qevolve-spins.png)

## Lesson 9: optimization (QAOA)

Many business questions are choices of yes or no: which assets to hold, which depots to open, which side of a
network each computer goes on. Write each choice as a bit, and the question as a **cost** of the bits. The **quantum
approximate optimization algorithm** (QAOA) looks for the bits with the lowest cost.

A cost is a table of rows `i, j, w`: `w` is added when bits `i` and `j` are both 1 (and when `i = j`, when bit `i`
is 1). Here is "cut a square of four nodes into two groups, cutting as many edges as possible": each of the four
edges costs +2 for both ends together, and each node -2 on its own, so an edge between the two groups lowers the
cost by 2:

| | A: i | B: j | C: w |
| --- | --- | --- | --- |
| 1 | 0 | 1 | 2 |
| 2 | 1 | 2 | 2 |
| 3 | 2 | 3 | 2 |
| 4 | 0 | 3 | 2 |
| 5 | 0 | 0 | -2 |
| 6 | 1 | 1 | -2 |
| 7 | 2 | 2 | -2 |
| 8 | 3 | 3 | -2 |

```
=QAOA(A1:C8)
```

gives a row: the best bits found, `0101` or `1010`, their cost, `-4` (all four edges cut), the share of shots that
measured them, and the average cost.

The same function answers real questions in the **use-case workbook**: a portfolio of assets, a delivery route, van
loads, depot sites, a timetable and power units, each on its own sheet. QAOA is a heuristic: on problems this
small an ordinary computer finds the answer faster by trying every choice, and the workbooks show that too. What
they teach is how a business question becomes a cost that a quantum computer can work on.

## The demo workbooks

- **[QNative-demo.xlsx](https://github.com/quantag/cpu-qpu/raw/main/bindings/excel/QNative-demo.xlsx)**: random
  numbers, circuits, the H2 molecule, spin dynamics and a QAOA portfolio, with charts.
- **[QNative-usecases.xlsx](https://github.com/quantag/cpu-qpu/raw/main/examples/excel/QNative-usecases.xlsx)**:
  six business questions answered with `QAOA`, each with its data, its cost table and a check against every choice.

Open them in Excel with the add-in installed. In Excel on the web, upload them to OneDrive first. Or select
**Add a demo sheet** in the QNative pane for a short version made in your own workbook.

## On a real quantum computer

Everything above runs on your computer: the add-in simulates the qubits exactly. The Windows add-in `qnative.xll`
can also send the same formulas to IBM Quantum hardware. Add `"ibm"` as the backend argument:

```
=QCOUNTS("h 0; cx 0 1", 1000, "ibm")
```

On real hardware, noise appears: a few shots of `01` and `10` come back from the Bell pair. Seeing that noise is a
lesson of its own. How to connect an IBM Quantum account is in [Excel add-in](runtimes/excel.md#quick-start-ibm-quantum-from-excel).

## When something goes wrong

| the cell shows | what to do |
| --- | --- |
| `#NAME?` | Excel does not know the function. Check that the QNative button is on the Home tab, then reload the workbook. Type `=QCOUNTS(...)`, not `=QNATIVE.QCOUNTS(...)`. |
| `#BUSY!` | The calculation is still running; larger `QVQE` and `QAOA` problems take a few seconds. |
| `#QNATIVE!` and a reason | The arguments could not be used, and the text says why: an unknown gate, a Hamiltonian row without a coefficient, a semicolon where your Excel wants a comma. |
| `#SPILL!` | The result needs more cells than are free. Clear the cells to the right and below. |

Each function has a page of its own with all its arguments: [QNative functions](functions/overview.md). For help,
write to [sergii.salata@quantag-it.com](mailto:sergii.salata@quantag-it.com) or open an issue on
[GitHub](https://github.com/quantag/cpu-qpu/issues).
