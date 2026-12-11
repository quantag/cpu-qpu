# Circuits and Hamiltonians

The functions take circuits, Hamiltonians and ansätze written in one small language. The core reads it, so it is
the same in Excel, in SQL and in JavaScript.

```
h 0; cx 0 1; ry 1 pi/2                      a circuit: three gates
ZZ -1; XI 0.5; IX 0.5                       a Hamiltonian: three terms
ry 0 p0; ry 1 p1; cx 0 1                    an ansatz: a circuit with two parameters
0 1 2; 0 -1; 1 -1                           a cost: 2 x0 x1 - x0 - x1
```

## Statements

A circuit is a list of **statements**, one for each gate. A Hamiltonian has one statement for each term.

- A statement is words separated by blanks or commas: `cx 0 1` and `cx, 0, 1` are the same.
- A semicolon or a new line ends a statement.
- Upper and lower case are the same: `H 0; CX 0 1` is `h 0; cx 0 1`.
- A statement has up to 6 words.

On every platform the statements can be one text. Excel and JavaScript also take them as rows, with one statement
in each row and one word in each cell:

| platform | as text | as rows |
| --- | --- | --- |
| Excel | `"h 0; cx 0 1; ry 1 pi/2"` | a range of cells, one gate in each row: `h` · `0` <br> `cx` · `0` · `1` <br> `ry` · `1` · `=PI()/2` |
| PostgreSQL | `'h 0; cx 0 1; ry 1 pi/2'` | the rows of a table, joined into text with `string_agg` |
| JavaScript | `"h 0; cx 0 1; ry 1 pi/2"` | an array of rows: `[["h", 0], ["cx", 0, 1], ["ry", 1, "pi/2"]]` |

In rows, a cell that is empty is skipped, and a cell of text can hold several words, or several statements with
semicolons between them.

In SQL, a circuit or a Hamiltonian that is kept in a table becomes text with `string_agg`:

```sql
CREATE TABLE bell (step int, gate text);
INSERT INTO bell VALUES (1, 'h 0'), (2, 'cx 0 1');
SELECT * FROM qcounts((SELECT string_agg(gate, '; ' ORDER BY step) FROM bell), 1000);
```

## Numbers, qubits and parameters

**A number** is written as usual (`0.5`, `-2`, `1e-3`), or with pi: `pi`, `-pi/2`, `2*pi`, `3*pi/4`. A cell with a
number in it, such as `=PI()/2` in Excel, is a number too.

**A qubit** is its number, from 0: `0`, `1`, `2`. It can have letters before it, so `q0` is qubit 0.

**A parameter** of an ansatz is its number with letters before it: `p0`, `p1`, or `theta0`, or `p[0]`. The bare
number `0` also names parameter 0.

## Circuits

A circuit is for [`QCOUNTS`](qcounts.md). Each statement is a gate and its operands:

| gates | operands |
| --- | --- |
| `x` `y` `z` `h` `s` `sdg` `t` `tdg` `sx` | a qubit |
| `rx` `ry` `rz` | a qubit and an angle, in radians |
| `cx` (or `cnot`), `cz`, `swap` | two qubits; for `cx` the control first |
| `ccx` (or `toffoli`) | three qubits: two controls, then the target |

- The circuit has as many qubits as its highest qubit number needs: `x 0; x 2` is a circuit of 3 qubits.
- Every qubit starts at 0, and every qubit is measured at the end.
- A row that starts with `gate`, `op` or `operation` is a heading, and is skipped.
- On `exact` and `simulator` a circuit has up to 24 qubits.

**An outcome** is the measured bits with qubit 0 last, as Qiskit writes it. After `x 0; x 2` the outcome is `101`,
and `011` would mean that qubits 0 and 1 gave 1 and qubit 2 gave 0.

## Hamiltonians and observables

A Hamiltonian is for [`QENERGY`](qenergy.md), [`QVQE`](qvqe.md) and [`QEVOLVE`](qevolve.md). It is a sum of
terms, and each statement is one term: a **Pauli string** and its **coefficient**.

```
ZZ -1; XI 0.5; IX 0.5            H = -Z1 Z0 + 0.5 X1 + 0.5 X0
```

- A Pauli string has one letter for each qubit: `I`, `X`, `Y` or `Z`. Its **last** letter is qubit 0.
- Every string of a Hamiltonian has the same length, which is its number of qubits. A string has up to 64 letters.
- The string and the coefficient can come in either order: `ZZ -1` or `-1 ZZ`.
- A string alone has the coefficient 1.
- A term of only `I` is a constant, such as a nuclear repulsion energy. The same string can come more than once;
  the terms add.
