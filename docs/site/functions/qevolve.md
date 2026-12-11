# QEVOLVE: time evolution

Time evolution under a Hamiltonian: the value of an observable at each time.

```
QEVOLVE(hamiltonian, observable, times, [initial], [accuracy], [backend])
```

The qubits start in the state `initial` and evolve under the Hamiltonian H. For each time t the function gives
⟨O(t)⟩, the expectation value of the observable O in the state at that time. It answers questions such as "how
does the magnetization of these spins change after the field is switched on?".

## Arguments

| argument | what it is | when left out |
| --- | --- | --- |
| `hamiltonian` | rows of a Pauli string and its coefficient: see [Hamiltonians](language.md#hamiltonians-and-observables) | it is needed |
| `observable` | what is measured: a Pauli string such as `ZIII`, or rows as for the Hamiltonian, on the same qubits | it is needed |
| `times` | the times: 1 to 4096 of them | it is needed |
| `initial` | the state at time 0, as bits such as `0101`, with qubit 0 last | every qubit at 0 |
| `accuracy` | the largest error allowed in each value: a number above 0 | 0.001 |
| `backend` | where it runs: `exact`, `simulator`, `ibm` or `qdmi` | `exact` |

## Result

The value of the observable at each of the `times`.

- Time is in the units of the Hamiltonian, with ħ = 1: under `X 1`, the Z of a qubit that starts at 0 is cos 2t.
- The times need not be in order, nor evenly spaced. Each value is for its own time, from time 0.
- The runtime chooses the method that keeps every value within `accuracy` of the exact one: exact evolution, a
  product formula, or qDRIFT. A smaller `accuracy` costs more work. [Time evolution](../qarm/evolution.md)
  describes the methods and their bounds.
- On `simulator`, `ibm` and `qdmi` the values are measured, so they also have shot noise. On a device, all the
  times of one call go in one job.

## On each platform

| platform | the call | the result |
| --- | --- | --- |
| Excel | `=QEVOLVE(hamiltonian, observable, times, initial, accuracy, backend)` | a cell for each time, in the shape of the `times` cells |
| PostgreSQL | `SELECT * FROM qevolve(hamiltonian, observable, times, initial, accuracy, backend)` | rows `(t double precision, value double precision)`, one for each time |
| JavaScript | `q.QEVOLVE(hamiltonian, observable, times, initial, accuracy, backend)` | the values, in the shape of the `times` array; a number for a single time |

### Excel

```
=QEVOLVE("X 1", "Z", A2:A12)                    one qubit: the value at each time of A2:A12, in a column beside them
=QEVOLVE(A2:B6, "IIZ", D2:D42)                  the Hamiltonian in cells; the Z of qubit 0 at 41 times
=QEVOLVE(A2:B6, "IIZ", D2:D42, "001")           starting with qubit 0 at 1
=QEVOLVE(A2:B6, "IIZ", D2:D42, , 0.00001)       to five decimal places
```

A column of times gives a column of values, ready for a chart of the value against time.

### PostgreSQL

```sql
SELECT * FROM qevolve('X 1', 'Z', ARRAY[0, 0.25, 0.5]);
--   t   |       value
-- ------+--------------------
--     0 |                  1
--  0.25 | 0.8775825618903726
--   0.5 | 0.5403023058681397

SELECT * FROM qevolve('X 1', 'Z', ARRAY(SELECT generate_series(0, 1, 0.25)));      -- the times from a query

SELECT * FROM qevolve('ZZI -1; IZZ -1; XII -1; IXI -1; IIX -1', 'IIZ', ARRAY[0, 0.5, 1], initial => '001');
--  0 | -1,  0.5 | -0.5767248058026743,  1 | 0.03302821818455404
```

Each row has its time, so the result needs no join to be plotted or stored.

### JavaScript

```js
q.QEVOLVE("X 1", "Z", [0, 0.25, 0.5])
// [[1, 0.8775825618903726, 0.5403023058681397]]: one row of times gives one row of values

q.QEVOLVE("X 1", "Z", [[0], [0.25], [0.5]])
// [[1], [0.8775825618903726], [0.5403023058681397]]: a column gives a column

q.QEVOLVE("X 1", "Z", 0.25)
// 0.8775825618903726

q.QEVOLVE("ZZI -1; IZZ -1; XII -1; IXI -1; IIX -1", "IIZ", [0, 0.5, 1], "001")
// [[-1, -0.5767248058026743, 0.03302821818455404]]: three spins, starting with qubit 0 at 1
```

## What can go wrong

```
QEVOLVE: the observable has 2 qubits, the Hamiltonian 1
QEVOLVE: initial: a pattern of up to 1 bits, such as 0101
QEVOLVE: accuracy, a number above 0
QEVOLVE: times, 1 to 4096 of them
```