- A row with neither a Pauli string nor a number is a heading, and is skipped.

As rows, a Hamiltonian is a table of two columns:

| | |
| --- | --- |
| `ZZ` | `-1` |
| `XI` | `0.5` |
| `IX` | `0.5` |

**An observable**, for `QEVOLVE`, is written as a Hamiltonian is. Often it is a single string, such as `ZIII`: the
Z of qubit 3.

## Ansatz circuits

An ansatz is for `QENERGY` and `QVQE`. It is a circuit whose rotations name a **parameter** instead of an angle.
The functions give the parameters their values: `QENERGY` from its `parameters` argument, and `QVQE` by searching
for the ones with the lowest energy.

```
ry 0 p0; x 1; cx 0 1             one parameter, p0
ry 0 p0; ry 1 p1; cx 0 1         two parameters
```

| operation | what it is |
| --- | --- |
| `x q` | X on qubit `q` |
| `h q` | Hadamard on qubit `q` |
| `cx a b` (or `cnot`) | controlled X: control `a`, target `b` |
| `cz a b` | controlled Z |
| `ry q p [scale]` | a rotation about Y by parameter `p` times `scale` |
| `rz q p [scale]` | a rotation about Z by parameter `p` times `scale` |
| `rot PAULI p [scale]` | a rotation about a Pauli string, such as `rot XY p0`, by parameter `p` times `scale` |

- The ansatz has the qubits of the Hamiltonian it is used with. The Pauli string of a `rot` has that many letters.
- `scale` is 1 when it is left out. With it, several rotations can share one parameter at different rates:
  `rot XY p0 0.5; rot YX p0 -0.5`.
- The ansatz has as many parameters as its highest parameter number needs: with `p0` and `p1` it has 2. It has up
  to 256.
- A row that starts with `gate`, `op` or `operation` is a heading, and is skipped.
- An ansatz has fewer operations than a circuit has gates: only those in the table.

## The initial state of QEVOLVE

`QEVOLVE` starts from a basis state, written as its bits with qubit 0 last, like an outcome: `0101` is qubits 0
and 2 at 1. When it is left out, every qubit starts at 0.

## Costs

A cost is for [`QAOA`](qaoa.md). It is a function of bits x0, x1 and so on, written as a sum of terms, and `QAOA`
looks for the bits that make it small. Each statement is one term, in one of two forms.

**With the numbers of the variables**, which is the form of a QUBO:

| statement | the term |
| --- | --- |
| `i j w` | w·x_i·x_j: `0 1 2` is 2·x0·x1 |
| `i w` | w·x_i: `0 -1` is −x0. `i i w` is the same term |

A variable is its number, from 0, and it can have letters before it: `3`, `x3` and `q3` are variable 3.

**With a string of `I` and `Z`** and its coefficient, which is the form of an Ising model:

```
ZZI 0.5; IZZ 0.5                 0.5 z2 z1 + 0.5 z1 z0, where z = 1 - 2x
```

- A `Z` stands for z = 1 − 2x: it is 1 when the bit is 0, and −1 when the bit is 1. The last letter of a string is
  x0, as in a Pauli string.
- A string has only `I` and `Z`, every string of a cost has the same length, and each needs its coefficient.
- A string of only `I` is a constant.

Terms on the same variables add up. Rows without a number above the first term are headings, and are skipped.

There is no form of its own for the edges of a graph. For MaxCut, an edge between i and j with the weight w is
three statements, `i j 2w; i -w; j -w`, or one string with `Z` at i and at j and the coefficient w/2. The two costs
differ by a constant, so they have the same best x.

```
0 1 2; 0 -1; 1 -1                the edge 0-1, with the numbers of the variables
ZZ 0.5                           the same edge, as a string
```

## When something is wrong

The error names the part and says what is expected:

```
circuit: unknown gate "hh" (x y z h s sdg t tdg sx rx ry rz cx cz swap ccx)
circuit: rx takes 1 qubit and an angle
circuit: 31 qubits; the exact backend takes up to 24
hamiltonian: Pauli strings of 2 and 1 qubits
ansatz, operation 1 (ry): x q | h q | cx a b | cz a b | ry q p [scale] | rz q p [scale] | rot PAULI p [scale], on 2 qubits
```

[QNative functions](overview.md#errors) shows how each platform reports an error.
